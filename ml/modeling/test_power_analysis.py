"""Tests for the power simulation. Small simulations only; nothing here scores a model or touches the ledger."""

import json

import numpy as np
import power_analysis as pa
import pytest
from sklearn.metrics import average_precision_score


def test_vectorised_ap_matches_sklearn_and_weights_equal_duplication():
    rng = np.random.default_rng(0)
    y = (rng.random(300) < 0.1).astype(float)
    s = rng.normal(size=300) + y
    assert pa.plain_ap(y, s) == pytest.approx(average_precision_score(y, s))
    w = rng.integers(0, 4, 300).astype(float)
    order = np.argsort(-s, kind="stable")
    got = pa.average_precision(y[order], w[order][None, :])[0]
    idx = np.repeat(np.arange(300), w.astype(int))
    assert got == pytest.approx(average_precision_score(y[idx], s[idx]))


def test_draw_scores_have_requested_within_class_correlation():
    rng = np.random.default_rng(1)
    y = np.zeros(200000)
    a, b = pa.draw_scores(rng, y, 0.0, 0.0, 1.0, 0.6)
    assert np.corrcoef(a, b)[0, 1] == pytest.approx(0.6, abs=0.01)


def test_labels_have_exact_composition():
    y = pa.draw_labels(np.random.default_rng(2), 15901)
    assert y.sum() == pa.N_POS and len(y) == 15901


def test_mean_ap_increases_with_shift_and_solver_hits_target():
    n = 4000
    assert pa.mean_ap(0.5, 1.0, n, 60, 1) < pa.mean_ap(1.0, 1.0, n, 60, 1)
    mu = pa.solve_mu(0.05, 1.0, n, n_sims=60)
    assert pa.mean_ap(mu, 1.0, n, 60, pa.SEED) == pytest.approx(0.05, rel=0.1)


def _cell(rho, mu_b, base_mu=0.0, n_sims=60):
    n, firms = 3000, 1500
    firm_idx = np.arange(n) % firms
    base = {"mu": base_mu, "s": 1.0}
    return pa.power_cell(0.0, rho, base, mu_b, firm_idx, firms, n_sims, 60, seed=5)


def test_null_rarely_detected_and_strong_effect_usually_detected():
    null = _cell(0.5, 1.0, base_mu=1.0)
    strong = _cell(0.5, 3.0, base_mu=1.0)
    assert null["power"] <= 0.15
    assert strong["power"] >= 0.8


def test_correlated_scorers_give_a_tighter_difference_than_independent_ones():
    low, high = _cell(0.1, 1.5, 1.0), _cell(0.9, 1.5, 1.0)
    assert high["sd_delta"] < low["sd_delta"]


def test_mde_interpolates_between_grid_points():
    cells = [{"rho": 0.5, "target_pr_auc": 0.02, "power": 0.4}, {"rho": 0.5, "target_pr_auc": 0.03, "power": 0.9}]
    assert pa.mde(cells, 0.5)["pr_auc"] == pytest.approx(0.028)
    assert pa.mde(cells[:1], 0.5) is None


def test_saved_result_never_claims_to_have_scored(tmp_path):
    path = pa.RESULTS / "power_analysis.json"
    if path.exists():
        assert json.loads(path.read_text())["scored_anything"] is False
