"""Persist the final Financial / NLP / Financial+NLP pipeline for the prediction API.

Refits the frozen "final" stage (purged train + purged validation, the same fit set as the research
test look) from the frozen tuning choices, with the same code, seeds and out-of-fold construction as
`fusion.py`, and saves an inference-only ServingModel. It scores NO test or late rows and never opens the
evaluation ledger: equivalence is checked on fit rows only.

    python build_artifact.py

Output (outside Git, under ml/data/processed/models/): veritas_fusion_v1.joblib + veritas_fusion_v1.json
"""

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
import sklearn
from serving_model import ServingModel

MODELING = Path(__file__).resolve().parents[1] / "modeling"
sys.path.insert(0, str(MODELING))
import evaluation as ev  # noqa: E402
import financial_features as ff  # noqa: E402
import fusion as fu  # noqa: E402
import nlp_baseline as nb  # noqa: E402
import nlp_features as nf  # noqa: E402
from sklearn.feature_extraction.text import CountVectorizer  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402

VERSION = "veritas-fusion-v1"
MODEL_DIR = Path(__file__).resolve().parents[1] / "data" / "processed" / "models"
ARTIFACT = MODEL_DIR / f"{VERSION.replace('-', '_')}.joblib"
SIDECAR = ARTIFACT.with_suffix(".json")
REFERENCE_POINTS = 2001


def quantiles(values: np.ndarray) -> np.ndarray:
    return np.quantile(np.asarray(values, dtype=float), np.linspace(0, 1, REFERENCE_POINTS))


def build(out: Path = ARTIFACT, check_rows: int = 40) -> dict:
    tuning = json.loads(fu.tuning_path(ev.RESULTS).read_text())
    if tuning["code_sha256"] != fu.code_hashes():
        raise RuntimeError("fusion/NLP/feature code changed since tuning; the artifact would not match the research model")
    comp, chosen = tuning["components"], tuning["selection"]["chosen"]
    if comp["nlp"]["variant"] != "word" or chosen["form"] != "features":
        raise NotImplementedError("serving supports the word TF-IDF block and the 'features' fusion form")
    data, splits, pins = fu.prepare()
    if tuning["contract"] != pins:
        raise RuntimeError("the split contract changed since tuning")
    counts, vocabs = fu.load_counts(data, "word")
    stack = fu.Stack(data, splits, counts, vocabs, "final", comp["nlp"]["params"] | {"variant": "word"}, comp["financial"]["params"]).fit()
    fusion = fu.Fusion(stack, chosen["form"], chosen["params"])
    stage = stack.stages[0]
    spec = nf.BLOCKS["word"]
    vectorizer = CountVectorizer(analyzer=spec["analyzer"], ngram_range=spec["ngram_range"], lowercase=True,
                                 token_pattern=spec["token_pattern"], vocabulary=stage.terms, dtype=np.float32)
    fit_scores = fusion.model.decision_function(stack.fit_design("features"))
    model = ServingModel(
        version=VERSION, vectorizer=vectorizer, terms=np.array(stage.terms), tfidf=stage.tfidf, nlp_model=stack.nlp_full,
        fin_pre=stack.fin_pre, fin_model=stack.fin_full, z_nlp=stack.z_nlp, fusion_model=fusion.model, form="features",
        reference={"financial": np.sort(quantiles(stack.fin_oof)), "nlp": np.sort(quantiles(stack.nlp_oof)),
                   "fusion": np.sort(quantiles(fit_scores))})

    # equivalence with the research pipeline on FIT rows only (never test/late)
    rng = np.random.default_rng(0)
    idx = np.sort(rng.choice(stack.fit_idx, check_rows, replace=False))
    assert data.iloc[idx].in_fit_final.all() and not data.iloc[idx].split.isin(["test", "late"]).any()
    research = fusion.predict(idx)
    served = model.score_features(data.iloc[idx][ff.FEATURES], data.iloc[idx].text.tolist())
    diff = max(float(np.abs(research[:, 0] - served["fusion"]).max()), float(np.abs(research[:, 1] - served["financial"]).max()),
               float(np.abs(research[:, 2] - served["nlp"]).max()))
    if diff > 1e-6:
        raise RuntimeError(f"serving pipeline differs from the research pipeline (max abs diff {diff:.3g})")

    out.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, out, compress=3)
    meta = {
        "version": VERSION, "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "fit_set": {"stage": "final", "rows": int(len(stack.fit_idx)), "positives": int(stack.y_fit.sum())},
        "chosen": {"fusion": chosen, "nlp": comp["nlp"], "financial": comp["financial"]},
        "oof": {"folds": fu.N_FOLDS, "fold_seed": fu.FOLD_SEED, "grouping": "gvkey"},
        "contract": pins, "code_sha256": fu.code_hashes(), "tuning_file_sha256": nb.sha256_file(fu.tuning_path(ev.RESULTS)),
        "versions": {"sklearn": sklearn.__version__, "numpy": np.__version__},
        "equivalence_with_research_pipeline": {"rows": int(check_rows), "split": "fit rows only", "max_abs_diff": diff},
        "in_sample_fit_roc_auc_fusion": float(roc_auc_score(stack.y_fit, fit_scores)),
        "artifact_sha256": hashlib.sha256(out.read_bytes()).hexdigest(), "artifact_bytes": out.stat().st_size,
        "ledger_touched": False,
    }
    out.with_suffix(".json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps({k: meta[k] for k in ("version", "fit_set", "equivalence_with_research_pipeline", "artifact_bytes")}, indent=2))
    return meta


if __name__ == "__main__":
    build()
