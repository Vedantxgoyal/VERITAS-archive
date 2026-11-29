"""Inference-only Financial / NLP / Financial+NLP fusion model for the prediction API.

A ServingModel holds the already-fitted objects of the research pipeline (financial preprocessor and
logistic regression, word 1-2-gram TF-IDF and logistic regression, score standardiser, fusion logistic
regression). It never fits anything and never reads the evaluation ledger. Feature construction is the
research code (`financial_features.build_features`) and text counting uses the same vectoriser settings
as `nlp_features`, so a request goes through the same preprocessing as a research row.

Scores are logits of logistic regressions (higher = riskier), NOT calibrated probabilities. Percentiles
and the risk level are ranks against the training-period reference scores stored with the model.
"""

import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

MODELING = Path(__file__).resolve().parents[1] / "modeling"
for p in (MODELING, MODELING.parents[0] / "dataset"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import financial_features as ff  # noqa: E402
from sklearn.feature_extraction.text import CountVectorizer  # noqa: E402

RISK_BANDS = (("High", 95.0), ("Medium", 80.0), ("Low", 0.0))  # percentile of the fusion score; top 5% = protocol alert budget
FEATURE_LABELS = {
    "log_at": "Firm size (log total assets)", "z_score": "Altman Z-score", "z_x1": "Working capital / assets",
    "z_x4": "Market value of equity / liabilities", "dsri": "Days-sales-in-receivables index",
    "gmi": "Gross-margin index", "sgi": "Sales-growth index", "lvgi": "Leverage index",
    "reoa": "Retained earnings / assets", "EBIT": "EBIT ratio", "soft_assets": "Soft assets share",
    "bm": "Book-to-market", "issue": "Security issuance", "ch_roa": "Change in ROA", "ch_fcf": "Change in free cash flow",
    "dch_wc": "Change in working capital", "dch_rec": "Change in receivables", "dch_inv": "Change in inventory",
    "ch_cs": "Change in cash sales", "ch_cm": "Change in cash margin", "ch_rsst": "RSST accruals change", "dpi": "Depreciation index",
}
ITEM_LABELS = {
    "act": "Current assets", "ap": "Accounts payable", "ceq": "Common equity", "che": "Cash", "cogs": "Cost of goods sold",
    "csho": "Shares outstanding", "dlc": "Short-term debt", "dltis": "Debt issuance", "dltt": "Long-term debt", "dp": "Depreciation",
    "ib": "Income before extraordinary items", "invt": "Inventories", "ivao": "Other investments", "ivst": "Short-term investments",
    "lct": "Current liabilities", "lt": "Total liabilities", "ni": "Net income", "ppegt": "Gross PP&E", "pstk": "Preferred stock",
    "re": "Retained earnings", "rect": "Receivables", "sale": "Sales", "sstk": "Stock issuance", "txp": "Taxes payable",
    "txt": "Income taxes", "xint": "Interest expense", "prcc_f": "Share price",
}
LIMITATIONS = [
    "Research prototype. This score is a historical risk-classification output and is not a determination that a company committed fraud.",
    "Scores are logits from logistic regressions and are not calibrated probabilities; the risk level is a rank against firm-years from the training period.",
    "Trained on AAER-labelled US firm-years FY1994-2001 (plus validation FY2002-2003); on held-out FY2004-2008 the discrimination was weak (PR-AUC 0.019 against a 0.9% base rate, 145 positives).",
    "The improvement of fusion over the financial model was small, not robust in the FY2009-2011 check, and the study is underpowered to detect modest gains.",
    "Firm size explains a substantial part of the financial signal. Text signals are model-weighted n-grams, not evidence of wrongdoing.",
]


class InsufficientInput(ValueError):
    """Too little of the request can be used to support a risk level."""

    def __init__(self, problems: list[tuple[str, str]]):
        super().__init__("; ".join(message for _, message in problems))
        self.problems = problems  # (request field, message)


@dataclass
class ServingModel:
    # Input-coverage minimums, set from coverage counts only (no score or label was used): more than half of
    # the 49 financial features must be computable, and the text must match 100 distinct vocabulary terms.
    # Entering every current-year item gives 30 features; the shortest example text matches over 700 terms.
    # Not annotated, so these are class settings rather than dataclass fields (older pickles pick them up).
    min_financial_features = 25
    min_text_terms = 100

    version: str
    vectorizer: CountVectorizer
    terms: np.ndarray
    tfidf: object
    nlp_model: object
    fin_pre: object
    fin_model: object
    z_nlp: object
    fusion_model: object
    form: str
    reference: dict
    meta: dict = field(default_factory=dict)

    # ------------------------------------------------------------------ feature construction
    @staticmethod
    def features_from_items(current: dict, previous: dict | None = None, supplied_ratios: dict | None = None) -> pd.DataFrame:
        """One-row research feature frame from raw fundamentals (Compustat units, US$ millions) of the
        fiscal year and, optionally, the previous fiscal year. The 14 supplied Bao ratios are NaN unless
        given; missing values are imputed with the training medians by the fitted preprocessor."""
        def row(items, fyear):
            r = {c: np.nan for c in ff.RATIOS + ff.RAW_ITEMS}
            r.update({k: float(v) for k, v in (items or {}).items() if k in ff.RAW_ITEMS and v is not None})
            r.update({"gvkey": 0, "fyear": fyear})
            return r
        cur = row(current, 2000)
        cur.update({k: float(v) for k, v in (supplied_ratios or {}).items() if k in ff.RATIOS and v is not None})
        rows = [cur]
        if previous:
            rows.append(row(previous, 1999))
        feats = ff.build_features(pd.DataFrame(rows).sort_values("fyear").reset_index(drop=True))
        return feats[feats.fyear == 2000].reset_index(drop=True)

    # ------------------------------------------------------------------ scoring
    def _text_matrix(self, texts: list[str]):
        return self.tfidf.transform(self.vectorizer.transform(texts))

    def score_features(self, features: pd.DataFrame, texts: list[str]) -> dict:
        """Financial, NLP and fusion logits for rows of research features plus their MD&A texts."""
        x_text = self._text_matrix(texts)
        nlp = self.nlp_model.decision_function(x_text)
        x_fin = self.fin_pre.transform(features[ff.FEATURES])
        fin = self.fin_model.decision_function(x_fin)
        if self.form != "features":
            raise NotImplementedError("only the 'features' fusion form is persisted")
        z = np.column_stack([x_fin, self.z_nlp.transform(nlp)])
        return {"financial": fin, "nlp": nlp, "fusion": self.fusion_model.decision_function(z),
                "x_fin": x_fin, "x_text": x_text, "z_nlp": self.z_nlp.transform(nlp)}

    @staticmethod
    def percentile(reference: np.ndarray, value: float) -> float:
        return float(100.0 * np.searchsorted(reference, value, side="right") / len(reference))

    def risk_level(self, fusion_percentile: float) -> str:
        return next(name for name, cut in RISK_BANDS if fusion_percentile >= cut)

    def clipped_features(self, features: pd.DataFrame) -> list[str]:
        x = features[ff.FEATURES].iloc[0]
        return [c for c in ff.FEATURES if pd.notna(x[c]) and not (self.fin_pre.lo[c] <= x[c] <= self.fin_pre.hi[c])]

    def check_coverage(self, features: pd.DataFrame, text: str) -> None:
        """Raise InsufficientInput when too little is usable for a risk level to mean anything."""
        computed = int(features[ff.FEATURES].iloc[0].notna().sum())
        matched = int(self._text_matrix([text]).nnz)
        problems = []
        if computed < self.min_financial_features:
            problems.append(("financial_features", f"Insufficient input, so no risk level is given: only {computed} of {len(ff.FEATURES)} "
                             f"financial features can be computed and at least {self.min_financial_features} are needed. "
                             "Add more items and the previous year's items."))
        if matched < self.min_text_terms:
            problems.append(("mda_text", f"Insufficient input, so no risk level is given: the text matches only {matched} terms the model "
                             f"knows and at least {self.min_text_terms} are needed. Paste more of the MD&A section."))
        if problems:
            raise InsufficientInput(problems)

    def predict(self, current: dict, mda_text: str, previous: dict | None = None, supplied_ratios: dict | None = None,
                n_factors: int = 5, n_terms: int = 8) -> dict:
        feats = self.features_from_items(current, previous, supplied_ratios)
        self.check_coverage(feats, mda_text)
        s = self.score_features(feats, [mda_text])
        fin, nlp, fus = float(s["financial"][0]), float(s["nlp"][0]), float(s["fusion"][0])
        ref = self.reference
        pct = {"financial": self.percentile(ref["financial"], fin), "nlp": self.percentile(ref["nlp"], nlp),
               "fusion": self.percentile(ref["fusion"], fus)}
        missing = [c for c in ff.FEATURES if pd.isna(feats.iloc[0][c])]
        warnings = []
        if missing:
            warnings.append(f"{len(missing)} of {len(ff.FEATURES)} financial features could not be computed from the inputs and were "
                            "replaced by training-period medians (supply the previous year's items for the growth/index features).")
        clipped = self.clipped_features(feats)
        if clipped:
            warnings.append(f"{len(clipped)} financial features fall outside the training 1st-99th percentile range and were clipped "
                            f"(check units: US$ millions): {', '.join(clipped[:6])}")
        if len(mda_text) < 5000:
            warnings.append("The MD&A text is much shorter than a typical Item 7 (median about 40,000 characters); the text score is less reliable.")
        return {
            "financial_score": fin, "nlp_score": nlp, "fusion_score": fus,
            "financial_percentile": pct["financial"], "nlp_percentile": pct["nlp"], "fusion_percentile": pct["fusion"],
            "score_type": "uncalibrated logit (higher = riskier); percentiles are ranks against training-period firm-years",
            "risk_level": self.risk_level(pct["fusion"]),
            "model_agreement": self.agreement(pct["financial"], pct["nlp"]),
            "top_financial_factors": self.financial_factors(s, feats, n_factors),
            "top_text_signals": self.text_signals(s, n_terms),
            "text_contribution_to_fusion": float(self.fusion_model.coef_[0][-1] * s["z_nlp"][0]),
            "trace": {"financial_features_total": len(ff.FEATURES), "financial_features_imputed": len(missing),
                      "financial_features_clipped": len(clipped), "text_characters": len(mda_text),
                      "vocabulary_size": int(len(self.terms)), "vocabulary_terms_matched": int(s["x_text"].nnz),
                      "previous_year_supplied": previous is not None, "ratios_supplied": len(supplied_ratios or {})},
            "warnings": warnings, "limitations": LIMITATIONS, "model_version": self.version,
        }

    @staticmethod
    def agreement(fin_pct: float, nlp_pct: float) -> dict:
        gap = abs(fin_pct - nlp_pct)
        label = "agree" if gap < 20 else ("partly disagree" if gap < 40 else "disagree")
        return {"label": label, "percentile_gap": gap,
                "note": "Financial and text models rank this filing within " + f"{gap:.0f} percentile points of each other."}

    # ------------------------------------------------------------------ explanations (exact linear contributions)
    def financial_factors(self, s: dict, feats: pd.DataFrame, n: int) -> list[dict]:
        """Per-feature contribution to the fusion logit = coefficient x standardised value (0 = average training firm)."""
        names = self.fin_pre.feature_names()
        coef = self.fusion_model.coef_[0][: len(names)]
        x = s["x_fin"][0]
        contrib = coef * x
        out = []
        # missing-value indicators only say "this input was not supplied" (reported in warnings), not a risk factor
        order = [i for i in np.argsort(-np.abs(contrib)) if not names[i].endswith("__missing")]
        for i in order[:n]:
            base = names[i]
            raw = feats.iloc[0].get(base)
            out.append({"feature": names[i], "label": self.feature_label(base),
                        "value": None if raw is None or pd.isna(raw) else float(raw),
                        "standardised_value": float(x[i]), "contribution": float(contrib[i]),
                        "direction": "raises risk" if contrib[i] > 0 else "lowers risk"})
        return out

    @staticmethod
    def feature_label(name: str) -> str:
        if name in FEATURE_LABELS:
            return FEATURE_LABELS[name]
        if name.endswith("_at") and name[:-3] in ITEM_LABELS:
            return f"{ITEM_LABELS[name[:-3]]} / total assets"
        return name

    def text_signals(self, s: dict, n: int) -> list[dict]:
        """Terms of this text with the largest contribution (coefficient x TF-IDF) to the NLP score."""
        row = s["x_text"].tocsr()[0]
        contrib = row.data * self.nlp_model.coef_[0][row.indices]
        order = np.argsort(-np.abs(contrib))[:n]
        return [{"term": str(self.terms[row.indices[i]]), "contribution": float(contrib[i]),
                 "direction": "raises risk" if contrib[i] > 0 else "lowers risk"} for i in order]
