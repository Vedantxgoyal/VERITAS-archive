"""Evidence behind a score: reason groups and passage attribution. Inference only; nothing is fitted.

Reason groups are exact: the groups, the text part and the intercept add up to the fusion score.

Passage attribution is an approximation. The text model scores a whole filing, not paragraphs. A term's
contribution (coefficient x TF-IDF, as in `ServingModel.text_signals`) is divided between passages in
proportion to how often the term occurs in each. The result says where the wording that moved the text
score sits. It does not show that a passage caused the score, and it is not evidence of wrongdoing.
"""

import re

import numpy as np
import pandas as pd
from serving_model import ServingModel, ff
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

MIN_PASSAGE_CHARS, MAX_PASSAGE_CHARS = 300, 1500

# Words that mostly describe how big the numbers are, or that every filing uses.
MAGNITUDE_WORDS = frozenset(("billion", "billions", "million", "millions", "thousand", "thousands", "percent", "percentage",
                             "approximately", "company", "companies", "year", "years", "fiscal"))
GENERIC_WORDS = frozenset(ENGLISH_STOP_WORDS) | MAGNITUDE_WORDS
GENERIC_RULE = ("A term is treated as generic when every word in it is a common English word or one of: "
                + ", ".join(sorted(MAGNITUDE_WORDS)) + ".")
METHOD_NOTE = ("Approximation: the text model scores the whole filing. Each term's contribution is split between passages by how often "
               "the term occurs in each. This locates influential wording; it does not show cause and is not evidence of wrongdoing.")

_CHANGE = {"dsri", "gmi", "sgi", "lvgi", "dpi", "dch_wc", "dch_rec", "dch_inv", "ch_rsst", "ch_cs", "ch_cm", "ch_roa", "ch_fcf"}
_MARKET = {"bm", "issue", "prcc_f_at", "csho_at", "sstk_at", "dltis_at"}
GROUP_ORDER = ["Company size", "Balance sheet and profit mix", "Year-over-year changes", "Altman Z components",
               "Market and financing", "Inputs not supplied", "MD&A text"]


def group_of(name: str) -> str:
    if name.endswith("__missing"):
        return "Inputs not supplied"
    if name == "log_at":
        return "Company size"
    if name.startswith("z_"):
        return "Altman Z components"
    if name in _CHANGE:
        return "Year-over-year changes"
    if name in _MARKET:
        return "Market and financing"
    return "Balance sheet and profit mix"


# A second grouping, by accounting theme, for reading the factors. The model itself has no groups, and the
# assignment is a judgement. `reason_groups` (used in the case file) is unchanged.
CATEGORIES = {
    "Size": {"log_at"},
    "Profitability": {"EBIT", "reoa", "ch_roa", "gmi", "ib_at", "ni_at", "cogs_at", "txt_at", "re_at"},
    "Accruals": {"dch_wc", "ch_rsst", "dch_rec", "dch_inv", "soft_assets", "dsri", "dpi"},
    "Leverage": {"dlc_at", "dltt_at", "lt_at", "xint_at", "ceq_at", "z_x4", "lvgi"},
    "Liquidity": {"act_at", "lct_at", "che_at", "ivst_at", "rect_at", "invt_at", "ap_at", "txp_at", "z_x1"},
    "Growth": {"sgi", "ch_cs", "ch_cm", "ch_fcf"},
    "Asset mix and activity": {"sale_at", "ppegt_at", "ivao_at", "dp_at"},
    "Market and financing": {"bm", "issue", "prcc_f_at", "csho_at", "sstk_at", "dltis_at", "pstk_at"},
    "Composite score": {"z_score"},
}
NOT_SUPPLIED = "Inputs not supplied"
CATEGORY_ORDER = [*CATEGORIES, NOT_SUPPLIED]


def category_of(name: str) -> str:
    if name.endswith("__missing"):
        return NOT_SUPPLIED
    return next(category for category, members in CATEGORIES.items() if name in members)


def financial_detail(model: ServingModel, scored: dict, feats: pd.DataFrame) -> list[dict]:
    """Every financial feature with its exact contribution and whether its value was estimated or clipped."""
    names = model.fin_pre.feature_names()
    contrib = model.fusion_model.coef_[0][: len(names)] * scored["x_fin"][0]
    out = []
    for name, c, z in zip(names, contrib, scored["x_fin"][0], strict=True):
        indicator = name.endswith("__missing")
        raw = None if indicator else feats.iloc[0][name]
        missing = not indicator and pd.isna(raw)
        clipped = not indicator and not missing and not (model.fin_pre.lo[name] <= raw <= model.fin_pre.hi[name])
        label = model.feature_label(name.removesuffix("__missing")) + (" (not supplied)" if indicator else "")
        out.append({"feature": name, "label": label, "group": group_of(name), "contribution": float(c),
                    "value": None if indicator or missing else float(raw), "estimated": bool(missing), "clipped": bool(clipped),
                    "category": category_of(name), "standardised_value": float(z),
                    "training_median": None if indicator else float(model.fin_pre.median[name]),
                    "training_low": None if indicator else float(model.fin_pre.lo[name]),
                    "training_high": None if indicator else float(model.fin_pre.hi[name])})
    return sorted(out, key=lambda f: -abs(f["contribution"]))


def reason_groups(model: ServingModel, scored: dict, factors: list[dict]) -> dict:
    totals = {g: 0.0 for g in GROUP_ORDER}
    for f in factors:
        totals[f["group"]] += f["contribution"]
    totals["MD&A text"] = float(model.fusion_model.coef_[0][-1] * scored["z_nlp"][0])
    intercept = float(model.fusion_model.intercept_[0])
    absolute = sum(abs(v) for v in totals.values()) or 1.0
    return {"groups": [{"group": g, "contribution": totals[g], "share_of_movement": abs(totals[g]) / absolute} for g in GROUP_ORDER],
            "intercept": intercept, "fusion_score": float(scored["fusion"][0]),
            "note": "Exact: intercept plus all groups equals the fusion score. Contributions are relative to an average training "
                    "firm and are learned associations. Other groups can also reflect company size."}


def split_passages(text: str) -> list[tuple[int, int]]:
    """(start, end) character spans: paragraphs (lines), short ones joined, very long ones cut at sentence ends."""
    pieces = []
    for line in re.finditer(r"[^\n]+", text):
        start, end = line.span()
        while end - start > MAX_PASSAGE_CHARS:
            window = text[start : start + MAX_PASSAGE_CHARS]
            ends = [m.end() for m in re.finditer(r"[.;:?!]\s", window) if m.end() >= MIN_PASSAGE_CHARS]
            cut = ends[-1] if ends else (window.rfind(" ") + 1 or MAX_PASSAGE_CHARS)
            pieces.append((start, start + cut))
            start += cut
        pieces.append((start, end))
    spans: list[tuple[int, int]] = []
    for start, end in pieces:
        if not text[start:end].strip():
            continue
        if spans and spans[-1][1] - spans[-1][0] < MIN_PASSAGE_CHARS and end - spans[-1][0] <= MAX_PASSAGE_CHARS:
            spans[-1] = (spans[-1][0], end)
        else:
            spans.append((start, end))
    trimmed = []
    for start, end in spans:
        chunk = text[start:end]
        trimmed.append((start + len(chunk) - len(chunk.lstrip()), start + len(chunk.rstrip())))
    return trimmed


def is_generic(term: str) -> bool:
    return all(word in GENERIC_WORDS for word in term.split())


def term_spans(passage: str, term: str) -> list[tuple[int, int]]:
    """Where a vocabulary term occurs. The tokeniser skips numbers, symbols and single letters, so a
    two-word term may have those between its words."""
    gap = r"(?:[^A-Za-z]|\b[A-Za-z]\b)+"
    pattern = r"(?<![A-Za-z0-9_])" + gap.join(re.escape(w) for w in term.split()) + r"(?![A-Za-z0-9_])"
    return [m.span() for m in re.finditer(pattern, passage, re.I)]


def _attribution(model: ServingModel, scored: dict, text: str, n_terms: int):
    """The shared calculation behind the ranked passages and the full passage index."""
    spans = split_passages(text)
    row = scored["x_text"].tocsr()[0]
    idx = row.indices
    contrib = row.data * model.nlp_model.coef_[0][idx]
    in_document = np.asarray(model.vectorizer.transform([text])[0, idx].todense()).ravel()
    counts = model.vectorizer.transform([text[s:e] for s, e in spans]).tocsc()[:, idx].tocsr()
    per_occurrence = np.divide(contrib, in_document, out=np.zeros_like(contrib), where=in_document > 0)
    specific = np.array([not is_generic(str(model.terms[i])) for i in idx])
    all_terms = np.asarray(counts @ per_occurrence).ravel()
    specific_only = np.asarray(counts @ (per_occurrence * specific)).ravel()

    def describe(p: int) -> dict:
        start, end = spans[p]
        passage = text[start:end]
        here = counts[p]
        parts = here.data * per_occurrence[here.indices]
        order = [k for k in np.argsort(-np.abs(parts)) if specific[here.indices[k]]][:n_terms]
        terms, marks = [], []
        for k in order:
            term = str(model.terms[idx[here.indices[k]]])
            terms.append({"term": term, "contribution": float(parts[k]), "count": int(here.data[k])})
            marks += term_spans(passage, term)
        merged: list[list[int]] = []
        for a, b in sorted(marks):
            if merged and a <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        return {"index": p + 1, "start": start, "end": end, "text": passage, "contribution": float(specific_only[p]),
                "contribution_with_generic_terms": float(all_terms[p]), "terms": terms, "highlights": merged}

    return spans, idx, contrib, specific, all_terms, specific_only, describe


def passage_attribution(model: ServingModel, scored: dict, text: str, n_raise: int = 5, n_lower: int = 3, n_terms: int = 6) -> dict:
    """Passages ranked by the share of non-generic term contributions located in them (see module docstring)."""
    spans, _, contrib, specific, all_terms, specific_only, describe = _attribution(model, scored, text, n_terms)
    order = np.argsort(-specific_only, kind="stable")
    raising = [describe(int(p)) for p in order[:n_raise] if specific_only[p] > 0]
    lowering = [describe(int(p)) for p in order[::-1][:n_lower] if specific_only[p] < 0]
    total, located = float(contrib.sum()), float(all_terms.sum())
    return {
        "passages_total": len(spans), "raising": raising, "lowering": lowering,
        "text_score": float(scored["nlp"][0]), "text_score_intercept": float(model.nlp_model.intercept_[0]),
        "term_total": total, "located_in_passages": located, "not_located": total - located,
        "generic_total": float((contrib * ~specific).sum()), "generic_rule": GENERIC_RULE, "method": METHOD_NOTE,
        "units": "text-model score (logit) units",
    }


def passage_index(model: ServingModel, scored: dict, text: str, n_terms: int = 6, n_specific: int = 30, n_generic: int = 10) -> dict:
    """Every passage in reading order, and where the filing's most influential terms occur.

    Positions count characters (code points) of `text`. A term position is relative to the whole text."""
    spans, idx, contrib, _, _, _, describe = _attribution(model, scored, text, n_terms)
    passages = []
    for p in range(len(spans)):
        entry = describe(p)
        entry.pop("text")  # the whole text is sent once; a passage is the slice start:end
        passages.append(entry)
    terms, taken = [], {True: 0, False: 0}
    for k in np.argsort(-np.abs(contrib), kind="stable"):
        term = str(model.terms[idx[k]])
        generic = is_generic(term)
        if taken[generic] >= (n_generic if generic else n_specific):
            continue
        taken[generic] += 1
        terms.append({"term": term, "contribution": float(contrib[k]), "generic": generic,
                      "spans": [list(span) for span in term_spans(text, term)]})
    return {"passages": passages, "terms": terms, "generic_rule": GENERIC_RULE, "method": METHOD_NOTE,
            "units": "text-model score (logit) units"}
