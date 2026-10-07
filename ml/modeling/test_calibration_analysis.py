"""Tests for the calibration / error analysis. Synthetic data for the maths; one run on the saved
predictions to prove it reads results only and never touches the evaluation ledger."""

import inspect
import json

import calibration_analysis as ca
import evaluation as ev
import numpy as np
import pandas as pd
import pytest


def test_sigmoid_and_brier_basics():
    assert ca.sigmoid(np.array([0.0]))[0] == pytest.approx(0.5)
    assert ca.sigmoid(np.array([1000.0, -1000.0])).tolist() == [1.0, pytest.approx(0.0, abs=1e-12)]
    assert ca.brier(np.array([1, 0]), np.array([1.0, 0.0])) == 0.0
    assert ca.brier(np.array([1, 0]), np.array([0.5, 0.5])) == pytest.approx(0.25)


def test_wilson_interval_contains_the_estimate_and_stays_in_range():
    lo, hi = ca.wilson(3, 100)
    assert 0 <= lo < 0.03 < hi <= 1
    assert ca.wilson(0, 0) == (0.0, 0.0)


def test_reliability_bins_are_equal_count_ordered_and_account_for_every_row():
    rng = np.random.default_rng(0)
    p = rng.random(800) * 0.1
    y = (rng.random(800) < p).astype(int)
    bins = ca.reliability(y, p, n_bins=8)
    assert sum(b["n"] for b in bins) == 800 and sum(b["positives"] for b in bins) == int(y.sum())
    means = [b["mean_predicted"] for b in bins]
    assert means == sorted(means)
    assert all(b["ci95"][0] <= b["observed_rate"] <= b["ci95"][1] for b in bins)


def test_a_calibrated_forecast_has_observed_rates_near_predictions():
    rng = np.random.default_rng(1)
    p = rng.random(200000) * 0.05
    y = (rng.random(200000) < p).astype(int)
    for b in ca.reliability(y, p, n_bins=5):
        assert b["observed_rate"] == pytest.approx(b["mean_predicted"], abs=0.004)


def test_gain_curve_reaches_everything_for_a_perfect_ranker_and_is_monotone():
    y = np.zeros(1000)
    y[:20] = 1
    perfect = ca.gain_curve(y, y + np.linspace(0, 0.1, 1000)[::-1] * 0)  # ties broken by row order: positives first
    assert perfect[-1] == 1.0 and perfect == sorted(perfect)
    assert ca.gain_curve(y, y)[ca.GAIN_POINTS.index(0.03)] == 1.0  # top 3% (30 rows) holds all 20 positives


def test_capture_overlap_partitions_the_positives():
    rng = np.random.default_rng(2)
    y = (rng.random(2000) < 0.03).astype(int)
    s = {k: rng.normal(size=2000) + 0.8 * y for k in ("financial", "nlp", "fusion")}
    c = ca.capture_overlap(y, s)
    assert c["both_financial_and_text"] + c["financial_only"] + c["text_only"] + c["neither"] == int(y.sum()) == c["positives"]
    assert c["fusion"]["tp"] + c["fusion"]["fn"] == int(y.sum()) and c["fusion"]["flagged"] == c["fusion"]["tp"] + c["fusion"]["fp"]


def test_bands_use_cut_points_that_were_fitted_on_other_rows():
    train = pd.Series(np.arange(100, dtype=float))
    cuts = ca.cut_points(train)
    later = pd.Series([-5.0, 30.0, 60.0, 99.0, 1e9, np.nan])
    assert ca.assign_band(later, cuts).tolist() == [0, 1, 2, 3, 3, -1]
    changed = ca.cut_points(pd.concat([train, pd.Series([1e6] * 200)]))
    assert changed != cuts  # the cut points depend only on the rows they were fitted on


def test_band_table_counts_add_up_and_small_bands_get_no_auc():
    rng = np.random.default_rng(3)
    n = 4000
    df = pd.DataFrame({"band": rng.integers(0, 4, n), "label": (rng.random(n) < 0.02).astype(int)})
    for m in ("financial", "nlp", "fusion"):
        df[m] = rng.normal(size=n) + df.label
    rows = ca.band_table(df, "band", list("abcd"), {m: m for m in ("financial", "nlp", "fusion")}, min_positives=1000)
    assert sum(r["rows"] for r in rows) == n and sum(r["positives"] for r in rows) == int(df.label.sum())
    assert all(r["roc_auc_fusion"] is None for r in rows)  # too few positives: no unstable AUC


def test_disagreement_splits_rows_and_reports_base_rates():
    rng = np.random.default_rng(4)
    df = pd.DataFrame({"financial": rng.normal(size=1000), "nlp": rng.normal(size=1000), "label": (rng.random(1000) < 0.05).astype(int)})
    d = ca.disagreement(df)
    assert 0 < d["share_of_rows"] < 1 and d["prevalence_when_agree"] is not None


def test_analysis_never_scores_a_model_or_opens_the_ledger():
    src = inspect.getsource(ca)
    for forbidden in ("score_once", "EvaluationLedger", "LEDGER_PATH", "default_ledger", "predict(", "decision_function", ".fit("):
        assert forbidden not in src
    assert "test_ledger" not in src


def test_run_on_the_saved_predictions_writes_a_result_and_leaves_the_ledger_untouched(tmp_path):
    ledger = ev.LEDGER_PATH.read_bytes()
    out = tmp_path / "analysis.json"
    result = ca.run(out=out, n_boot=20)
    assert ev.LEDGER_PATH.read_bytes() == ledger
    saved = json.loads(out.read_text())
    assert saved["scored_anything"] is False and saved["ledger_read"] is False
    t = saved["periods"]["test"]
    assert t["positives"] == 145 and t["rows"] == 15901 and set(t["models"]) == {"financial", "nlp", "fusion"}
    assert sum(b["rows"] for b in t["by_size"]) == t["rows"] and sum(b["positives"] for b in t["by_year"]) == 145
    assert result["cut_points"]["from"] == "training rows only"
