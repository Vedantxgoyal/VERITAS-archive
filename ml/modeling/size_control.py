"""Size-only control for Baseline 1: how much of the financial signal is firm size alone?

Validation only. The test and late sets are never read and no ledger entry is made. Baseline 1's
chosen configuration was selected on this validation set, so its numbers here are optimistic
relative to the size-only model, which has nothing to tune.

Models, all fitted on the purged train rows (stage "tuning", text population):
  size_only      logistic regression on log total assets alone
  baseline1      the frozen Baseline 1 choice from the tuning file
  b1_without_size  Baseline 1's configuration with log_at removed (other size-correlated features stay)
Also reported: validation PR-AUC and ROC-AUC within size bands whose cut points come from the fit set.
"""

import json
from pathlib import Path

import evaluation as ev
import financial_baseline as fb
import financial_features as ff
import numpy as np
import pandas as pd
import split_assignment as sa

POPULATION = "text"
OUT = ev.RESULTS / "size_control_text_validation.json"


def fit_scores(fit, val, splits, columns, params, scale=True):
    pre = ff.Preprocessor(scale=scale).fit(fit[columns], fit[fb.KEYS], splits, "tuning", POPULATION)
    model = fb.fit_lr(params, pre.transform(fit[columns]), fit.label.to_numpy())
    return model.decision_function(pre.transform(val[columns])), model, pre


def run(out_path: Path = OUT, n_boot: int = ev.N_BOOT) -> dict:
    tuning = json.loads(fb.tuning_path(POPULATION, ev.RESULTS).read_text())
    chosen = tuning["selection"]["chosen"]
    if chosen["family"] != "lr":
        raise RuntimeError("this control replicates a logistic-regression Baseline 1")
    data, splits, pins = fb.prepare()
    fit = sa.fit_rows(data, "tuning", POPULATION)
    val = sa.eval_rows(data, "validation", POPULATION)
    y = val.label.to_numpy()
    size, size_model, _ = fit_scores(fit, val, splits, ["log_at"], {"C": 1.0, "class_weight": None})
    b1, _, _ = fit_scores(fit, val, splits, ff.FEATURES, chosen["params"])
    no_size_cols = [c for c in ff.FEATURES if c != "log_at"]
    b1_no_size, _, _ = fit_scores(fit, val, splits, no_size_cols, chosen["params"])
    scores = {"size_only": size, "baseline1": b1, "b1_without_size": b1_no_size}

    result = {
        "population": POPULATION, "split_scored": "validation", "test_or_late_read": False,
        "caveat": "Baseline 1 was tuned on this validation set; its numbers here are optimistic relative to size_only.",
        "fit_set": {"rows": len(fit), "positives": int(fit.label.sum())},
        "validation": {"rows": len(val), "positives": int(y.sum()), "prevalence": float(y.mean())},
        "size_only_coefficient_positive": bool(size_model.coef_[0][0] > 0),
        "metrics": {name: ev.metric_table(y, s) for name, s in scores.items()},
        "agreement": {"spearman_size_only_vs_baseline1": float(pd.Series(size).corr(pd.Series(b1), method="spearman")),
                      "spearman_baseline1_vs_log_at": float(pd.Series(b1).corr(val["log_at"].reset_index(drop=True), method="spearman"))},
        "bootstrap": {},
    }
    for metric in ("pr_auc", "roc_auc"):
        result["bootstrap"][metric] = ev.cluster_bootstrap(
            y, scores, val.gvkey.to_numpy(), baseline="size_only", metric=metric, n_boot=n_boot)

    edges = np.nanquantile(fit["log_at"], [0.2, 0.4, 0.6, 0.8])  # cut points from the fit set only
    band = np.digitize(val["log_at"].fillna(np.nanmedian(fit["log_at"])).to_numpy(), edges)
    strata = []
    for b in range(5):
        m = band == b
        yb = y[m]
        row = {"band": b + 1, "rows": int(m.sum()), "positives": int(yb.sum()), "prevalence": float(yb.mean())}
        if 0 < yb.sum() < len(yb):
            row["baseline1_pr_auc"], row["baseline1_roc_auc"] = ev.pr_auc(yb, b1[m]), ev.roc_auc(yb, b1[m])
            row["b1_without_size_roc_auc"] = ev.roc_auc(yb, b1_no_size[m])
        strata.append(row)
    result["size_bands_validation"] = strata
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    r = run()
    v = r["validation"]
    print(f"validation {v['rows']} rows / {v['positives']} positives, prevalence {v['prevalence']:.4f}")
    for name, m in r["metrics"].items():
        print(f"  {name:16s} PR-AUC {m['pr_auc']:.4f} ({m['pr_auc'] / m['prevalence']:.1f}x)  ROC-AUC {m['roc_auc']:.3f}  lift@5% {m['lift_at_5pct']:.2f}")
    for metric, b in r["bootstrap"].items():
        for name, d in b["versus_baseline"].items():
            if name != "baseline":
                print(f"  {metric} {name} minus size_only: {d['delta']:+.4f} CI [{d['ci95'][0]:+.4f}, {d['ci95'][1]:+.4f}]")
    print("  agreement", r["agreement"])
    print("  size bands (cut points from fit set):")
    for s in r["size_bands_validation"]:
        print("   ", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in s.items()})
