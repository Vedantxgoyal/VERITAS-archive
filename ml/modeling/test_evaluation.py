"""Tests for evaluation.py, including L15: the operating point is a rank budget, not a tuned threshold."""

import inspect

import evaluation as ev
import numpy as np
import pytest
from split_assignment import EvaluationLedger, LeakageError


def test_L15_budget_is_fixed_in_advance_and_never_sees_labels():
    assert ev.BUDGET == 0.05
    assert ev.K_FRACTIONS == (0.01, 0.05, 0.10)
    params = inspect.signature(ev.top_fraction_mask).parameters
    assert list(params) == ["score", "fraction"]  # no label argument
    score = np.arange(100, dtype=float)
    mask = ev.top_fraction_mask(score)
    assert mask.sum() == 5 and mask[-5:].all()
    # the flagged set depends on scores only: it is identical whatever the labels are
    rng = np.random.default_rng(0)
    for _ in range(3):
        y = rng.integers(0, 2, 100)
        assert (ev.operating_point(y, score)["tp"] + ev.operating_point(y, score)["fp"]) == 5
    assert np.array_equal(ev.top_fraction_mask(score), ev.top_fraction_mask(score.copy()))


def test_L15_budget_is_a_rank_threshold_so_it_does_not_shift_with_score_scale():
    rng = np.random.default_rng(1)
    s = rng.normal(size=1000)
    assert np.array_equal(ev.top_fraction_mask(s), ev.top_fraction_mask(10 * s + 100))
    assert np.array_equal(ev.top_fraction_mask(s), ev.top_fraction_mask(np.exp(s)))


def test_top_fraction_uses_ceiling_and_breaks_ties_by_row_order():
    assert ev.top_fraction_mask(np.zeros(21), 0.05).sum() == 2  # ceil(1.05)
    mask = ev.top_fraction_mask(np.array([1.0, 1.0, 1.0, 1.0]), 0.5)
    assert mask.tolist() == [True, True, False, False]


def test_metrics_match_hand_computed_values():
    y = np.array([1, 0, 1, 0])
    s = np.array([0.9, 0.8, 0.7, 0.1])
    assert ev.pr_auc(y, s) == pytest.approx((1 / 1 + 2 / 3) / 2)
    assert ev.roc_auc(y, s) == pytest.approx(3 / 4)
    assert ev.precision_at(y, s, 0.5) == pytest.approx(0.5)
    assert ev.recall_at(y, s, 0.5) == pytest.approx(0.5)
    assert ev.lift_at(y, s, 0.5) == pytest.approx(1.0)


def test_operating_point_confusion_matrix_is_consistent():
    y = np.array([1, 1, 0, 0, 0, 0, 0, 0, 0, 0] * 2)
    s = np.array([0.9, 0.1, 0.8, 0.2, 0.3, 0.1, 0.05, 0.02, 0.01, 0.0] * 2)
    op = ev.operating_point(y, s, 0.2)
    assert (op["tp"], op["fp"], op["fn"], op["tn"]) == (2, 2, 2, 14)
    assert op["tp"] + op["fp"] + op["fn"] + op["tn"] == 20
    assert op["precision"] == pytest.approx(0.5) and op["recall"] == pytest.approx(0.5)
    assert op["f1"] == pytest.approx(0.5)


def test_random_scores_have_pr_auc_near_prevalence():
    rng = np.random.default_rng(2)
    y = (rng.random(40000) < 0.01).astype(int)
    assert ev.pr_auc(y, rng.random(40000)) == pytest.approx(y.mean(), abs=0.004)


def _toy(n_firms=400, rows_per_firm=3, seed=3, signal=1.5):
    rng = np.random.default_rng(seed)
    firm = np.repeat(np.arange(n_firms), rows_per_firm)
    fraud_firm = rng.random(n_firms) < 0.08
    y = (fraud_firm[firm] & (rng.random(len(firm)) < 0.8)).astype(int)
    weak = rng.normal(size=len(y)) + 0.3 * y
    strong = rng.normal(size=len(y)) + signal * y
    return y, firm, weak, strong


def test_bootstrap_resamples_whole_firms_and_is_deterministic():
    y, firm, weak, _ = _toy()
    seen_sizes = []

    def spy(yb, sb):
        seen_sizes.append(len(yb))
        return float(np.mean(yb))

    ev.cluster_bootstrap(y, {"m": weak}, firm, metric=spy, n_boot=50, seed=1)
    assert all(size % 3 == 0 for size in seen_sizes)  # every firm contributes all three rows
    a = ev.cluster_bootstrap(y, {"m": weak}, firm, n_boot=100, seed=5)
    b = ev.cluster_bootstrap(y, {"m": weak}, firm, n_boot=100, seed=5)
    assert a == b
    assert a["clusters"] == 400


def test_bootstrap_identical_models_have_zero_difference_and_a_real_gain_is_detected():
    y, firm, weak, strong = _toy()
    same = ev.cluster_bootstrap(y, {"a": weak, "b": weak.copy()}, firm, baseline="a", n_boot=200)
    d = same["versus_baseline"]["b"]
    assert d["delta"] == 0 and d["ci95"] == [0.0, 0.0] and d["share_not_positive"] == 1.0
    gain = ev.cluster_bootstrap(y, {"weak": weak, "strong": strong}, firm, baseline="weak", n_boot=300)
    assert gain["versus_baseline"]["strong"]["ci95"][0] > 0
    swapped = ev.cluster_bootstrap(y, {"weak": weak, "strong": strong}, firm, baseline="strong", n_boot=300)
    assert swapped["versus_baseline"]["weak"]["ci95"][1] < 0
    lo, hi = gain["models"]["strong"]["ci95"]
    assert lo < gain["models"]["strong"]["estimate"] < hi


def test_bootstrap_skips_resamples_without_both_classes():
    y = np.zeros(30, dtype=int)
    y[0] = 1
    firm = np.arange(30)
    out = ev.cluster_bootstrap(y, {"m": np.arange(30.0)}, firm, n_boot=60, seed=0)
    assert out["skipped_resamples"] > 0


def test_L10_score_once_blocks_a_second_test_look_before_predicting(tmp_path):
    ledger = EvaluationLedger(tmp_path / "ledger.jsonl")
    calls = []
    ev.score_once(ledger, "m", "test", "text", lambda: calls.append(1) or np.zeros(3))
    with pytest.raises(LeakageError):
        ev.score_once(ledger, "m", "test", "text", lambda: calls.append(2) or np.zeros(3))
    assert calls == [1]
    ev.score_once(ledger, "m", "validation", "text", lambda: np.zeros(3))
    ev.score_once(ledger, "m", "validation", "text", lambda: np.zeros(3))
    ev.score_once(ledger, "m", "late", "text", lambda: np.zeros(3))
    ev.score_once(ledger, "m", "test", "financial", lambda: np.zeros(3))
