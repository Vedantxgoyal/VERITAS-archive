"""Evaluation for the experiment protocol (sections 10 and 11).

- Primary metric PR-AUC (average precision); ROC-AUC, Precision/Recall/Lift@K secondary.
- The operating point is a pre-specified rank budget (L15): flag the top 5% of rows of the evaluated
  period by score. It takes no labels and has no tuned parameter, so it cannot be fitted on test data.
- Paired comparisons use a firm-level (gvkey) cluster bootstrap: every resample draws whole firms
  and scores all compared models on the same drawn rows.
- `score_once` records each (model, split, population) in the evaluation ledger before it scores
  the test or late set, so a second look raises.
"""

import sys
from collections.abc import Callable
from math import ceil
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dataset"))
from split_assignment import EvaluationLedger  # noqa: E402

BUDGET = 0.05  # protocol section 10: alert budget, fixed in advance
K_FRACTIONS = (0.01, 0.05, 0.10)
N_BOOT = 2000
RESULTS = Path(__file__).resolve().parents[1] / "evaluation" / "results"
LEDGER_PATH = RESULTS / "test_ledger.jsonl"


def top_fraction_mask(score: np.ndarray, fraction: float = BUDGET) -> np.ndarray:
    """Mask of the ceil(fraction * n) highest scores; ties are broken by row order. No labels."""
    score = np.asarray(score, dtype=float)
    k = ceil(fraction * len(score))
    mask = np.zeros(len(score), dtype=bool)
    mask[np.argsort(-score, kind="stable")[:k]] = True
    return mask


def pr_auc(y: np.ndarray, score: np.ndarray) -> float:
    return float(average_precision_score(y, score))


def roc_auc(y: np.ndarray, score: np.ndarray) -> float:
    return float(roc_auc_score(y, score))


def precision_at(y: np.ndarray, score: np.ndarray, fraction: float) -> float:
    flagged = top_fraction_mask(score, fraction)
    return float(np.asarray(y)[flagged].mean())


def recall_at(y: np.ndarray, score: np.ndarray, fraction: float) -> float:
    flagged = top_fraction_mask(score, fraction)
    y = np.asarray(y)
    return float(y[flagged].sum() / y.sum())


def lift_at(y: np.ndarray, score: np.ndarray, fraction: float) -> float:
    return precision_at(y, score, fraction) / float(np.mean(y))


def operating_point(y: np.ndarray, score: np.ndarray, fraction: float = BUDGET) -> dict:
    """Confusion matrix, precision, recall and F1 when the top `fraction` of rows is flagged."""
    y = np.asarray(y).astype(bool)
    flagged = top_fraction_mask(score, fraction)
    tp = int((flagged & y).sum())
    fp = int((flagged & ~y).sum())
    fn = int((~flagged & y).sum())
    tn = int((~flagged & ~y).sum())
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"alert_budget": fraction, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": precision, "recall": recall, "f1": f1}


def metric_table(y: np.ndarray, score: np.ndarray) -> dict:
    y = np.asarray(y)
    out = {"rows": int(len(y)), "positives": int(y.sum()), "prevalence": float(y.mean()),
           "pr_auc": pr_auc(y, score), "roc_auc": roc_auc(y, score)}
    for k in K_FRACTIONS:
        tag = f"{int(k * 100)}pct"
        out[f"precision_at_{tag}"] = precision_at(y, score, k)
        out[f"recall_at_{tag}"] = recall_at(y, score, k)
        out[f"lift_at_{tag}"] = lift_at(y, score, k)
    out["operating_point"] = operating_point(y, score)
    return out


METRICS: dict[str, Callable[[np.ndarray, np.ndarray], float]] = {
    "pr_auc": pr_auc,
    "roc_auc": roc_auc,
    "precision_at_5pct": lambda y, s: precision_at(y, s, 0.05),
    "lift_at_5pct": lambda y, s: lift_at(y, s, 0.05),
}


def cluster_bootstrap(
    y: np.ndarray,
    scores: dict[str, np.ndarray],
    clusters: np.ndarray,
    baseline: str | None = None,
    metric: str | Callable[[np.ndarray, np.ndarray], float] = "pr_auc",
    n_boot: int = N_BOOT,
    seed: int = 20260915,
) -> dict:
    """Firm-level paired bootstrap. Returns, per model, the point estimate and 95% percentile
    interval; and, per model against `baseline`, the difference with its interval and the share of
    resamples in which the difference is not positive. Resamples without both classes are skipped
    and counted."""
    fn = METRICS[metric] if isinstance(metric, str) else metric
    y = np.asarray(y)
    scores = {k: np.asarray(v, dtype=float) for k, v in scores.items()}
    groups = list(pd.Series(np.arange(len(y))).groupby(np.asarray(clusters)).indices.values())
    rng = np.random.default_rng(seed)
    draws: dict[str, list[float]] = {k: [] for k in scores}
    skipped = 0
    for _ in range(n_boot):
        idx = np.concatenate([groups[i] for i in rng.integers(0, len(groups), len(groups))])
        yb = y[idx]
        if yb.sum() == 0 or yb.sum() == len(yb):
            skipped += 1
            continue
        for name, s in scores.items():
            draws[name].append(fn(yb, s[idx]))
    result: dict = {"n_boot": n_boot, "skipped_resamples": skipped, "clusters": len(groups), "models": {}}
    for name, s in scores.items():
        d = np.array(draws[name])
        result["models"][name] = {
            "estimate": float(fn(y, s)),
            "ci95": [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))],
        }
    if baseline is not None:
        base = np.array(draws[baseline])
        result["versus_baseline"] = {"baseline": baseline}
        for name in scores:
            if name == baseline:
                continue
            delta = np.array(draws[name]) - base
            result["versus_baseline"][name] = {
                "delta": float(fn(y, scores[name]) - fn(y, scores[baseline])),
                "ci95": [float(np.percentile(delta, 2.5)), float(np.percentile(delta, 97.5))],
                "share_not_positive": float((delta <= 0).mean()),
            }
    return result


def score_once(ledger: EvaluationLedger, model_id: str, split: str, population: str,
               predict: Callable[[], np.ndarray]) -> np.ndarray:
    """Record the look first, then score. A second call for the same (model, split, population)
    on test or late raises before `predict` runs; validation may be scored repeatedly."""
    ledger.record(model_id, split, population)
    return predict()


def default_ledger() -> EvaluationLedger:
    RESULTS.mkdir(parents=True, exist_ok=True)
    return EvaluationLedger(LEDGER_PATH)
