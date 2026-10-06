"""Power simulation for the paired PR-AUC comparison on the frozen test composition.

Question: what improvement over the Financial baseline could the existing test set (145 positives,
15,756 negatives, 5,095 firms) distinguish from zero? It scores nothing: it reads no test labels or
scores except one summary of the already saved Baseline 1 / Baseline 2 predictions (the within-class
rank correlation, used to set the realistic correlation between two models), and it fits no model.

Data-generating model (binormal, two correlated scorers on the same rows)
  negatives  N(0, 1);   positives  N(mu, s^2) for a scorer with shift mu
  Baseline scorer: (mu, s) matched to the observed test ROC-AUC and PR-AUC of Baseline 1
  Alternative scorer: same s, larger mu, chosen so its MEAN simulated PR-AUC hits the target
  The two scorers share a latent noise component with within-class correlation rho
  Positives are assigned to random rows of the real test table, so the firm-cluster structure
  (5,095 firms) is the real one.

Decision rule = the project's own: firm-level paired bootstrap, 95% percentile interval of
(alternative - baseline) PR-AUC; "detected" if the lower bound is above zero.
The bootstrap is vectorised: PR-AUC is computed from resampling weights on once-sorted scores.
"""

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from scipy.stats import norm, spearmanr

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parents[0] / "evaluation" / "results"

N_POS, N_NEG = 145, 15756
BASE_PR, BASE_ROC = 0.0174, 0.659
REL_GAINS = (0.10, 0.20, 0.30, 0.50, 1.00)
ABS_TARGETS = (0.020, 0.025, 0.030, 0.035)
EXTRA_TARGETS = (0.040, 0.050, 0.060)  # only to locate the 80%-power point
RHOS = (0.3, 0.6, 0.85)
SEED = 20261006


def average_precision(y_sorted: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Weighted AP for rows already sorted by descending score; `w` is (B, n) resample weights."""
    cum_w = np.cumsum(w, axis=1)
    pos_w = w * y_sorted
    cum_pos = np.cumsum(pos_w, axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        prec = np.where(cum_w > 0, cum_pos / cum_w, 0.0)
    total = pos_w.sum(axis=1)
    return np.where(total > 0, (pos_w * prec).sum(axis=1) / np.maximum(total, 1e-12), np.nan)


def plain_ap(y: np.ndarray, score: np.ndarray) -> float:
    order = np.argsort(-score, kind="stable")
    return float(average_precision(y[order].astype(float), np.ones((1, len(y))))[0])


def draw_scores(rng, y: np.ndarray, mu_a: float, mu_b: float, s: float, rho: float):
    """Two scorers with within-class noise correlation rho (positives have sd s)."""
    sd = np.where(y == 1, s, 1.0)
    common = rng.standard_normal(len(y))
    ea, eb = rng.standard_normal(len(y)), rng.standard_normal(len(y))
    a = y * mu_a + sd * (np.sqrt(rho) * common + np.sqrt(1 - rho) * ea)
    b = y * mu_b + sd * (np.sqrt(rho) * common + np.sqrt(1 - rho) * eb)
    return a, b


def draw_labels(rng, n: int, n_pos: int = N_POS) -> np.ndarray:
    y = np.zeros(n)
    y[rng.choice(n, n_pos, replace=False)] = 1.0
    return y


def mean_ap(mu: float, s: float, n: int, n_sims: int, seed: int) -> float:
    """Mean simulated PR-AUC of one scorer; common random numbers across calls (same seed)."""
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n_sims):
        y = draw_labels(rng, n)
        score = y * mu + np.where(y == 1, s, 1.0) * rng.standard_normal(n)
        vals.append(plain_ap(y, score))
    return float(np.mean(vals))


def solve_mu(target: float, s: float, n: int, n_sims: int = 400, seed: int = SEED, lo=0.0, hi=4.0) -> float:
    """Bisection on the (monotone) mean AP; common random numbers keep it smooth."""
    for _ in range(14):
        mid = (lo + hi) / 2
        if mean_ap(mid, s, n, n_sims, seed) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def calibrate_base(n: int, n_sims: int = 400, seed: int = SEED) -> dict:
    """Pick (mu, s) so that ROC-AUC = BASE_ROC (closed form) and mean PR-AUC = BASE_PR."""
    z = norm.ppf(BASE_ROC)

    def mu_of(s):
        return np.sqrt(1 + s * s) * z

    lo, hi = 0.3, 4.0
    for _ in range(14):
        mid = (lo + hi) / 2
        if mean_ap(mu_of(mid), mid, n, n_sims, seed) < BASE_PR:
            lo = mid
        else:
            hi = mid
    s = (lo + hi) / 2
    return {"mu": float(mu_of(s)), "s": float(s), "roc_auc": BASE_ROC,
            "mean_pr_auc": mean_ap(mu_of(s), s, n, n_sims, seed)}


def paired_bootstrap_interval(y, a, b, firm_idx, n_firms, n_boot, rng, chunk: int = 100):
    """95% percentile interval of PR-AUC(b) - PR-AUC(a), firm-level resampling."""
    oa, ob = np.argsort(-a, kind="stable"), np.argsort(-b, kind="stable")
    ya, yb = y[oa], y[ob]
    deltas = []
    for start in range(0, n_boot, chunk):
        m = min(chunk, n_boot - start)
        counts = rng.multinomial(n_firms, np.full(n_firms, 1.0 / n_firms), size=m)
        w = counts[:, firm_idx].astype(float)
        deltas.append(average_precision(yb, w[:, ob]) - average_precision(ya, w[:, oa]))
    d = np.concatenate(deltas)
    d = d[~np.isnan(d)]
    return float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5)), float(d.std())


def power_cell(target: float, rho: float, base: dict, mu_b: float, firm_idx, n_firms: int,
               n_sims: int, n_boot: int, seed: int) -> dict:
    n = len(firm_idx)
    rng = np.random.default_rng(seed)
    detected, deltas, widths, lows = 0, [], [], []
    for _ in range(n_sims):
        y = draw_labels(rng, n)
        a, b = draw_scores(rng, y, base["mu"], mu_b, base["s"], rho)
        lo, hi, _ = paired_bootstrap_interval(y, a, b, firm_idx, n_firms, n_boot, rng)
        d = plain_ap(y, b) - plain_ap(y, a)
        deltas.append(d)
        lows.append(lo)
        widths.append(hi - lo)
        detected += lo > 0
    return {"target_pr_auc": target, "rho": rho, "n_sims": n_sims, "n_boot": n_boot,
            "power": detected / n_sims, "power_se": float(np.sqrt(max(detected / n_sims * (1 - detected / n_sims), 1e-12) / n_sims)),
            "mean_delta": float(np.mean(deltas)), "sd_delta": float(np.std(deltas)),
            "mean_ci_width": float(np.mean(widths))}


def load_test_firms() -> np.ndarray:
    preds = pd.read_csv(RESULTS / "baseline1_text_predictions.csv.gz")
    test = preds[preds.split == "test"]
    if int(test.label.sum()) != N_POS or len(test) - int(test.label.sum()) != N_NEG:
        raise RuntimeError("test composition differs from the frozen 145 / 15,756")
    return pd.factorize(test.gvkey)[0]


def observed_rho() -> dict:
    """Within-class rank correlation of the saved Baseline 1 and Baseline 2 test scores. Reads saved
    predictions only; no model is scored."""
    b1 = pd.read_csv(RESULTS / "baseline1_text_predictions.csv.gz")
    b2 = pd.read_csv(RESULTS / "baseline2_text_predictions.csv.gz")
    t = b1.merge(b2, on=["gvkey", "fyear", "split"], suffixes=("", "_b2"))
    t = t[t.split == "test"]
    return {str(c): float(spearmanr(t.baseline1[t.label == c], t.baseline2_nlp[t.label == c])[0]) for c in (0, 1)}


def run(n_sims: int = 300, n_boot: int = 200, calib_sims: int = 400, n_jobs: int = 4, out_dir: Path = RESULTS) -> dict:
    firm_idx = load_test_firms()
    n, n_firms = len(firm_idx), int(firm_idx.max()) + 1
    rho_obs = observed_rho()
    base = calibrate_base(n, calib_sims)
    print(f"base scorer: mu {base['mu']:.3f}, s {base['s']:.3f}, mean PR-AUC {base['mean_pr_auc']:.4f}; observed rho {rho_obs}", flush=True)
    targets = sorted({BASE_PR, *(round(BASE_PR * (1 + g), 5) for g in REL_GAINS), *ABS_TARGETS, *EXTRA_TARGETS})
    mus = dict(zip(targets, Parallel(n_jobs=n_jobs)(delayed(solve_mu)(t, base["s"], n, calib_sims) if t != BASE_PR
                                                     else delayed(lambda: base["mu"])() for t in targets), strict=True))
    rhos = sorted({*RHOS, round(float(np.mean(list(rho_obs.values()))), 2)})
    jobs = [(t, r) for t in targets for r in rhos]
    cells = Parallel(n_jobs=n_jobs)(delayed(power_cell)(t, r, base, mus[t], firm_idx, n_firms, n_sims, n_boot, SEED + i)
                                    for i, (t, r) in enumerate(jobs))
    for c in cells:
        c["mu"] = mus[c["target_pr_auc"]]
        c["relative_gain"] = c["target_pr_auc"] / BASE_PR - 1
    result = {
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"), "scored_anything": False,
        "composition": {"rows": n, "positives": N_POS, "negatives": N_NEG, "firms": n_firms, "prevalence": N_POS / n},
        "assumptions": {
            "model": "binormal; negatives N(0,1), positives N(mu,s^2); scorers share latent noise with within-class correlation rho",
            "base_calibration": base, "base_targets": {"pr_auc": BASE_PR, "roc_auc": BASE_ROC},
            "observed_within_class_spearman_b1_b2_test": rho_obs, "rhos": rhos,
            "decision_rule": "firm-level paired bootstrap 95% percentile interval of the PR-AUC difference; detected if lower bound > 0",
            "labels": "positives placed on random rows of the real test table (real firm clusters)",
            "n_sims": n_sims, "n_boot": n_boot, "seed": SEED, "relative_gains": list(REL_GAINS), "absolute_targets": list(ABS_TARGETS)},
        "cells": cells,
        "minimum_detectable_80pct": {str(r): mde(cells, r) for r in rhos},
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "power_analysis.json").write_text(json.dumps(result, indent=2) + "\n")
    (out_dir / "power_analysis.md").write_text(report(result))
    return result


def mde(cells: list[dict], rho: float, level: float = 0.8) -> dict | None:
    """Smallest target PR-AUC with power >= level, linearly interpolated between grid points."""
    c = sorted((x for x in cells if x["rho"] == rho), key=lambda x: x["target_pr_auc"])
    for lo, hi in zip(c, c[1:], strict=False):
        if lo["power"] < level <= hi["power"]:
            f = (level - lo["power"]) / (hi["power"] - lo["power"])
            t = lo["target_pr_auc"] + f * (hi["target_pr_auc"] - lo["target_pr_auc"])
            return {"pr_auc": round(t, 4), "relative_gain": round(t / BASE_PR - 1, 3)}
    return None


def report(res: dict) -> str:
    a = res["assumptions"]
    lines = ["# Power analysis: paired PR-AUC comparison on the frozen test set", "",
             f"Test composition: {res['composition']['positives']} positives, {res['composition']['negatives']:,} negatives, "
             f"{res['composition']['firms']:,} firms, prevalence {res['composition']['prevalence']:.2%}. Nothing was scored.", "",
             "## Assumptions", "",
             f"- Baseline scorer calibrated to ROC-AUC {a['base_targets']['roc_auc']} and mean PR-AUC {a['base_targets']['pr_auc']} "
             f"(mu {a['base_calibration']['mu']:.3f}, positive sd {a['base_calibration']['s']:.3f}).",
             "- The alternative scorer has the same noise structure and a larger positive shift so that its mean PR-AUC equals the target.",
             f"- Within-class correlation between the two scorers: rho in {a['rhos']}. The saved Baseline 1 / Baseline 2 test scores have "
             f"Spearman {a['observed_within_class_spearman_b1_b2_test']['0']:.2f} (negatives) and {a['observed_within_class_spearman_b1_b2_test']['1']:.2f} (positives).",
             f"- Decision rule: firm-level paired bootstrap ({a['n_boot']} resamples), detected when the 95% interval lower bound is above 0. "
             f"{a['n_sims']} simulated test sets per cell (power s.e. up to {0.5 / np.sqrt(a['n_sims']):.3f}).", "",
             "## Power by target PR-AUC", ""]
    rhos = a["rhos"]
    lines.append("| Target PR-AUC | Relative gain | " + " | ".join(f"power (rho={r})" for r in rhos) + " |")
    lines.append("|---:|---:|" + "---:|" * len(rhos))
    by = {}
    for c in res["cells"]:
        by.setdefault(c["target_pr_auc"], {})[c["rho"]] = c
    for t in sorted(by):
        lines.append(f"| {t:.4f} | {t / BASE_PR - 1:+.0%} | " + " | ".join(f"{by[t][r]['power']:.2f}" for r in rhos) + " |")
    lines += ["", "The first row (no improvement) is the false-positive rate of the decision rule; it should be about 0.025.", "",
              "## Smallest improvement detected with 80% power", ""]
    for r, m in res["minimum_detectable_80pct"].items():
        lines.append(f"- rho {r}: " + (f"PR-AUC about {m['pr_auc']:.4f} ({m['relative_gain']:+.0%} relative)" if m else "not reached on the grid"))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--n-sims", type=int, default=300)
    parser.add_argument("--n-boot", type=int, default=200)
    args = parser.parse_args()
    run(args.n_sims, args.n_boot)
    sys.exit(0)
