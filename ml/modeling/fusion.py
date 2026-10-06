"""Phase 2: Financial + NLP fusion by out-of-fold stacking (EXPERIMENT_PROTOCOL.md sections 8-11).

  Financial features ──────┐
                           ├──> fusion logistic regression ──> risk score
  NLP out-of-fold score ───┘

Leakage control
  * The fusion model is fitted on NLP scores that came from NLP models which never saw the scored row:
    fit rows are split into firm-grouped folds (`grouped_folds`, constant within a firm, so an AAER
    event cannot straddle folds); each fold's NLP model, TF-IDF IDF and financial preprocessor are
    fitted on the other folds only. The vocabulary is the stage's label-free document-frequency
    vocabulary from the cached counts (fit rows only, never evaluation rows).
  * Validation and test NLP scores come from one NLP model fitted on all fit rows of the stage, so
    they are produced by a model that never saw those rows. Every fit passes `assert_fit_only`.
  * Stages mirror Baselines 1 and 2: `tune` fits on purged train and scores validation only;
    `final` refits on purged train + validation and scores test and late once through the ledger,
    and only runs with `--approve-test-look`. Fusion configurations are chosen on validation PR-AUC.

Two fusion forms are compared on validation: "features" (standardised financial features plus the NLP
score) and "scores" (the financial and NLP out-of-fold scores only).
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
import financial_baseline as fb
import financial_features as ff
import nlp_baseline as nb
import nlp_features as nf
import numpy as np
import pandas as pd
import scipy.sparse as sp
import sklearn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dataset"))
import split_assignment as sa  # noqa: E402

MODEL_ID = "fusion_fin_nlp"
POPULATION = "text"
KEYS = fb.KEYS
N_FOLDS = 5
FOLD_SEED = 0
FORMS = ("features", "scores")
GRID = {"form": list(FORMS), "C": [0.01, 0.1, 1, 10], "class_weight": [None, "balanced"]}
HERE = Path(__file__).resolve().parent


def code_hashes() -> dict:
    names = ("fusion.py", "nlp_baseline.py", "nlp_features.py", "financial_baseline.py", "financial_features.py", "evaluation.py")
    return {n: nb.sha256_file(HERE / n) for n in names}


def tuning_path(out_dir: Path) -> Path:
    return out_dir / "fusion_text_tuning.json"


def prepare(limit: int | None = None):
    """Text rows with Item 7 text and financial features, ordered as the cached counts."""
    data, splits, pins = nb.prepare_text(limit)
    features = ff.build_features(ff.load_panel())
    data = data.merge(features, on=KEYS, how="left", validate="one_to_one")
    return data, splits, pins


def load_counts(data, variant: str, root: Path = nb.NLP_DIR) -> tuple[dict, dict]:
    """Like nlp_baseline.load_counts but reads only the blocks the chosen NLP variant uses."""
    meta = json.loads((root / "counts_meta.json").read_text())
    if meta["order_sha256"] != nb.order_hash(data) or meta["splits_sha256"] != sa.sha256(sa.SPLITS_PATH):
        raise RuntimeError("cached counts do not match the current rows or split table; rebuild them")
    blocks = nb.VARIANTS[variant]
    counts = {b: sp.load_npz(root / f"{b}_counts.npz").tocsr() for b in blocks}
    vocabs = {b: json.loads((root / f"{b}_vocab.json").read_text()) for b in blocks}
    return counts, vocabs


class Zscore:
    """Standardiser fitted on the fit rows' out-of-fold scores."""

    def fit(self, v: np.ndarray) -> "Zscore":
        v = np.asarray(v, dtype=float)
        self.mean, self.std = float(v.mean()), float(v.std()) or 1.0
        return self

    def transform(self, v: np.ndarray) -> np.ndarray:
        return (np.asarray(v, dtype=float) - self.mean) / self.std


class Stack:
    """Out-of-fold NLP and financial scores for the fit rows of one stage, plus the all-fit-rows
    NLP and financial models that score evaluation rows."""

    def __init__(self, data, splits, counts, vocabs, stage: str, nlp: dict, fin_params: dict,
                 n_folds: int = N_FOLDS, seed: int = FOLD_SEED) -> None:
        self.data, self.splits, self.stage = data, splits, stage
        self.nlp, self.fin_params = nlp, fin_params
        self.stages = [nf.TfidfStage(counts[b], vocabs[b], stage) for b in nb.VARIANTS[nlp["variant"]]]
        flag = "in_fit_tuning" if stage == "tuning" else "in_fit_final"
        self.fit_idx = np.flatnonzero(data[flag].to_numpy())
        sa.assert_fit_only(data.iloc[self.fit_idx][KEYS], splits, stage, POPULATION)
        self.y_fit = data.label.to_numpy()[self.fit_idx]
        self.folds = sa.grouped_folds(data.gvkey.iloc[self.fit_idx], n_folds, seed).to_numpy()
        self.n_folds = n_folds

    def _nlp_design(self, fit_rows: np.ndarray, rows: list[np.ndarray]) -> list[sp.csr_matrix]:
        """TF-IDF with IDF fitted on `fit_rows` only, for each array of rows."""
        keys = self.data.iloc[fit_rows][KEYS]
        for st in self.stages:
            st.fit(fit_rows, keys, self.splits, POPULATION)
        return [sp.hstack([st.transform(r) for st in self.stages], format="csr") for r in rows]

    def _fin_fit(self, rows: np.ndarray):
        fit = self.data.iloc[rows]
        pre = ff.Preprocessor(scale=True).fit(fit[ff.FEATURES], fit[KEYS], self.splits, self.stage, POPULATION)
        model = fb.fit_lr(self.fin_params, pre.transform(fit[ff.FEATURES]), fit.label.to_numpy())
        return pre, model

    def fit(self) -> "Stack":
        n = len(self.fit_idx)
        self.nlp_oof, self.fin_oof = np.full(n, np.nan), np.full(n, np.nan)
        label = self.data.label.to_numpy()
        for k in range(self.n_folds):
            held = self.folds == k
            tr_rows, ho_rows = self.fit_idx[~held], self.fit_idx[held]
            if set(self.data.gvkey.iloc[tr_rows]) & set(self.data.gvkey.iloc[ho_rows]):
                raise sa.LeakageError("a firm appears in both the training and held-out part of a fold")
            x_tr, x_ho = self._nlp_design(tr_rows, [tr_rows, ho_rows])
            self.nlp_oof[held] = nb.fit_lr(x_tr, label[tr_rows], self.nlp).decision_function(x_ho)
            pre, model = self._fin_fit(tr_rows)
            self.fin_oof[held] = model.decision_function(pre.transform(self.data.iloc[ho_rows][ff.FEATURES]))
        # models on all fit rows: these score evaluation rows
        (x_fit,) = self._nlp_design(self.fit_idx, [self.fit_idx])
        self.nlp_full = nb.fit_lr(x_fit, self.y_fit, self.nlp)
        self.fin_pre, self.fin_full = self._fin_fit(self.fit_idx)
        self.z_nlp, self.z_fin = Zscore().fit(self.nlp_oof), Zscore().fit(self.fin_oof)
        return self

    def eval_scores(self, rows: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Financial and NLP scores of evaluation rows from the all-fit-rows models."""
        x = sp.hstack([st.transform(rows) for st in self.stages], format="csr")  # stages hold the all-fit-rows IDF
        fin = self.fin_full.decision_function(self.fin_pre.transform(self.data.iloc[rows][ff.FEATURES]))
        return fin, self.nlp_full.decision_function(x)

    def design(self, form: str, fin_score: np.ndarray, nlp_score: np.ndarray, rows: np.ndarray | None) -> np.ndarray:
        """Fusion input. `rows` is None for the fit rows (financial features come from the data)."""
        if form == "scores":
            return np.column_stack([self.z_fin.transform(fin_score), self.z_nlp.transform(nlp_score)])
        idx = self.fit_idx if rows is None else rows
        fin = self.fin_pre.transform(self.data.iloc[idx][ff.FEATURES])
        return np.column_stack([fin, self.z_nlp.transform(nlp_score)])

    def fit_design(self, form: str) -> np.ndarray:
        return self.design(form, self.fin_oof, self.nlp_oof, None)


class Fusion:
    """A fitted fusion model: Stack + the chosen form and logistic regression."""

    def __init__(self, stack: Stack, form: str, params: dict) -> None:
        self.stack, self.form, self.params = stack, form, params
        self.model = fb.fit_lr(params, stack.fit_design(form), stack.y_fit)

    def predict(self, rows: np.ndarray) -> np.ndarray:
        """Columns: fusion score, financial score, NLP score."""
        fin, nlp = self.stack.eval_scores(rows)
        z = self.stack.design(self.form, fin, nlp, rows)
        return np.column_stack([self.model.decision_function(z), fin, nlp])


def tune(out_dir: Path = ev.RESULTS, root: Path = nb.NLP_DIR, data=None, splits=None, pins=None, grid=None,
         n_boot: int = ev.N_BOOT, n_folds: int = N_FOLDS) -> dict:
    grid = grid or GRID
    fin_tuning = json.loads(fb.tuning_path(POPULATION, out_dir).read_text())
    nlp_tuning = json.loads(nb.tuning_path(out_dir).read_text())
    fin_cfg, nlp_cfg = fin_tuning["selection"]["chosen"], nlp_tuning["selection"]["chosen"]
    if fin_cfg["family"] != "lr":
        raise RuntimeError("fusion expects the logistic-regression Baseline 1")
    if data is None:
        data, splits, pins = prepare()
    if fin_tuning["contract"] != pins or nlp_tuning["contract"] != pins:
        raise RuntimeError("the split contract changed since the baselines were tuned")
    counts, vocabs = load_counts(data, nlp_cfg["variant"], root)
    started = time.time()
    stack = Stack(data, splits, counts, vocabs, "tuning", nlp_cfg["params"] | {"variant": nlp_cfg["variant"]}, fin_cfg["params"], n_folds).fit()
    print(f"tune: out-of-fold scores for {len(stack.fit_idx)} rows / {int(stack.y_fit.sum())} positives ({time.time() - started:.0f}s)", flush=True)
    val_idx = np.flatnonzero((data.split == "validation").to_numpy())
    y_val = data.label.to_numpy()[val_idx]
    fin_val, nlp_val = stack.eval_scores(val_idx)
    results, best = [], None
    for values in product(*grid.values()):
        params = dict(zip(grid, values, strict=True))
        form = params.pop("form")
        fusion = Fusion(stack, form, params)
        z = stack.design(form, fin_val, nlp_val, val_idx)
        score = fusion.model.decision_function(z)
        row = {"form": form, "params": params, "val_pr_auc": ev.pr_auc(y_val, score), "val_roc_auc": ev.roc_auc(y_val, score)}
        results.append(row)
        if best is None or row["val_pr_auc"] > best["row"]["val_pr_auc"]:
            best = {"row": row, "score": score}
        print(f"  {form:8s} {params} PR-AUC {row['val_pr_auc']:.4f}", flush=True)
    chosen = best["row"]
    scores = {"fusion": best["score"], "financial": fin_val, "nlp": nlp_val}
    boot = ev.cluster_bootstrap(y_val, scores, data.gvkey.to_numpy()[val_idx], baseline="financial", n_boot=n_boot)
    result = {
        "stage": "tune", "population": POPULATION, "model_id": MODEL_ID,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"), "contract": pins, "code_sha256": code_hashes(),
        "versions": {"sklearn": sklearn.__version__, "numpy": np.__version__, "pandas": pd.__version__},
        "components": {"financial": fin_cfg, "nlp": nlp_cfg,
                       "financial_tuning_sha256": nb.sha256_file(fb.tuning_path(POPULATION, out_dir)),
                       "nlp_tuning_sha256": nb.sha256_file(nb.tuning_path(out_dir))},
        "oof": {"folds": n_folds, "fold_seed": FOLD_SEED, "grouping": "gvkey", "fit_rows": len(stack.fit_idx),
                "fit_positives": int(stack.y_fit.sum()),
                "oof_nlp_pr_auc_fit_rows": ev.pr_auc(stack.y_fit, stack.nlp_oof),
                "oof_financial_pr_auc_fit_rows": ev.pr_auc(stack.y_fit, stack.fin_oof)},
        "validation": {"rows": len(val_idx), "positives": int(y_val.sum())},
        "grid": grid, "grid_results": results,
        "selection": {"rule": "highest validation PR-AUC over fusion form, C and class weight", "chosen": chosen},
        "validation_metrics": {k: ev.metric_table(y_val, s) for k, s in scores.items()},
        "validation_bootstrap": boot,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    tuning_path(out_dir).write_text(json.dumps(result, indent=2) + "\n")
    v = boot["versus_baseline"]["fusion"]
    print(f"chosen {chosen['form']} {chosen['params']} (val PR-AUC {chosen['val_pr_auc']:.4f}); fusion minus financial "
          f"{v['delta']:+.4f} CI [{v['ci95'][0]:+.4f}, {v['ci95'][1]:+.4f}]", flush=True)
    return result


def final(out_dir: Path = ev.RESULTS, root: Path = nb.NLP_DIR, data=None, splits=None, pins=None,
          score_splits=("test", "late"), ledger=None, approved: bool = False) -> dict:
    """Refit on purged train + validation and score test/late once each. Needs approved=True."""
    if not approved and any(s in sa.SCORED_ONCE for s in score_splits):
        raise PermissionError("scoring test or late consumes the score-once ledger; pass approved=True (--approve-test-look)")
    tuning = json.loads(tuning_path(out_dir).read_text())
    if data is None:
        data, splits, pins = prepare()
    if tuning["contract"] != pins:
        raise RuntimeError("the split contract changed since tuning")
    if tuning["code_sha256"] != code_hashes():
        raise RuntimeError("fusion, NLP, feature or evaluation code changed since tuning; re-run tune")
    comp, chosen = tuning["components"], tuning["selection"]["chosen"]
    counts, vocabs = load_counts(data, comp["nlp"]["variant"], root)
    ledger = ledger or ev.default_ledger()
    stack = Stack(data, splits, counts, vocabs, "final", comp["nlp"]["params"] | {"variant": comp["nlp"]["variant"]},
                  comp["financial"]["params"]).fit()
    fusion = Fusion(stack, chosen["form"], chosen["params"])
    print(f"final: refit {chosen['form']} {chosen['params']} on {len(stack.fit_idx)} rows / {int(stack.y_fit.sum())} positives", flush=True)
    results = {"stage": "final", "population": POPULATION, "model_id": MODEL_ID, "chosen": chosen,
               "created_at": datetime.now(UTC).isoformat(timespec="seconds"), "contract": pins, "code_sha256": code_hashes(),
               "tuning_file_sha256": nb.sha256_file(tuning_path(out_dir)),
               "fit_set": {"stage": "final", "rows": len(stack.fit_idx), "positives": int(stack.y_fit.sum())},
               "scored_splits": list(score_splits), "splits": {}}
    out_dir.mkdir(parents=True, exist_ok=True)
    preds = []
    for split in score_splits:
        idx = np.flatnonzero((data.split == split).to_numpy())
        out = ev.score_once(ledger, MODEL_ID, split, POPULATION, lambda i=idx: fusion.predict(i))
        rows = data.iloc[idx]
        preds.append(rows[[*KEYS, "split", "label"]].assign(fusion=out[:, 0], fusion_financial_component=out[:, 1],
                                                            fusion_nlp_component=out[:, 2]))
        # saved before anything else can fail: the ledger will not allow a second look
        pd.concat(preds).to_csv(out_dir / "fusion_text_predictions.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
        results["splits"][split] = ev.metric_table(rows.label.to_numpy(), out[:, 0])
        (out_dir / "fusion_text_results.json").write_text(json.dumps(results, indent=2) + "\n")
        m = results["splits"][split]
        print(f"{split}: PR-AUC {m['pr_auc']:.4f} (prevalence {m['prevalence']:.4f}), ROC-AUC {m['roc_auc']:.3f}", flush=True)
    return results


def analyze(out_dir: Path = ev.RESULTS, n_boot: int = ev.N_BOOT) -> dict:
    """Paired firm-level bootstrap from saved predictions. Primary: fusion minus Baseline 1 (PR-AUC)."""
    fu = pd.read_csv(out_dir / "fusion_text_predictions.csv.gz")
    b1 = pd.read_csv(out_dir / "baseline1_text_predictions.csv.gz")
    b2 = pd.read_csv(out_dir / "baseline2_text_predictions.csv.gz")
    m = fu.merge(b1.drop(columns="label"), on=[*KEYS, "split"], validate="one_to_one").merge(
        b2.drop(columns="label"), on=[*KEYS, "split"], validate="one_to_one")
    if len(m) != len(fu):
        raise RuntimeError("fusion, Baseline 1 and Baseline 2 predictions are not on identical rows")
    analysis = {"population": POPULATION, "n_boot": n_boot, "baseline": "baseline1", "primary_metric": "pr_auc",
                "note": "unadjusted intervals; Holm correction is applied in the calibration/statistics phase", "splits": {}}
    for split, rows in m.groupby("split", sort=False):
        scores = {"fusion": rows.fusion.to_numpy(), "baseline1": rows.baseline1.to_numpy(), "baseline2_nlp": rows.baseline2_nlp.to_numpy()}
        analysis["splits"][split] = {metric: ev.cluster_bootstrap(rows.label.to_numpy(), scores, rows.gvkey.to_numpy(),
                                                                  baseline="baseline1", metric=metric, n_boot=n_boot)
                                     for metric in ev.METRICS}
        d = analysis["splits"][split]["pr_auc"]
        v = d["versus_baseline"]["fusion"]
        print(f"{split}: fusion {d['models']['fusion']['estimate']:.4f}, Baseline 1 {d['models']['baseline1']['estimate']:.4f}; "
              f"fusion minus Baseline 1 {v['delta']:+.4f} CI [{v['ci95'][0]:+.4f}, {v['ci95'][1]:+.4f}]", flush=True)
    (out_dir / "fusion_text_analysis.json").write_text(json.dumps(analysis, indent=2) + "\n")
    return analysis


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--stage", choices=["tune", "final", "analyze"], required=True)
    parser.add_argument("--approve-test-look", action="store_true", help="required for the final stage")
    args = parser.parse_args()
    if args.stage == "final":
        final(approved=args.approve_test_look)
    else:
        {"tune": tune, "analyze": analyze}[args.stage]()
