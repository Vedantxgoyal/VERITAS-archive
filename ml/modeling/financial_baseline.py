"""Baseline 1: financial-only model (EXPERIMENT_PROTOCOL.md sections 8-11).

Two stages, run once per population ("text" = the multimodal research dataset, "financial" =
the full benchmark, reported separately):

  tune   fit on purged train, score validation only; grid search of logistic regression and
         LightGBM; the learner is chosen by validation PR-AUC (LightGBM only if a paired firm-level
         bootstrap gives its gain a lower bound above zero); the choice is written to disk.
  final  read the frozen choice, refit on purged train + purged validation, score the test and
         late sets once each through the ledger, with B0 (Altman Z, no fitting) as the comparison;
         predictions and point metrics are saved immediately.
  analyze  firm-level paired bootstrap from the saved predictions (no scoring, re-runnable).

Every fit goes through the fit-set guard, the split table is checked against its manifest hash,
and test and late are never read in the tune stage.
"""

import argparse
import hashlib
import json
import sys
import time
from datetime import UTC, datetime
from itertools import product
from pathlib import Path

import evaluation as ev
import financial_features as ff
import lightgbm
import numpy as np
import pandas as pd
import sklearn
from lightgbm import LGBMClassifier
from sklearn.linear_model import LogisticRegression

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dataset"))
import split_assignment as sa  # noqa: E402

MODEL_ID = "baseline1_financial"
B0_ID = "b0_altman_z"
KEYS = ["gvkey", "fyear"]
SEEDS = (0, 1, 2, 3, 4)
LR_GRID = {"C": [0.01, 0.1, 1, 10], "class_weight": [None, "balanced"]}
GBM_GRID = {
    "num_leaves": [7, 15],
    "learning_rate": [0.03, 0.1],
    "n_estimators": [200, 500],
    "min_child_samples": [50, 200],
    "weighting": ["none", "sqrt"],
}
HERE = Path(__file__).resolve().parent


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def contract() -> dict:
    """The frozen split contract; refuse to run if the split table or protocol changed."""
    manifest = json.loads(sa.MANIFEST_PATH.read_text())
    if sha256(sa.SPLITS_PATH) != manifest["output"]["sha256"]:
        raise RuntimeError("splits_v1.csv.gz does not match splits_v1.json")
    if sha256(sa.PROTOCOL_PATH) != manifest["protocol"]["sha256"]:
        raise RuntimeError("EXPERIMENT_PROTOCOL.md changed since splits_v1.json was written")
    if manifest["tests"]["summary"]["failed"]:
        raise RuntimeError("splits_v1.json records failing leakage tests")
    return {"splits_sha256": manifest["output"]["sha256"], "protocol_sha256": manifest["protocol"]["sha256"],
            "splits_manifest_sha256": sha256(sa.MANIFEST_PATH),
            "dataset_manifest_sha256": sha256(sa.DATASET_MANIFEST)}


def prepare() -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    pins = contract()
    splits = pd.read_csv(sa.SPLITS_PATH, keep_default_na=False)
    for col in ("eligible_text", "purge", "in_fit_tuning", "in_fit_final"):
        splits[col] = splits[col].astype(bool)
    sa.validate(splits)
    features = ff.build_features(ff.load_panel())
    data = splits.merge(features, on=KEYS, how="left", validate="one_to_one")
    if data[ff.FEATURES].isna().all(axis=1).any():
        raise RuntimeError("rows without any features")
    return data, splits, pins


def fit_preprocessors(data, splits, stage, population):
    fit = sa.fit_rows(data, stage, population)
    scaled = ff.Preprocessor(scale=True).fit(fit[ff.FEATURES], fit[KEYS], splits, stage, population)
    raw = ff.Preprocessor(scale=False).fit(fit[ff.FEATURES], fit[KEYS], splits, stage, population)
    return fit, scaled, raw


def make_gbm(params: dict, seed: int, pos_weight: float) -> LGBMClassifier:
    return LGBMClassifier(
        n_estimators=params["n_estimators"], learning_rate=params["learning_rate"],
        num_leaves=params["num_leaves"], min_child_samples=params["min_child_samples"],
        subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
        scale_pos_weight=pos_weight if params["weighting"] == "sqrt" else 1.0,
        random_state=seed, n_jobs=2, verbose=-1, deterministic=True, force_row_wise=True,
    )


def gbm_scores(params, x_fit, y_fit, x_eval, seeds=SEEDS):
    weight = float(np.sqrt((y_fit == 0).sum() / max((y_fit == 1).sum(), 1)))
    models = [make_gbm(params, s, weight).fit(x_fit, y_fit) for s in seeds]
    return np.mean([m.predict_proba(x_eval)[:, 1] for m in models], axis=0), models


def fit_lr(params, x_fit, y_fit) -> LogisticRegression:
    model = LogisticRegression(C=params["C"], class_weight=params["class_weight"], max_iter=5000, random_state=0)
    return model.fit(x_fit, y_fit)


def lr_scores(params, x_fit, y_fit, x_eval):
    model = fit_lr(params, x_fit, y_fit)
    return model.decision_function(x_eval), model


def altman_scores(rows: pd.DataFrame, fit_rows: pd.DataFrame) -> np.ndarray:
    """B0: published Altman Z read as risk (a low Z scores high); no fitting. A missing Z takes the
    fit-set median so that it never ranks as the riskiest or the safest row."""
    fill = float(np.nanmedian(fit_rows["z_score"]))
    return -rows["z_score"].fillna(fill).to_numpy(dtype=float)


def code_hashes() -> dict:
    return {p.name: sha256(p) for p in (HERE / "financial_baseline.py", HERE / "financial_features.py", HERE / "evaluation.py")}


def tuning_path(population: str, out_dir: Path) -> Path:
    return out_dir / f"baseline1_{population}_tuning.json"


def tune(population: str, out_dir: Path = ev.RESULTS, lr_grid=None, gbm_grid=None, seeds=SEEDS,
         n_boot: int = ev.N_BOOT) -> dict:
    lr_grid, gbm_grid = lr_grid or LR_GRID, gbm_grid or GBM_GRID
    data, splits, pins = prepare()
    fit, scaled, raw = fit_preprocessors(data, splits, "tuning", population)
    val = sa.eval_rows(data, "validation", population)
    y_fit, y_val = fit.label.to_numpy(), val.label.to_numpy()
    xf_s, xv_s = scaled.transform(fit[ff.FEATURES]), scaled.transform(val[ff.FEATURES])
    xf_r, xv_r = raw.transform(fit[ff.FEATURES]), raw.transform(val[ff.FEATURES])
    print(f"[{population}] tune: fit {len(fit)} rows / {int(y_fit.sum())} positives, "
          f"validation {len(val)} / {int(y_val.sum())}", flush=True)

    grid_results, best = [], {}
    for values in product(*lr_grid.values()):
        params = dict(zip(lr_grid, values, strict=True))
        score, _ = lr_scores(params, xf_s, y_fit, xv_s)
        row = {"family": "lr", "params": params, "val_pr_auc": ev.pr_auc(y_val, score), "val_roc_auc": ev.roc_auc(y_val, score)}
        grid_results.append(row)
        if "lr" not in best or row["val_pr_auc"] > best["lr"]["val_pr_auc"]:
            best["lr"] = {**row, "score": score}
    started = time.time()
    for values in product(*gbm_grid.values()):
        params = dict(zip(gbm_grid, values, strict=True))
        score, _ = gbm_scores(params, xf_r, y_fit, xv_r, seeds)
        row = {"family": "gbm", "params": params, "val_pr_auc": ev.pr_auc(y_val, score), "val_roc_auc": ev.roc_auc(y_val, score)}
        grid_results.append(row)
        if "gbm" not in best or row["val_pr_auc"] > best["gbm"]["val_pr_auc"]:
            best["gbm"] = {**row, "score": score}
    print(f"[{population}] grid done ({len(grid_results)} configs, GBM {time.time() - started:.0f}s)", flush=True)

    boot = ev.cluster_bootstrap(y_val, {"lr": best["lr"]["score"], "gbm": best["gbm"]["score"]},
                                val.gvkey.to_numpy(), baseline="lr", n_boot=n_boot)
    gain = boot["versus_baseline"]["gbm"]
    family = "gbm" if gain["ci95"][0] > 0 else "lr"
    chosen = {k: best[family][k] for k in ("family", "params", "val_pr_auc", "val_roc_auc")}
    b0 = altman_scores(val, fit)
    result = {
        "stage": "tune", "population": population, "model_id": MODEL_ID,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "contract": pins, "code_sha256": code_hashes(),
        "versions": {"sklearn": sklearn.__version__, "lightgbm": lightgbm.__version__, "numpy": np.__version__, "pandas": pd.__version__},
        "fit_set": {"stage": "tuning", "rows": len(fit), "positives": int(y_fit.sum())},
        "validation": {"rows": len(val), "positives": int(y_val.sum())},
        "features": ff.FEATURES, "preprocessing": {"scaled": scaled.summary(), "unscaled": raw.summary()},
        "grids": {"lr": {k: v for k, v in lr_grid.items()}, "gbm": {k: v for k, v in gbm_grid.items()}, "gbm_seeds": list(seeds)},
        "grid_results": grid_results,
        "selection": {
            "rule": "family with the higher validation PR-AUC only if the paired firm-level bootstrap lower bound of GBM minus LR is above zero; otherwise LR",
            "best_lr": {k: best["lr"][k] for k in ("params", "val_pr_auc")},
            "best_gbm": {k: best["gbm"][k] for k in ("params", "val_pr_auc")},
            "gbm_minus_lr_pr_auc": gain, "chosen": chosen,
        },
        "validation_metrics": {"chosen_model": ev.metric_table(y_val, best[family]["score"]), "b0_altman_z": ev.metric_table(y_val, b0)},
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    tuning_path(population, out_dir).write_text(json.dumps(result, indent=2) + "\n")
    print(f"[{population}] chosen {family} {chosen['params']} (val PR-AUC {chosen['val_pr_auc']:.4f}); "
          f"GBM-LR delta {gain['delta']:+.4f} CI {gain['ci95'][0]:+.4f}..{gain['ci95'][1]:+.4f}", flush=True)
    return result


def final(population: str, out_dir: Path = ev.RESULTS, score_splits=("test", "late"), ledger=None,
          seeds=SEEDS) -> dict:
    tuning = json.loads(tuning_path(population, out_dir).read_text())
    data, splits, pins = prepare()
    if tuning["contract"] != pins:
        raise RuntimeError("the split contract changed since tuning")
    if tuning["code_sha256"] != code_hashes():
        raise RuntimeError("model, feature or evaluation code changed since tuning; re-run tune")
    chosen = tuning["selection"]["chosen"]
    ledger = ledger or ev.default_ledger()
    fit, scaled, raw = fit_preprocessors(data, splits, "final", population)
    y_fit = fit.label.to_numpy()
    print(f"[{population}] final: refit {chosen['family']} on {len(fit)} rows / {int(y_fit.sum())} positives", flush=True)
    if chosen["family"] == "lr":
        model = fit_lr(chosen["params"], scaled.transform(fit[ff.FEATURES]), y_fit)

        def predict(rows):
            return model.decision_function(scaled.transform(rows[ff.FEATURES]))

        names = scaled.feature_names()
        importance = np.abs(model.coef_[0])
    else:
        weight = float(np.sqrt((y_fit == 0).sum() / max((y_fit == 1).sum(), 1)))
        x_fit = raw.transform(fit[ff.FEATURES])
        models = [make_gbm(chosen["params"], s, weight).fit(x_fit, y_fit) for s in seeds]

        def predict(rows):
            x = raw.transform(rows[ff.FEATURES])
            return np.mean([m.predict_proba(x)[:, 1] for m in models], axis=0)

        names = raw.feature_names()
        importance = np.mean([m.booster_.feature_importance("gain") for m in models], axis=0)

    results = {"stage": "final", "population": population, "model_id": MODEL_ID, "chosen": chosen,
               "created_at": datetime.now(UTC).isoformat(timespec="seconds"), "contract": pins,
               "code_sha256": code_hashes(), "tuning_file_sha256": sha256(tuning_path(population, out_dir)),
               "fit_set": {"stage": "final", "rows": len(fit), "positives": int(y_fit.sum())},
               "scored_splits": list(score_splits), "splits": {}, "ledger": str(ledger.path.name)}
    order = np.argsort(-importance)[:15]
    results["top_features"] = [{"feature": names[i], "importance": float(importance[i])} for i in order]
    out_dir.mkdir(parents=True, exist_ok=True)
    predictions = []
    for split in score_splits:
        rows = sa.eval_rows(data, split, population)
        b1 = ev.score_once(ledger, MODEL_ID, split, population, lambda r=rows: predict(r))
        b0 = ev.score_once(ledger, B0_ID, split, population, lambda r=rows: altman_scores(r, fit))
        predictions.append(rows[[*KEYS, "split", "label"]].assign(baseline1=b1, b0_altman_z=b0))
        # save the scores before anything else can fail: the ledger will not allow a second look
        pd.concat(predictions).to_csv(out_dir / f"baseline1_{population}_predictions.csv.gz", index=False,
                                      compression={"method": "gzip", "mtime": 0})
        y = rows.label.to_numpy()
        results["splits"][split] = {"baseline1": ev.metric_table(y, b1), "b0_altman_z": ev.metric_table(y, b0)}
        (out_dir / f"baseline1_{population}_results.json").write_text(json.dumps(results, indent=2) + "\n")
        print(f"[{population}] {split}: PR-AUC {results['splits'][split]['baseline1']['pr_auc']:.4f} "
              f"(B0 {results['splits'][split]['b0_altman_z']['pr_auc']:.4f}, "
              f"prevalence {results['splits'][split]['baseline1']['prevalence']:.4f})", flush=True)
    return results


def analyze(population: str, out_dir: Path = ev.RESULTS, n_boot: int = ev.N_BOOT) -> dict:
    """Firm-level paired bootstrap of Baseline 1 against B0 from the saved predictions. It never
    scores a model, so it needs no ledger entry and can be re-run."""
    preds = pd.read_csv(out_dir / f"baseline1_{population}_predictions.csv.gz")
    analysis = {"population": population, "n_boot": n_boot, "seed": 20260915, "splits": {},
                "note": "intervals are unadjusted; the Holm family is applied when all comparisons exist"}
    for split, rows in preds.groupby("split", sort=False):
        y, firms = rows.label.to_numpy(), rows.gvkey.to_numpy()
        scores = {"baseline1": rows.baseline1.to_numpy(), "b0_altman_z": rows.b0_altman_z.to_numpy()}
        analysis["splits"][split] = {
            metric: ev.cluster_bootstrap(y, scores, firms, baseline="b0_altman_z", metric=metric, n_boot=n_boot)
            for metric in ev.METRICS
        }
        d = analysis["splits"][split]["pr_auc"]
        print(f"[{population}] {split}: baseline1 PR-AUC {d['models']['baseline1']['estimate']:.4f} "
              f"CI {d['models']['baseline1']['ci95'][0]:.4f}..{d['models']['baseline1']['ci95'][1]:.4f}; "
              f"minus B0: {d['versus_baseline']['baseline1']['delta']:+.4f} "
              f"CI {d['versus_baseline']['baseline1']['ci95'][0]:+.4f}..{d['versus_baseline']['baseline1']['ci95'][1]:+.4f}",
              flush=True)
    (out_dir / f"baseline1_{population}_analysis.json").write_text(json.dumps(analysis, indent=2) + "\n")
    return analysis


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--stage", choices=["tune", "final", "analyze"], required=True)
    parser.add_argument("--population", choices=["text", "financial"], required=True)
    args = parser.parse_args()
    {"tune": tune, "final": final, "analyze": analyze}[args.stage](args.population)
