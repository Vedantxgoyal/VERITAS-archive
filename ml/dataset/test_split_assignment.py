"""Leakage tests for the split assignment and purge (EXPERIMENT_PROTOCOL.md, checklist L1-L16).

Expected counts are typed in from the protocol (sections 3 and 5), not read from the code under
test. Items the repository cannot test yet are skipped with the reason and reported as skipped,
never as passed. Run: pytest ml/dataset/test_split_assignment.py
"""

import json
import re

import pandas as pd
import pytest
import split_assignment as sa
from common import PROCESSED, RAW_AAER

# (rows, positives) from the protocol; excluded = FY2012-2014
EXPECTED = {
    "financial": {"train": (52106, 416), "validation": (12048, 146), "test": (29185, 192),
                  "late": (16160, 78), "excluded_immature": (16904, 34)},
    "text": {"train": (22467, 256), "validation": (6278, 119), "test": (15901, 145),
             "late": (9982, 53), "excluded_immature": (10121, 26)},
}
EXPECTED_PURGED = {"financial": {"train": 145, "validation": 73}, "text": {"train": 103, "validation": 63}}
EXPECTED_FIT = {  # (rows, positives)
    "financial": {"tuning": (51961, 271), "final": (63936, 344)},
    "text": {"tuning": (22364, 153), "final": (28579, 209)},
}
POPULATIONS = ("financial", "text")


@pytest.fixture(scope="module")
def splits() -> pd.DataFrame:
    return sa.build_splits()


@pytest.fixture(scope="module")
def raw() -> pd.DataFrame:
    return pd.read_csv(RAW_AAER / "jarfraud" / "data_FraudDetection_JAR2020.csv")


@pytest.fixture(scope="module")
def analysis() -> dict:
    return json.loads((PROCESSED / "protocol_analysis.json").read_text())


@pytest.fixture(scope="module")
def protocol_text() -> str:
    return sa.PROTOCOL_PATH.read_text(encoding="utf-8")


# ---------------------------------------------------------------- structure and counts


def test_years_disjoint_and_exhaustive():
    ranges = sa.PERIODS
    seen: set[int] = set()
    for first, last in ranges.values():
        years = set(range(first, last + 1))
        assert not years & seen
        seen |= years
    assert max(seen) < sa.LAST_FYEAR + 1
    assert ranges["train"] == (1994, 2001) and ranges["validation"] == (2002, 2003)
    assert ranges["test"] == (2004, 2008) and ranges["late"] == (2009, 2011)
    fy = pd.Series(range(1994, 2015))
    assigned = sa.assign_period(fy)
    assert assigned[fy.between(2012, 2014)].eq(sa.EXCLUDED).all()
    order ={"train": 0, "validation": 1, "test": 2, "late": 3, sa.EXCLUDED: 4}
    assert assigned.map(order).is_monotonic_increasing


def test_out_of_range_years_are_rejected():
    with pytest.raises(sa.LeakageError):
        sa.assign_period(pd.Series([1993, 2000]))
    with pytest.raises(sa.LeakageError):
        sa.assign_period(pd.Series([2000, 2015]))


def test_no_duplicate_firm_years(splits):
    assert not splits.duplicated(["gvkey", "fyear"]).any()
    assert len(splits) == 126403
    bad = splits.copy()
    bad = pd.concat([bad, bad.head(1)])
    with pytest.raises(sa.LeakageError):
        sa.validate(bad)


@pytest.mark.parametrize("population", POPULATIONS)
def test_row_and_positive_counts_match_protocol(splits, population):
    rows = sa.population_rows(splits, population)
    for split, (n, pos) in EXPECTED[population].items():
        s = rows[rows.split == split]
        assert (len(s), int(s.label.sum())) == (n, pos), (population, split)
    assert len(rows) == (126403 if population == "financial" else 64749)
    assert int(rows.label.sum()) == (866 if population == "financial" else 599)


@pytest.mark.parametrize("population", POPULATIONS)
def test_purge_counts_match_protocol(splits, population):
    rows = sa.population_rows(splits, population)
    for split, expected in EXPECTED_PURGED[population].items():
        assert int(rows[rows.split == split].purge.sum()) == expected, (population, split)


@pytest.mark.parametrize("population", POPULATIONS)
def test_fit_set_sizes_match_protocol(splits, population):
    for stage, (n, pos) in EXPECTED_FIT[population].items():
        f = sa.fit_rows(splits, stage, population)
        assert (len(f), int(f.label.sum())) == (n, pos), (population, stage)


def test_purge_counts_match_independent_analysis(splits, analysis):
    """protocol_analysis.py computes the purge by a different code path."""
    for population in POPULATIONS:
        rows = sa.population_rows(splits, population)
        reference = analysis["purge"]["S1"][population]
        for split in ("train", "validation"):
            key = "train" if split == "train" else "val"
            assert int(rows[rows.split == split].purge.sum()) == reference[key]["purged"]
            kept = ((rows.split == split) & (rows.label == 1) & ~rows.purge).sum()
            assert int(kept) == reference[key]["remaining"]


def test_purge_only_where_the_protocol_allows(splits):
    assert not splits[splits.split.isin(["test", "late", sa.EXCLUDED])].purge.any()
    assert not splits[splits.label == 0].purge.any()
    assert not (splits.purge & ~splits.split.isin(["train", "validation"])).any()
    purged = splits[splits.purge]
    assert not purged.in_fit_tuning.any() and not purged.in_fit_final.any()


def test_purge_reasons_well_formed(splits):
    purged = splits[splits.purge]
    assert purged.purge_reason.str.startswith("event_continues_into:").all()
    assert (splits[~splits.purge].purge_reason == "").all()
    for row in purged.itertuples():
        reached = set(row.purge_reason.split(":")[1].split("+"))
        assert reached and reached <= sa.REACHES[row.split]
        assert reached <= set(row.event_periods.split("+"))


def test_test_labels_untouched(splits, raw):
    merged = splits.merge(raw[["gvkey", "fyear", "misstate"]], on=["gvkey", "fyear"], validate="one_to_one")
    assert (merged.label == merged.misstate).all()
    held_out = splits[splits.split.isin(["test", "late"])]
    assert len(held_out) == 29185 + 16160
    assert not held_out.purge.any()
    assert not held_out.in_fit_tuning.any() and not held_out.in_fit_final.any()


def test_artifact_matches_rebuild(splits):
    on_disk = pd.read_csv(sa.SPLITS_PATH, keep_default_na=False)
    for col in ("eligible_text", "purge", "in_fit_tuning", "in_fit_final"):
        on_disk[col] = on_disk[col].astype(bool)
    pd.testing.assert_frame_equal(on_disk[sa.COLUMNS], splits[sa.COLUMNS], check_dtype=False)
    assert list(on_disk.columns) == sa.COLUMNS


def test_no_future_observation_in_fit_sets(splits):
    tuning, final = splits[splits.in_fit_tuning], splits[splits.in_fit_final]
    val = splits[splits.split == "validation"]
    test = splits[splits.split == "test"]
    assert tuning.fyear.max() < val.fyear.min()
    assert final.fyear.max() < test.fyear.min()
    assert final.fyear.max() <= 2003 and tuning.fyear.max() <= 2001


# ---------------------------------------------------------------- checklist L1-L16


def test_L01_label_proxies_are_never_features(raw):
    features = [c for c in raw.columns if c not in {"fyear", "gvkey", "p_aaer", "misstate"}]
    assert len(features) == 42  # 28 raw items + 14 ratios
    sa.check_features(features)
    for denied in ("p_aaer", "misstate", "label", "aaer_public", "event_id", "gvkey", "fyear", "purge"):
        with pytest.raises(sa.LeakageError):
            sa.check_features(["at", denied])
    assert (raw.p_aaer.notna() == (raw.misstate == 1)).all()  # p_aaer is a perfect label leak


def test_L02_change_features_use_prior_year_not_next_year(raw):
    """Partial evidence only (U9): the ratio definitions are not in the repository. Change features
    are mostly missing exactly when the prior year is absent and are indifferent to whether a next
    year exists, which fits prior-year use and rules out next-year use."""
    d = raw.sort_values(["gvkey", "fyear"]).copy()
    d["has_prev"] = d.groupby("gvkey").fyear.diff() == 1
    d["has_next"] = d.groupby("gvkey").fyear.diff(-1) == -1
    for col in ["dch_wc", "ch_rsst", "dch_rec", "dch_inv", "ch_fcf"]:
        by_prev = d.groupby("has_prev")[col].apply(lambda s: s.isna().mean())
        by_next = d.groupby("has_next")[col].apply(lambda s: s.isna().mean())
        assert by_prev[False] > 10 * by_prev[True], col
        assert abs(by_next[False] - by_next[True]) < 0.01, col


def test_L03_financial_vintage_is_documented(protocol_text):
    readme = (RAW_AAER / "jarfraud" / "README.md").read_text(encoding="utf-8")
    assert "downloaded in April 2017" in readme
    assert "U2" in protocol_text and "restated" in protocol_text.lower()


def test_L04_text_belongs_to_its_own_fiscal_year():
    flags = pd.read_csv(PROCESSED / "firm_year_flags.csv.gz")
    text = flags[flags.text_eligible]
    year = text.filename.str.extract(r"_(\d{4})\.")[0].astype(int)
    diff = year - text.fyear
    assert diff.isin([0, 1]).all()  # corpus year = fiscal year, or the next year for Jan-May year-ends
    assert len(text) == 64749


def test_L05_post_event_exposures_are_recorded_and_small(analysis, protocol_text):
    quality = json.loads(sa.DATASET_MANIFEST.read_text())["quality_checks"]
    assert quality["text_eligible_text_mentions_AAER"] == {"positive": 1, "negative": 9}
    multi = analysis["version_exposure"]["text_eligible_rows_with_multiple_filings_for_same_cik_fyear"]
    assert multi == {"positive": 8, "negative": 477}
    assert "8 positives and 477 negatives" in protocol_text
    assert quality["text_eligible_text_mentions_AAER"]["positive"] <= 1


def test_L06_aaer_dates_are_not_in_the_split_table_or_features(splits):
    assert list(splits.columns) == sa.COLUMNS
    assert not any("date" in c.lower() or c.lower().startswith("aaer") for c in splits.columns)
    with pytest.raises(sa.LeakageError):
        sa.check_features(["aaer_date"])
    with pytest.raises(sa.LeakageError):
        sa.check_features(["aaer_anything"])


@pytest.mark.parametrize("population", POPULATIONS)
def test_L07_no_event_is_shared_between_fit_and_evaluation_sets(splits, population):
    rows = sa.population_rows(splits, population)
    positives = rows[rows.label == 1]

    def events(frame):
        return set(frame.event_id)

    tuning = events(sa.fit_rows(splits, "tuning", population).query("label == 1"))
    final = events(sa.fit_rows(splits, "final", population).query("label == 1"))
    assert not tuning & events(positives[positives.split == "validation"])
    assert not tuning & events(positives[positives.split.isin(["test", "late"])])
    assert not final & events(positives[positives.split == "test"])
    assert not final & events(positives[positives.split == "late"])
    # every retained train/validation positive belongs to an event that never reaches test or late
    retained = positives[~positives.purge & positives.split.isin(["train", "validation"])]
    assert len(retained) > 0
    assert not events(retained) & events(positives[positives.split.isin(["test", "late"])])
    # and the purge is not vacuous: some purged events do continue into test or late
    purged = positives[positives.purge]
    assert events(purged) & events(positives[positives.split.isin(["test", "late"])])


def test_L08_L09_L16_preprocessing_can_only_be_fitted_on_the_fit_set(splits):
    keys = ["gvkey", "fyear"]
    for population in POPULATIONS:
        tuning = sa.fit_rows(splits, "tuning", population)[keys]
        sa.assert_fit_only(tuning, splits, "tuning", population)
        sa.assert_fit_only(sa.fit_rows(splits, "final", population)[keys], splits, "final", population)
        for split, stage in (("validation", "tuning"), ("test", "final"), ("late", "final"), ("test", "tuning")):
            evaluation = splits[splits.split == split]
            evaluation = sa.population_rows(evaluation, population)[keys].head(50)
            with pytest.raises(sa.LeakageError):
                sa.assert_fit_only(evaluation, splits, stage, population)
        purged = sa.population_rows(splits[splits.purge], population)[keys].head(20)
        with pytest.raises(sa.LeakageError):
            sa.assert_fit_only(purged, splits, "final", population)
        excluded = sa.population_rows(splits[splits.split == sa.EXCLUDED], population)[keys].head(20)
        with pytest.raises(sa.LeakageError):
            sa.assert_fit_only(excluded, splits, "final", population)
        # one mixed batch (fit rows plus one validation row) is rejected as a whole
        mixed = pd.concat([tuning.head(10), sa.eval_rows(splits, "validation", population)[keys].head(1)])
        with pytest.raises(sa.LeakageError):
            sa.assert_fit_only(mixed, splits, "tuning", population)
    # evaluation fiscal years never overlap a fit set's years
    test_years = set(splits[splits.split.isin(["test", "late", sa.EXCLUDED])].fyear)
    assert not test_years & set(splits[splits.in_fit_final].fyear)


def test_L10_each_model_scores_test_and_late_once(tmp_path):
    ledger = sa.EvaluationLedger(tmp_path / "ledger.jsonl")
    ledger.record("baseline1", "validation", "text")
    ledger.record("baseline1", "validation", "text")  # tuning may look at validation repeatedly
    ledger.record("baseline1", "test", "text")
    ledger.record("baseline1", "late", "text")
    ledger.record("baseline1", "test", "financial")
    ledger.record("fusion", "test", "text")
    with pytest.raises(sa.LeakageError):
        ledger.record("baseline1", "test", "text")
    with pytest.raises(sa.LeakageError):
        ledger.record("baseline1", "late", "text")


def test_L11_out_of_fold_folds_keep_each_firm_in_one_fold(splits):
    fit = sa.fit_rows(splits, "final", "text")
    folds = sa.grouped_folds(fit.gvkey, n_folds=5, seed=7)
    assert (fit.assign(fold=folds).groupby("gvkey").fold.nunique() == 1).all()
    shares = folds.value_counts(normalize=True)
    assert len(shares) == 5 and shares.min() > 0.10 and shares.max() < 0.30
    assert folds.equals(sa.grouped_folds(fit.gvkey, n_folds=5, seed=7))
    assert not folds.equals(sa.grouped_folds(fit.gvkey, n_folds=5, seed=8))


@pytest.mark.skip(reason="not testable yet: no LLM or embedding features exist (U5); control is the model and prompt hash in the run manifest")
def test_L12_llm_and_embedding_features_use_only_the_rows_own_text():
    raise AssertionError


def test_L13_llm_world_knowledge_is_documented_not_controlled(protocol_text):
    assert "U10" in protocol_text and "world knowledge" in protocol_text.lower()


def test_L14_firm_overlap_between_train_and_test_is_reported_as_in_the_protocol(splits, analysis):
    text = splits[splits.eligible_text]
    train_firms = set(text[text.split == "train"].gvkey)
    share = text[text.split == "test"].gvkey.isin(train_firms).mean()
    assert round(float(share), 2) == analysis["spanning"]["S1"]["test"]["share_rows_from_firms_in_train"] == 0.66


@pytest.mark.skip(reason="not testable yet: the evaluation module (rank-budget operating point) is not built")
def test_L15_operating_point_is_a_rank_budget_not_a_tuned_threshold():
    raise AssertionError


def test_L16_no_evaluation_period_rows_are_available_to_fit(splits):
    for population in POPULATIONS:
        for stage in ("tuning", "final"):
            f = sa.fit_rows(splits, stage, population)
            assert not f.split.isin(["test", "late", sa.EXCLUDED]).any()
        assert not sa.fit_rows(splits, "tuning", population).split.eq("validation").any()
    assert re.search(r"per-year statistics|cross-sectional", sa.PROTOCOL_PATH.read_text(encoding="utf-8"), re.I)
