"""Baseline 2: MD&A text only (EXPERIMENT_PROTOCOL.md sections 8-11).

Same rows, same split table, same fit-set guard and same ledger as Baseline 1; no financial
features. Population is the text-eligible dataset (text exists only there).

  counts   tokenise Item 7 once per block over the union of the stage vocabularies (fit rows only)
  tune     TF-IDF + logistic regression, grid over variant {word, char, word+char}, C and class
           weight, chosen by validation PR-AUC; reads validation only
  final    refit on purged train + purged validation, score test and late once each (ledger)
  analyze  firm-level paired bootstrap against Baseline 1 and B0 from the saved predictions
  ablate   scalar text features as a secondary ablation, VALIDATION ONLY (never scored on test)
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
import mdna_text
import nlp_features as nf
import numpy as np
import pandas as pd
import scipy.sparse as sp
import sklearn
from financial_features import Preprocessor
from joblib import Parallel, delayed
from sklearn.linear_model import LogisticRegression

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dataset"))
import split_assignment as sa  # noqa: E402
from common import PROCESSED  # noqa: E402

MODEL_ID = "baseline2_nlp"
POPULATION = "text"
KEYS = ["gvkey", "fyear"]
NLP_DIR = PROCESSED / "nlp"
VARIANTS = {"word": ["word"], "char": ["char"], "word+char": ["word", "char"]}
GRID = {"C": [0.1, 1, 10, 100], "class_weight": [None, "balanced"]}
HERE = Path(__file__).resolve().parent


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def code_hashes() -> dict:
    names = ("nlp_baseline.py", "nlp_features.py", "financial_baseline.py", "financial_features.py", "evaluation.py")
    return {n: sha256_file(HERE / n) for n in names}


def prepare_text(limit: int | None = None) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Text-eligible rows with their Item 7 text, ordered by (fyear, gvkey). `limit` keeps every
    positive and the first `limit` negatives of each split (for fast tests only)."""
    pins = fb.contract()
    splits = pd.read_csv(sa.SPLITS_PATH, keep_default_na=False)
    for col in ("eligible_text", "purge", "in_fit_tuning", "in_fit_final"):
        splits[col] = splits[col].astype(bool)
    sa.validate(splits)
    rows = splits[splits.eligible_text].copy()
    if limit:
        keep = rows.label == 1
        for split in rows.split.unique():
            neg = rows[(rows.split == split) & (rows.label == 0)].head(limit).index
            keep.loc[neg] = True
        rows = rows[keep]
    text = mdna_text.load_mdna()
    data = rows.merge(text[[*KEYS, "text"]], on=KEYS, how="left", validate="one_to_one")
    if data.text.isna().any():
        raise RuntimeError("rows without MD&A text")
    return data.sort_values(["fyear", "gvkey"]).reset_index(drop=True), splits, pins


def order_hash(data: pd.DataFrame) -> str:
    return hashlib.sha256("\n".join(f"{g}-{y}" for g, y in zip(data.gvkey, data.fyear, strict=True)).encode()).hexdigest()


def build_counts(data, splits, root: Path = NLP_DIR, n_jobs: int = 2) -> dict:
    """Choose each block's vocabularies from fit rows only, then count every row once."""
    root.mkdir(parents=True, exist_ok=True)
    tuning = data[data.in_fit_tuning]
    final_only = data[data.in_fit_final & ~data.in_fit_tuning]
    sa.assert_fit_only(tuning[KEYS], splits, "tuning", POPULATION)
    sa.assert_fit_only(pd.concat([tuning, final_only])[KEYS], splits, "final", POPULATION)
    texts = data.text.tolist()
    meta = {"rows": len(data), "order_sha256": order_hash(data), "splits_sha256": sa.sha256(sa.SPLITS_PATH),
            "blocks": {}}
    for block in nf.BLOCKS:
        started = time.time()
        vocabs = nf.fit_vocabularies(tuning.text.tolist(), final_only.text.tolist(), block, n_jobs)
        counts = nf.count_matrix(texts, vocabs["union"], block, n_jobs)
        sp.save_npz(root / f"{block}_counts.npz", counts, compressed=False)
        (root / f"{block}_vocab.json").write_text(json.dumps(vocabs))
        meta["blocks"][block] = {"spec": {k: v for k, v in nf.BLOCKS[block].items()}, "nnz": int(counts.nnz),
                                 "terms": {k: len(v) for k, v in vocabs.items()}}
        print(f"[{block}] vocab tuning {len(vocabs['tuning'])} / final {len(vocabs['final'])} / union {len(vocabs['union'])}; "
              f"nnz {counts.nnz:,}; {time.time() - started:.0f}s", flush=True)
    (root / "counts_meta.json").write_text(json.dumps(meta, indent=2, default=list))
    return meta


def load_counts(data, root: Path = NLP_DIR) -> tuple[dict, dict]:
    meta = json.loads((root / "counts_meta.json").read_text())
    if meta["order_sha256"] != order_hash(data) or meta["splits_sha256"] != sa.sha256(sa.SPLITS_PATH):
        raise RuntimeError("cached counts do not match the current rows or split table; rebuild them")
    counts = {b: sp.load_npz(root / f"{b}_counts.npz").tocsr() for b in nf.BLOCKS}
    vocabs = {b: json.loads((root / f"{b}_vocab.json").read_text()) for b in nf.BLOCKS}
    return counts, vocabs


def stage_design(data, splits, counts, vocabs, stage: str, variant: str) -> tuple[sp.csr_matrix, dict]:
    """TF-IDF matrix for every row under a stage; IDF fitted on that stage's fit rows only."""
    fit_flag = "in_fit_tuning" if stage == "tuning" else "in_fit_final"
    fit_idx = np.flatnonzero(data[fit_flag].to_numpy())
    stages, parts = {}, []
    for block in VARIANTS[variant]:
        st = nf.TfidfStage(counts[block], vocabs[block], stage).fit(fit_idx, data.iloc[fit_idx][KEYS], splits, POPULATION)
        stages[block] = st
        parts.append(st.transform())
    return sp.hstack(parts, format="csr"), stages


def fit_lr(x, y, params) -> LogisticRegression:
    return LogisticRegression(C=params["C"], class_weight=params["class_weight"], solver="liblinear",
                              max_iter=1000, random_state=0).fit(x, y)


def tuning_path(out_dir: Path) -> Path:
    return out_dir / f"baseline2_{POPULATION}_tuning.json"


def tune(out_dir: Path = ev.RESULTS, root: Path = NLP_DIR, data=None, splits=None, pins=None, grid=None,
         variants=None, n_boot: int = ev.N_BOOT) -> dict:
    grid = grid or GRID
    variants = variants or list(VARIANTS)
    if data is None:
        data, splits, pins = prepare_text()
    counts, vocabs = load_counts(data, root)
    fit_mask = data.in_fit_tuning.to_numpy()
    val_mask = (data.split == "validation").to_numpy()
    y_fit, y_val = data.label.to_numpy()[fit_mask], data.label.to_numpy()[val_mask]
    print(f"tune: fit {int(fit_mask.sum())} rows / {int(y_fit.sum())} positives, validation {int(val_mask.sum())} / {int(y_val.sum())}", flush=True)
    results, best = [], None
    for variant in variants:
        x, _ = stage_design(data, splits, counts, vocabs, "tuning", variant)
        for values in product(*grid.values()):
            params = dict(zip(grid, values, strict=True))
            started = time.time()
            model = fit_lr(x[fit_mask], y_fit, params)
            score = model.decision_function(x[val_mask])
            row = {"variant": variant, "params": params, "val_pr_auc": ev.pr_auc(y_val, score), "val_roc_auc": ev.roc_auc(y_val, score)}
            results.append(row)
            if best is None or row["val_pr_auc"] > best["row"]["val_pr_auc"]:
                best = {"row": row, "score": score}
            print(f"  {variant:9s} {params} PR-AUC {row['val_pr_auc']:.4f} ({time.time() - started:.0f}s)", flush=True)
    chosen = best["row"]
    result = {
        "stage": "tune", "population": POPULATION, "model_id": MODEL_ID,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"), "contract": pins, "code_sha256": code_hashes(),
        "versions": {"sklearn": sklearn.__version__, "numpy": np.__version__, "pandas": pd.__version__},
        "counts_meta": json.loads((root / "counts_meta.json").read_text()),
        "fit_set": {"stage": "tuning", "rows": int(fit_mask.sum()), "positives": int(y_fit.sum())},
        "validation": {"rows": int(val_mask.sum()), "positives": int(y_val.sum())},
        "grid": {k: v for k, v in grid.items()}, "variants": variants, "grid_results": results,
        "selection": {"rule": "highest validation PR-AUC over variant, C and class weight", "chosen": chosen},
        "validation_metrics": ev.metric_table(y_val, best["score"]),
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    tuning_path(out_dir).write_text(json.dumps(result, indent=2) + "\n")
    print(f"chosen {chosen['variant']} {chosen['params']} (val PR-AUC {chosen['val_pr_auc']:.4f}, prevalence {y_val.mean():.4f})", flush=True)
    return result


def final(out_dir: Path = ev.RESULTS, root: Path = NLP_DIR, data=None, splits=None, pins=None,
          score_splits=("test", "late"), ledger=None) -> dict:
    tuning = json.loads(tuning_path(out_dir).read_text())
    if data is None:
        data, splits, pins = prepare_text()
    if tuning["contract"] != pins:
        raise RuntimeError("the split contract changed since tuning")
    if tuning["code_sha256"] != code_hashes():
        raise RuntimeError("NLP, feature or evaluation code changed since tuning; re-run tune")
    chosen = tuning["selection"]["chosen"]
    counts, vocabs = load_counts(data, root)
    ledger = ledger or ev.default_ledger()
    x, _ = stage_design(data, splits, counts, vocabs, "final", chosen["variant"])
    fit_mask = data.in_fit_final.to_numpy()
    y_fit = data.label.to_numpy()[fit_mask]
    model = fit_lr(x[fit_mask], y_fit, chosen["params"])
    print(f"final: refit {chosen['variant']} on {int(fit_mask.sum())} rows / {int(y_fit.sum())} positives", flush=True)
    results = {"stage": "final", "population": POPULATION, "model_id": MODEL_ID, "chosen": chosen,
               "created_at": datetime.now(UTC).isoformat(timespec="seconds"), "contract": pins,
               "code_sha256": code_hashes(), "tuning_file_sha256": sha256_file(tuning_path(out_dir)),
               "fit_set": {"stage": "final", "rows": int(fit_mask.sum()), "positives": int(y_fit.sum())},
               "scored_splits": list(score_splits), "splits": {}}
    names = np.array([t for b in VARIANTS[chosen["variant"]] for t in vocabs[b]["final"]])
    coef = model.coef_[0]
    results["top_terms_positive"] = [{"term": names[i], "coef": float(coef[i])} for i in np.argsort(-coef)[:20]]
    results["top_terms_negative"] = [{"term": names[i], "coef": float(coef[i])} for i in np.argsort(coef)[:20]]
    out_dir.mkdir(parents=True, exist_ok=True)
    preds = []
    for split in score_splits:
        mask = (data.split == split).to_numpy()
        rows = data[mask]
        score = ev.score_once(ledger, MODEL_ID, split, POPULATION, lambda m=mask: model.decision_function(x[m]))
        preds.append(rows[[*KEYS, "split", "label"]].assign(baseline2_nlp=score))
        pd.concat(preds).to_csv(out_dir / f"baseline2_{POPULATION}_predictions.csv.gz", index=False,
                                compression={"method": "gzip", "mtime": 0})
        results["splits"][split] = ev.metric_table(rows.label.to_numpy(), score)
        (out_dir / f"baseline2_{POPULATION}_results.json").write_text(json.dumps(results, indent=2) + "\n")
        m = results["splits"][split]
        print(f"{split}: PR-AUC {m['pr_auc']:.4f} (prevalence {m['prevalence']:.4f}), ROC-AUC {m['roc_auc']:.3f}", flush=True)
    return results


def analyze(out_dir: Path = ev.RESULTS, n_boot: int = ev.N_BOOT) -> dict:
    """Paired firm-level bootstrap on identical rows: Baseline 2 against Baseline 1 and B0."""
    b2 = pd.read_csv(out_dir / f"baseline2_{POPULATION}_predictions.csv.gz")
    b1 = pd.read_csv(out_dir / f"baseline1_{POPULATION}_predictions.csv.gz")
    merged = b2.merge(b1, on=[*KEYS, "split"], suffixes=("", "_b1"), validate="one_to_one")
    if len(merged) != len(b2) or len(merged) != len(b1[b1.split.isin(b2.split.unique())]) or not (merged.label == merged.label_b1).all():
        raise RuntimeError("Baseline 1 and Baseline 2 predictions are not on identical rows")
    analysis = {"population": POPULATION, "n_boot": n_boot, "identical_rows": True, "baseline": "baseline1",
                "note": "intervals are unadjusted; the Holm family is applied when all comparisons exist", "splits": {}}
    for split, rows in merged.groupby("split", sort=False):
        y, firms = rows.label.to_numpy(), rows.gvkey.to_numpy()
        scores = {"baseline2_nlp": rows.baseline2_nlp.to_numpy(), "baseline1": rows.baseline1.to_numpy(),
                  "b0_altman_z": rows.b0_altman_z.to_numpy()}
        analysis["splits"][split] = {
            metric: ev.cluster_bootstrap(y, scores, firms, baseline="baseline1", metric=metric, n_boot=n_boot)
            for metric in ev.METRICS
        }
        d = analysis["splits"][split]["pr_auc"]
        v = d["versus_baseline"]["baseline2_nlp"]
        print(f"{split}: NLP PR-AUC {d['models']['baseline2_nlp']['estimate']:.4f} {d['models']['baseline2_nlp']['ci95']}; "
              f"Baseline 1 {d['models']['baseline1']['estimate']:.4f}; NLP minus Baseline 1 {v['delta']:+.4f} CI "
              f"[{v['ci95'][0]:+.4f}, {v['ci95'][1]:+.4f}]", flush=True)
    (out_dir / f"baseline2_{POPULATION}_analysis.json").write_text(json.dumps(analysis, indent=2) + "\n")
    return analysis


def ablate(out_dir: Path = ev.RESULTS, root: Path = NLP_DIR, data=None, splits=None, n_boot: int = ev.N_BOOT) -> dict:
    """Scalar text features, validation only. Models are fitted on purged train, scored on validation."""
    tuning = json.loads(tuning_path(out_dir).read_text())
    if data is None:
        data, splits, _ = prepare_text()
    chosen = tuning["selection"]["chosen"]
    counts, vocabs = load_counts(data, root)
    x, _ = stage_design(data, splits, counts, vocabs, "tuning", chosen["variant"])
    fit_mask, val_mask = data.in_fit_tuning.to_numpy(), (data.split == "validation").to_numpy()
    word_stage = nf.TfidfStage(counts["word"], vocabs["word"], "tuning").fit(
        np.flatnonzero(fit_mask), data[fit_mask][KEYS], splits, POPULATION)
    need = np.flatnonzero(fit_mask | val_mask)
    print(f"ablate: scalar features for {len(need)} rows", flush=True)
    parts = Parallel(n_jobs=2)(delayed(nf.scalar_features)(t) for t in data.text.to_numpy()[need])
    scal = pd.DataFrame(np.nan, index=np.arange(len(data)), columns=["log_words", "fog", "negation_ratio", "hedge_ratio"])
    scal.loc[need] = pd.DataFrame(parts)[list(scal.columns)].to_numpy()
    scal["yoy_similarity"] = nf.previous_year_similarity(word_stage.transform(), data.gvkey.to_numpy(), data.fyear.to_numpy())
    y_fit, y_val = data.label.to_numpy()[fit_mask], data.label.to_numpy()[val_mask]
    pre = Preprocessor(scale=True).fit(scal[fit_mask], data[fit_mask][KEYS], splits, "tuning", POPULATION)
    s_fit, s_val = pre.transform(scal[fit_mask]), pre.transform(scal[val_mask])
    scalar_model = LogisticRegression(C=1.0, max_iter=2000, random_state=0).fit(s_fit, y_fit)
    base_model = fit_lr(x[fit_mask], y_fit, chosen["params"])
    combo = fit_lr(sp.hstack([x[fit_mask], sp.csr_matrix(s_fit)], format="csr"), y_fit, chosen["params"])
    scores = {
        "scalars_only": scalar_model.decision_function(s_val),
        "tfidf_only": base_model.decision_function(x[val_mask]),
        "tfidf_plus_scalars": combo.decision_function(sp.hstack([x[val_mask], sp.csr_matrix(s_val)], format="csr")),
    }
    result = {"split_scored": "validation", "test_or_late_read": False, "variant": chosen["variant"], "params": chosen["params"],
              "scalar_features": list(scal.columns), "scalar_missing_share_validation": {c: float(scal[c][val_mask].isna().mean()) for c in scal.columns},
              "metrics": {k: ev.metric_table(y_val, s) for k, s in scores.items()},
              "bootstrap": ev.cluster_bootstrap(y_val, scores, data.gvkey.to_numpy()[val_mask], baseline="tfidf_only", n_boot=n_boot)}
    (out_dir / f"baseline2_{POPULATION}_ablation_validation.json").write_text(json.dumps(result, indent=2) + "\n")
    for k, m in result["metrics"].items():
        print(f"  {k:19s} PR-AUC {m['pr_auc']:.4f} ROC-AUC {m['roc_auc']:.3f} lift@5% {m['lift_at_5pct']:.2f}")
    for k, d in result["bootstrap"]["versus_baseline"].items():
        if k != "baseline":
            print(f"  {k} minus tfidf_only: {d['delta']:+.4f} CI [{d['ci95'][0]:+.4f}, {d['ci95'][1]:+.4f}]")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--stage", choices=["counts", "tune", "final", "analyze", "ablate"], required=True)
    args = parser.parse_args()
    if args.stage == "counts":
        d, s, _ = prepare_text()
        build_counts(d, s)
    else:
        {"tune": tune, "final": final, "analyze": analyze, "ablate": ablate}[args.stage]()
