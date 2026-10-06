"""End-to-end test of Baseline 1 on tiny grids. The test and late sets are never scored here: the
final stage is exercised on validation with a throwaway ledger."""

import hashlib
import json

import evaluation as ev
import financial_baseline as fb
import financial_features as ff
import pandas as pd
import pytest
import split_assignment as sa

TINY_LR = {"C": [1], "class_weight": ["balanced"]}
TINY_GBM = {"num_leaves": [7], "learning_rate": [0.1], "n_estimators": [40], "min_child_samples": [50],
            "weighting": ["sqrt"]}
SEEDS = (0, 1)


def _file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


@pytest.fixture(scope="module")
def tuned(tmp_path_factory):
    out = tmp_path_factory.mktemp("results")
    seen = []
    original = sa.eval_rows

    def guarded(frame, split, population):
        seen.append(split)
        if split in ("test", "late"):
            raise AssertionError("the tune stage must not read test or late rows")
        return original(frame, split, population)

    sa.eval_rows = guarded
    try:
        result = fb.tune("text", out_dir=out, lr_grid=TINY_LR, gbm_grid=TINY_GBM, seeds=SEEDS, n_boot=40)
    finally:
        sa.eval_rows = original
    return out, result, seen


def test_tune_reads_validation_only_and_writes_the_frozen_choice(tuned):
    out, result, seen = tuned
    assert set(seen) == {"validation"}
    assert fb.tuning_path("text", out).exists()
    assert result["fit_set"] == {"stage": "tuning", "rows": 22364, "positives": 153}
    assert result["validation"] == {"rows": 6278, "positives": 119}
    assert result["selection"]["chosen"]["family"] in ("lr", "gbm")
    assert result["contract"]["splits_sha256"] == json.loads(sa.MANIFEST_PATH.read_text())["output"]["sha256"]
    assert set(result["validation_metrics"]) == {"chosen_model", "b0_altman_z"}
    assert result["features"] == ff.FEATURES


def test_final_refits_on_the_final_fit_set_and_never_touches_test_or_late(tuned, tmp_path):
    out, _, _ = tuned
    real_ledger_before = _file_hash(ev.LEDGER_PATH)
    ledger = sa.EvaluationLedger(tmp_path / "throwaway_ledger.jsonl")
    result = fb.final("text", out_dir=out, score_splits=("validation",), ledger=ledger, seeds=SEEDS)
    assert result["fit_set"] == {"stage": "final", "rows": 28579, "positives": 209}
    assert list(result["splits"]) == ["validation"]
    preds = pd.read_csv(out / "baseline1_text_predictions.csv.gz")
    assert set(preds.split) == {"validation"} and len(preds) == 6278
    assert int(preds.label.sum()) == 119
    assert _file_hash(ev.LEDGER_PATH) == real_ledger_before  # the real ledger was not written
    assert result["top_features"] and len(result["top_features"]) == 15
    # the saved predictions are enough to analyse without scoring again
    analysis = fb.analyze("text", out_dir=out, n_boot=40)
    comparison = analysis["splits"]["validation"]["pr_auc"]
    assert comparison["clusters"] > 1000 and set(comparison["models"]) == {"baseline1", "b0_altman_z"}
    assert comparison["versus_baseline"]["baseline1"]["delta"] == pytest.approx(
        result["splits"]["validation"]["baseline1"]["pr_auc"] - result["splits"]["validation"]["b0_altman_z"]["pr_auc"])
    assert (out / "baseline1_text_analysis.json").exists()


def test_final_needs_a_frozen_tuning_choice_and_unchanged_code(tuned, tmp_path):
    out, _, _ = tuned
    with pytest.raises(FileNotFoundError):
        fb.final("financial", out_dir=out, score_splits=("validation",),
                 ledger=sa.EvaluationLedger(tmp_path / "l.jsonl"), seeds=SEEDS)
    path = fb.tuning_path("text", out)
    tampered = json.loads(path.read_text())
    tampered["code_sha256"]["financial_features.py"] = "0" * 64
    path.write_text(json.dumps(tampered))
    with pytest.raises(RuntimeError, match="code changed"):
        fb.final("text", out_dir=out, score_splits=("validation",),
                 ledger=sa.EvaluationLedger(tmp_path / "l2.jsonl"), seeds=SEEDS)


def test_the_split_contract_is_verified_before_any_modelling():
    pins = fb.contract()
    assert len(pins["splits_sha256"]) == 64
    assert pins["protocol_sha256"] == sa.sha256(sa.PROTOCOL_PATH)


def test_b0_altman_scores_read_low_z_as_high_risk_and_fill_missing_with_the_fit_median():
    fit = pd.DataFrame({"z_score": [1.0, 2.0, 3.0, 4.0, 5.0]})
    rows = pd.DataFrame({"z_score": [1.0, 5.0, float("nan")]})
    scores = fb.altman_scores(rows, fit)
    assert scores[0] > scores[2] > scores[1]  # low Z riskiest, missing in between
