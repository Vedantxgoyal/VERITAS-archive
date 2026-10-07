"""Calibration and error analysis from the SAVED test and late predictions.

Read-only on results: it opens the three saved prediction files, scores no model, never touches the
evaluation ledger, refits and recalibrates nothing, and nothing here feeds back into any model. The test
and late labels are used only to describe how the frozen models behaved.

Probabilities: every model is a logistic regression, so sigmoid(saved logit) is the model's own predicted
probability. The financial and fusion models use no class weighting, so those probabilities are roughly on
the training base rate; the NLP model was fitted with balanced class weights, so its probabilities are
inflated by design (the reliability chart shows it). Brier skill is measured against a constant forecast at
the TRAINING prevalence, so the reference cannot peek at the evaluated period.

Size bands and text-length bands use cut points taken from the training rows only.

    python calibration_analysis.py
"""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import evaluation as ev
import financial_features as ff
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dataset"))
import split_assignment as sa  # noqa: E402
from common import PROCESSED  # noqa: E402

KEYS = ["gvkey", "fyear"]
MODELS = {"financial": "baseline1", "nlp": "baseline2_nlp", "fusion": "fusion"}
PERIODS = ("test", "late")
OUT = ev.RESULTS / "calibration_error_analysis.json"
GAIN_POINTS = [0.01, 0.02, 0.03, 0.05, 0.075, 0.10, 0.15, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90, 1.0]


def sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(np.asarray(x, dtype=float), -40, 40)))


def brier(y: np.ndarray, p: np.ndarray) -> float:
    return float(np.mean((np.asarray(p, dtype=float) - np.asarray(y, dtype=float)) ** 2))


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, float(centre - half)), min(1.0, float(centre + half)))


def reliability(y: np.ndarray, p: np.ndarray, n_bins: int = 8) -> list[dict]:
    """Equal-count bins of predicted probability: mean prediction vs observed rate (with a 95% Wilson interval)."""
    y, p = np.asarray(y), np.asarray(p, dtype=float)
    order = np.argsort(p, kind="stable")
    out = []
    for idx in np.array_split(order, n_bins):
        n, k = len(idx), int(y[idx].sum())
        lo, hi = wilson(k, n)
        out.append({"n": n, "positives": k, "mean_predicted": float(p[idx].mean()), "observed_rate": k / n, "ci95": [lo, hi]})
    return out


def gain_curve(y: np.ndarray, score: np.ndarray, fractions=GAIN_POINTS) -> list[float]:
    """Share of all positives found when the top `fraction` of rows is flagged."""
    y = np.asarray(y)
    total = max(int(y.sum()), 1)
    return [float(y[ev.top_fraction_mask(score, f)].sum() / total) for f in fractions]


def capture_overlap(y: np.ndarray, scores: dict[str, np.ndarray], fraction: float = ev.BUDGET) -> dict:
    """Which model catches which known case at the alert budget."""
    y = np.asarray(y).astype(bool)
    flag = {k: ev.top_fraction_mask(s, fraction) for k, s in scores.items()}
    pos = y
    both = int((flag["financial"] & flag["nlp"] & pos).sum())
    fin_only = int((flag["financial"] & ~flag["nlp"] & pos).sum())
    nlp_only = int((~flag["financial"] & flag["nlp"] & pos).sum())
    neither = int((~flag["financial"] & ~flag["nlp"] & pos).sum())
    f = flag["fusion"]
    return {"alert_budget": fraction, "positives": int(pos.sum()), "both_financial_and_text": both, "financial_only": fin_only,
            "text_only": nlp_only, "neither": neither,
            "fusion": {"tp": int((f & pos).sum()), "fp": int((f & ~pos).sum()), "fn": int((~f & pos).sum()), "flagged": int(f.sum())}}


def band_table(frame: pd.DataFrame, band_col: str, labels: list[str], score_cols: dict[str, str], fraction: float = ev.BUDGET,
               min_positives: int = 8) -> list[dict]:
    """Per-band size, base rate, how often the fusion model flags the band, and AUC where positives allow."""
    flagged = pd.Series(ev.top_fraction_mask(frame[score_cols["fusion"]].to_numpy(), fraction), index=frame.index)
    rows = []
    for i, name in [*enumerate(labels), (-1, "Not available (value missing)")]:
        g = frame[frame[band_col] == i]
        if g.empty:
            continue
        y = g.label.to_numpy()
        row = {"band": name, "rows": int(len(g)), "positives": int(y.sum()), "prevalence": float(y.mean()),
               "share_flagged": float(flagged[g.index].mean()), "positives_caught": int((flagged[g.index] & (g.label == 1)).sum())}
        ok = 0 < y.sum() < len(y) and y.sum() >= min_positives
        for m, col in score_cols.items():
            row[f"roc_auc_{m}"] = ev.roc_auc(y, g[col].to_numpy()) if ok else None
        rows.append(row)
    return rows


def per_year(frame: pd.DataFrame, score_cols: dict[str, str]) -> list[dict]:
    out = []
    for yr, g in frame.groupby("fyear"):
        y = g.label.to_numpy()
        row = {"fyear": int(yr), "rows": int(len(g)), "positives": int(y.sum()), "prevalence": float(y.mean())}
        for m, col in score_cols.items():
            ok = 0 < y.sum() < len(y)
            row[f"pr_auc_{m}"] = ev.pr_auc(y, g[col].to_numpy()) if ok else None
            row[f"roc_auc_{m}"] = ev.roc_auc(y, g[col].to_numpy()) if ok else None
        out.append(row)
    return out


def disagreement(frame: pd.DataFrame, gap: float = 0.4) -> dict:
    """Rows where the financial and text models rank a filing far apart (rank gap > `gap`)."""
    rf = frame.financial.rank(pct=True)
    rn = frame.nlp.rank(pct=True)
    far = (rf - rn).abs() > gap
    return {"rank_gap_threshold": gap, "share_of_rows": float(far.mean()), "prevalence_when_disagree": float(frame.label[far].mean()) if far.any() else None,
            "prevalence_when_agree": float(frame.label[~far].mean()), "positives_in_disagreement": int(frame.label[far].sum())}


def top_ranked(frame: pd.DataFrame, n: int = 15) -> list[dict]:
    t = frame.sort_values("fusion", ascending=False).head(n)
    return [{"rank": i + 1, "gvkey": int(r.gvkey), "fyear": int(r.fyear), "known_case": bool(r.label), "fusion_percentile": float(100 * (frame.fusion < r.fusion).mean())}
            for i, r in enumerate(t.itertuples())]


def cut_points(values: pd.Series, qs=(0.25, 0.5, 0.75)) -> list[float]:
    return [float(v) for v in values.dropna().quantile(list(qs))]


def assign_band(values: pd.Series, cuts: list[float]) -> pd.Series:
    return pd.Series(np.searchsorted(cuts, values.to_numpy(dtype=float), side="right"), index=values.index).where(values.notna(), -1)


def load_predictions(results: Path = ev.RESULTS) -> pd.DataFrame:
    """The three saved prediction files joined on (gvkey, fyear, split), identical rows required."""
    fu = pd.read_csv(results / "fusion_text_predictions.csv.gz")
    b1 = pd.read_csv(results / "baseline1_text_predictions.csv.gz")
    b2 = pd.read_csv(results / "baseline2_text_predictions.csv.gz")
    m = fu.merge(b1.drop(columns="label"), on=[*KEYS, "split"], validate="one_to_one").merge(b2.drop(columns="label"), on=[*KEYS, "split"], validate="one_to_one")
    if not (len(m) == len(fu) == len(b1) == len(b2)):
        raise RuntimeError("prediction files are not on identical rows")
    return m.rename(columns={"baseline1": "financial", "baseline2_nlp": "nlp"})[[*KEYS, "split", "label", "financial", "nlp", "fusion"]]


def reference_tables() -> tuple[pd.DataFrame, dict]:
    """log total assets and MD&A length per firm-year, and the cut points from TRAINING rows only."""
    splits = pd.read_csv(sa.SPLITS_PATH, keep_default_na=False)
    train = splits[(splits.split == "train") & (splits.eligible_text.astype(str) == "True")][KEYS]
    feats = ff.build_features(ff.load_panel())[[*KEYS, "log_at"]]
    flags = pd.read_csv(PROCESSED / "firm_year_flags.csv.gz", usecols=[*KEYS, "len7"])
    ref = feats.merge(flags, on=KEYS, how="outer")
    tr = ref.merge(train, on=KEYS)
    prev = splits[(splits.split == "train") & (splits.eligible_text.astype(str) == "True")].label.astype(float).mean()
    return ref, {"size_cuts": cut_points(tr.log_at), "length_cuts": cut_points(tr.len7), "train_prevalence": float(prev)}


def size_labels(cuts: list[float]) -> list[str]:
    a = [float(np.exp(c)) for c in cuts]
    fmt = lambda v: f"${v:,.0f}M" if v < 1000 else f"${v / 1000:,.1f}B"  # noqa: E731
    return [f"Smallest (under {fmt(a[0])})", f"Small ({fmt(a[0])}-{fmt(a[1])})", f"Large ({fmt(a[1])}-{fmt(a[2])})", f"Largest (over {fmt(a[2])})"]


def length_labels(cuts: list[float]) -> list[str]:
    k = lambda v: f"{v / 1000:,.0f}k"  # noqa: E731
    return [f"Shortest (under {k(cuts[0])} chars)", f"Short ({k(cuts[0])}-{k(cuts[1])})", f"Long ({k(cuts[1])}-{k(cuts[2])})", f"Longest (over {k(cuts[2])})"]


def analyze_period(frame: pd.DataFrame, ref_cuts: dict, n_boot: int) -> dict:
    y = frame.label.to_numpy()
    scores = {m: frame[m].to_numpy() for m in MODELS}
    probs = {m: sigmoid(s) for m, s in scores.items()}
    ref_p = ref_cuts["train_prevalence"]
    ref_brier = brier(y, np.full(len(y), ref_p))
    firms = frame.gvkey.to_numpy()
    models = {}
    for m, p in probs.items():
        boot = ev.cluster_bootstrap(y, {"p": p}, firms, metric=lambda yy, pp: brier(yy, pp), n_boot=n_boot)
        b = brier(y, p)
        models[m] = {"brier": b, "brier_ci95": boot["models"]["p"]["ci95"], "brier_skill_vs_train_prevalence": 1 - b / ref_brier,
                     "mean_predicted": float(p.mean()), "observed_rate": float(y.mean()), "reliability": reliability(y, p)}
    return {
        "rows": int(len(frame)), "positives": int(y.sum()), "prevalence": float(y.mean()),
        "reference_brier_train_prevalence": ref_brier, "train_prevalence": ref_p,
        "models": models,
        "gain": {"fractions": GAIN_POINTS, "random": GAIN_POINTS, "models": {m: gain_curve(y, s) for m, s in scores.items()}},
        "capture_at_5pct": capture_overlap(y, scores),
        "by_size": band_table(frame, "size_band", size_labels(ref_cuts["size_cuts"]), dict(zip(MODELS, MODELS, strict=True))),
        "by_text_length": band_table(frame, "length_band", length_labels(ref_cuts["length_cuts"]), dict(zip(MODELS, MODELS, strict=True))),
        "by_year": per_year(frame, dict(zip(MODELS, MODELS, strict=True))),
        "disagreement": disagreement(frame),
        "top_ranked": top_ranked(frame),
    }


def run(results: Path = ev.RESULTS, out: Path = OUT, n_boot: int = 500) -> dict:
    preds = load_predictions(results)
    ref, cuts = reference_tables()
    preds = preds.merge(ref, on=KEYS, how="left")
    preds["size_band"] = assign_band(preds.log_at, cuts["size_cuts"])
    preds["length_band"] = assign_band(preds.len7, cuts["length_cuts"])
    periods = {p: analyze_period(preds[preds.split == p].reset_index(drop=True), cuts, n_boot) for p in PERIODS}
    result = {
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"), "scored_anything": False, "ledger_read": False,
        "source": "saved test and late predictions of the frozen models; no model was run or refitted",
        "probability_definition": "sigmoid of each model's own saved logit; the NLP model used balanced class weights so its probabilities are inflated by design",
        "brier_reference": "constant forecast at the training-period prevalence",
        "cut_points": {"size_log_assets": cuts["size_cuts"], "text_length_chars": cuts["length_cuts"], "from": "training rows only"},
        "periods": periods,
        "unavailable": ["Industry/sector breakdown: the research dataset has no industry codes."],
        "caveats": ["Exploratory analysis of frozen models; it was not used to change any model.",
                    "Few positives per band or year (see counts): treat differences as indicative, not proven."],
    }
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    t = periods["test"]
    print(f"test: fusion Brier {t['models']['fusion']['brier']:.5f} (skill {t['models']['fusion']['brier_skill_vs_train_prevalence']:+.3f}); "
          f"5% budget catches {t['capture_at_5pct']['fusion']['tp']} of {t['positives']}")
    return result


if __name__ == "__main__":
    run()
