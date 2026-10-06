"""Tests for the Financial + NLP fusion. Mini pipeline on a small real slice; test and late are never
scored and the real ledger is never written."""

import shutil

import evaluation as ev
import financial_baseline as fb
import fusion as fu
import nlp_baseline as nb
import numpy as np
import pandas as pd
import pytest
import split_assignment as sa

GRID = {"form": ["features", "scores"], "C": [1], "class_weight": [None]}


@pytest.fixture(scope="module")
def mini(tmp_path_factory):
    data, splits, pins = fu.prepare(limit=40)
    base = tmp_path_factory.mktemp("fusion")
    root, out = base / "nlp", base / "results"
    out.mkdir()
    nb.build_counts(data, splits, root, n_jobs=1)
    for path in (fb.tuning_path("text", ev.RESULTS), nb.tuning_path(ev.RESULTS)):
        shutil.copy(path, out / path.name)
    return data, splits, pins, root, out


def _stack(data, splits, root, stage="tuning"):
    import json

    nlp = json.loads(nb.tuning_path(ev.RESULTS).read_text())["selection"]["chosen"]
    fin = json.loads(fb.tuning_path("text", ev.RESULTS).read_text())["selection"]["chosen"]
    counts, vocabs = fu.load_counts(data, nlp["variant"], root)
    return fu.Stack(data, splits, counts, vocabs, stage, nlp["params"] | {"variant": nlp["variant"]}, fin["params"], n_folds=3)


def test_zscore_uses_fit_statistics_only():
    z = fu.Zscore().fit(np.array([1.0, 2.0, 3.0]))
    assert z.transform(np.array([2.0]))[0] == pytest.approx(0.0)
    assert z.transform(np.array([100.0]))[0] > 50  # never re-centred on the new values


def test_folds_are_firm_disjoint_and_fit_rows_are_guarded(mini):
    data, splits, _, root, _ = mini
    stack = _stack(data, splits, root)
    firms = data.gvkey.iloc[stack.fit_idx].to_numpy()
    for k in range(stack.n_folds):
        assert not set(firms[stack.folds == k]) & set(firms[stack.folds != k])
    assert data.iloc[stack.fit_idx].in_fit_tuning.all()
    assert not data.iloc[stack.fit_idx].split.isin(["validation", "test", "late"]).any()


def test_out_of_fold_score_never_uses_the_rows_own_label(mini):
    data, splits, _, root, _ = mini
    a = _stack(data, splits, root).fit()
    target = int(a.fit_idx[np.flatnonzero(a.y_fit == 1)[0]])
    flipped = data.copy()
    flipped.loc[flipped.index[target], "label"] = 0
    b = _stack(flipped, splits, root).fit()
    pos = int(np.flatnonzero(a.fit_idx == target)[0])
    assert a.nlp_oof[pos] == pytest.approx(b.nlp_oof[pos])
    assert a.fin_oof[pos] == pytest.approx(b.fin_oof[pos])
    held = a.folds != a.folds[pos]  # other folds trained on that row, so they should move
    assert not np.allclose(a.nlp_oof[held], b.nlp_oof[held])


def test_oof_scores_are_complete_and_differ_from_in_sample_scores(mini):
    data, splits, _, root, _ = mini
    stack = _stack(data, splits, root).fit()
    assert not np.isnan(stack.nlp_oof).any() and not np.isnan(stack.fin_oof).any()
    (x,) = stack._nlp_design(stack.fit_idx, [stack.fit_idx])
    in_sample = stack.nlp_full.decision_function(x)
    assert ev.pr_auc(stack.y_fit, in_sample) > ev.pr_auc(stack.y_fit, stack.nlp_oof)  # in-sample is optimistic


def test_tune_ignores_test_and_late_rows(mini):
    data, splits, pins, root, out = mini
    hidden = data.copy()
    held_out = hidden.split.isin(["test", "late"])
    hidden.loc[held_out, "label"] = 1
    hidden.loc[held_out, "text"] = "perturbed held out text " * 300
    a = fu.tune(out, root, data, splits, pins, GRID, n_boot=20, n_folds=3)
    b = fu.tune(out, root, hidden, splits, pins, GRID, n_boot=20, n_folds=3)
    assert a["grid_results"] == b["grid_results"] and a["oof"] == b["oof"]
    assert a["selection"]["chosen"]["form"] in fu.FORMS


def test_final_needs_approval_for_test_and_late_and_leaves_the_real_ledger_alone(mini, tmp_path):
    data, splits, pins, root, out = mini
    fu.tune(out, root, data, splits, pins, GRID, n_boot=20, n_folds=3)
    before = ev.LEDGER_PATH.read_bytes() if ev.LEDGER_PATH.exists() else None
    with pytest.raises(PermissionError):
        fu.final(out, root, data, splits, pins, score_splits=("test",), ledger=sa.EvaluationLedger(tmp_path / "l.jsonl"))
    throwaway = sa.EvaluationLedger(tmp_path / "ledger.jsonl")
    res = fu.final(out, root, data, splits, pins, score_splits=("validation",), ledger=throwaway)
    assert list(res["splits"]) == ["validation"]
    preds = pd.read_csv(out / "fusion_text_predictions.csv.gz")
    assert set(preds.split) == {"validation"} and {"fusion", "fusion_nlp_component", "fusion_financial_component"} <= set(preds)
    assert (ev.LEDGER_PATH.read_bytes() if ev.LEDGER_PATH.exists() else None) == before


def test_final_refuses_when_code_changed_since_tuning(mini, tmp_path):
    import json

    data, splits, pins, root, out = mini
    fu.tune(out, root, data, splits, pins, GRID, n_boot=20, n_folds=3)
    tampered = json.loads(fu.tuning_path(out).read_text())
    tampered["code_sha256"]["fusion.py"] = "0" * 64
    fu.tuning_path(out).write_text(json.dumps(tampered))
    with pytest.raises(RuntimeError, match="code changed"):
        fu.final(out, root, data, splits, pins, score_splits=("validation",), ledger=sa.EvaluationLedger(tmp_path / "l.jsonl"))
