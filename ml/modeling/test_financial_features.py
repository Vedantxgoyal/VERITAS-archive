"""Tests for the point-in-time feature builder and the fit-set-only preprocessor."""

import financial_features as ff
import numpy as np
import pandas as pd
import pytest
import split_assignment as sa


def _panel(years=(2000, 2001, 2002, 2003), gvkeys=(1, 2), seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for g in gvkeys:
        for y in years:
            row = {"gvkey": g, "fyear": y}
            for c in ff.RATIOS:
                row[c] = rng.normal()
            for c in ff.RAW_ITEMS:
                row[c] = float(rng.uniform(50, 500))
            rows.append(row)
    return pd.DataFrame(rows)


def _features_of(panel, gvkey, fyear):
    f = ff.build_features(panel)
    return f[(f.gvkey == gvkey) & (f.fyear == fyear)][ff.FEATURES].iloc[0]


def test_features_do_not_depend_on_any_later_row():
    panel = _panel()
    base = _features_of(panel, 1, 2001)
    future = panel.copy()
    mask = (future.gvkey == 1) & (future.fyear > 2001)
    future.loc[mask, ff.RAW_ITEMS + ff.RATIOS] = future.loc[mask, ff.RAW_ITEMS + ff.RATIOS] * 7 + 1000
    pd.testing.assert_series_equal(base, _features_of(future, 1, 2001))


def test_features_depend_on_the_prior_year_and_on_nothing_older():
    panel = _panel()
    base = _features_of(panel, 1, 2002)
    older = panel.copy()
    m = (older.gvkey == 1) & (older.fyear == 2000)
    older.loc[m, ff.RAW_ITEMS] = older.loc[m, ff.RAW_ITEMS] * 5
    pd.testing.assert_series_equal(base, _features_of(older, 1, 2002))
    prior = panel.copy()
    m = (prior.gvkey == 1) & (prior.fyear == 2001)
    prior.loc[m, ff.RAW_ITEMS] = prior.loc[m, ff.RAW_ITEMS] * 5
    changed = _features_of(prior, 1, 2002)
    assert not np.allclose(base[ff.BENEISH], changed[ff.BENEISH])
    # features of the current-year-only block are untouched
    pd.testing.assert_series_equal(base[ff.OVER_ASSETS], changed[ff.OVER_ASSETS])


def test_other_firms_never_leak_into_a_firms_features():
    panel = _panel()
    base = _features_of(panel, 1, 2001)
    other = panel.copy()
    other.loc[other.gvkey == 2, ff.RAW_ITEMS] *= 100
    pd.testing.assert_series_equal(base, _features_of(other, 1, 2001))


def test_gap_year_gives_missing_prior_year_features_not_a_skip_back():
    panel = _panel(years=(2000, 2001, 2003), gvkeys=(1,))
    f = _features_of(panel, 1, 2003)
    assert f[ff.BENEISH].isna().all()
    assert f[ff.OVER_ASSETS].notna().all()
    first = _features_of(panel, 1, 2000)
    assert first[ff.BENEISH].isna().all()


def test_hand_computed_values():
    row = dict.fromkeys(ff.RAW_ITEMS, 0.0) | dict.fromkeys(ff.RATIOS, 0.0)
    prev = dict(row)
    row.update(gvkey=1, fyear=2001, at=1000.0, act=400.0, lct=200.0, re=300.0, EBIT=0.1, prcc_f=10.0,
               csho=50.0, lt=500.0, sale=2000.0, cogs=1200.0, rect=300.0, dlc=100.0, dltt=200.0)
    prev.update(gvkey=1, fyear=2000, at=800.0, sale=1000.0, cogs=700.0, rect=100.0, dlc=40.0, dltt=120.0)
    f = _features_of(pd.DataFrame([prev, row]), 1, 2001)
    assert f["z_x1"] == pytest.approx(0.2)
    assert f["z_x4"] == pytest.approx(10 * 50 / 500)
    assert f["z_score"] == pytest.approx(1.2 * 0.2 + 1.4 * 0.3 + 3.3 * 0.1 + 0.6 * 1.0 + 1.0 * 2.0)
    assert f["log_at"] == pytest.approx(np.log(1000))
    assert f["sale_at"] == pytest.approx(2.0)
    assert f["dsri"] == pytest.approx((300 / 2000) / (100 / 1000))
    assert f["gmi"] == pytest.approx(((1000 - 700) / 1000) / ((2000 - 1200) / 2000))
    assert f["sgi"] == pytest.approx(2.0)
    assert f["lvgi"] == pytest.approx((300 / 1000) / (160 / 800))


def test_zero_and_negative_denominators_give_missing_not_infinite():
    panel = _panel(gvkeys=(1,))
    panel.loc[panel.fyear == 2001, "at"] = 0.0
    panel.loc[panel.fyear == 2002, "sale"] = 0.0
    f = ff.build_features(panel)
    assert not np.isinf(f[ff.FEATURES].to_numpy(dtype=float)).any()
    assert f.loc[f.fyear == 2001, ff.OVER_ASSETS + ["log_at"]].isna().all().all()


def test_feature_list_is_clean():
    assert len(ff.FEATURES) == len(set(ff.FEATURES)) == 14 + 27 + 1 + 3 + 4
    sa.check_features(ff.FEATURES)  # no label, event, key or date columns
    assert not {"misstate", "p_aaer", "gvkey", "fyear"} & set(ff.FEATURES)


def test_preprocessor_winsorises_imputes_flags_and_scales_with_fit_set_statistics():
    rng = np.random.default_rng(0)
    x = pd.DataFrame({"a": rng.normal(size=1000), "b": rng.normal(size=1000), "c": rng.normal(size=1000)})
    x.loc[:50, "b"] = np.nan  # 5.1% missing
    x.loc[:2, "c"] = np.nan  # 0.3% missing
    x.loc[0, "a"] = 1e6
    p = ff.Preprocessor(scale=True).fit(x, unchecked=True)
    assert p.indicator_columns == ["b"]
    assert p.hi["a"] < 10 and p.lo["a"] > -10
    new = pd.DataFrame({"a": [1e9, -1e9], "b": [np.nan, 0.0], "c": [np.nan, 0.0]})
    out = p.transform(new)
    assert out.shape == (2, 4)
    assert out[0, 3] == 1.0 and out[1, 3] == 0.0  # missing indicator for b only
    assert abs(out[0, 0]) < 20  # clipped to the fit bound, then scaled
    filled_b = (p.median["b"] - p.mean["b"]) / p.std["b"]
    assert out[0, 1] == pytest.approx(filled_b)
    unscaled = ff.Preprocessor(scale=False).fit(x, unchecked=True).transform(new)
    assert unscaled[0, 1] == pytest.approx(p.median["b"])


def test_preprocessor_statistics_ignore_rows_it_was_not_fitted_on():
    rng = np.random.default_rng(1)
    fit = pd.DataFrame({"a": rng.normal(size=500)})
    a = ff.Preprocessor(scale=True).fit(fit, unchecked=True)
    outside = pd.DataFrame({"a": rng.normal(loc=50, size=500)})
    b = ff.Preprocessor(scale=True).fit(fit, unchecked=True)
    a.transform(outside)  # transforming other rows must not move the statistics
    assert a.mean["a"] == b.mean["a"] and a.std["a"] == b.std["a"] and a.lo["a"] == b.lo["a"]


def test_preprocessor_refuses_to_fit_without_the_guard_or_on_rows_outside_the_fit_set():
    splits = pd.read_csv(sa.SPLITS_PATH, keep_default_na=False)
    for col in ("eligible_text", "purge", "in_fit_tuning", "in_fit_final"):
        splits[col] = splits[col].astype(bool)
    panel = ff.load_panel()
    feats = ff.build_features(panel)
    merged = feats.merge(splits[["gvkey", "fyear", "split"]], on=["gvkey", "fyear"])
    x = merged[ff.FEATURES]
    with pytest.raises(ValueError):
        ff.Preprocessor(scale=True).fit(x.head(100))
    val = merged[merged.split == "validation"].head(200)
    with pytest.raises(sa.LeakageError):
        ff.Preprocessor(scale=True).fit(val[ff.FEATURES], val[["gvkey", "fyear"]], splits, "tuning", "text")
    test = merged[merged.split == "test"].head(200)
    with pytest.raises(sa.LeakageError):
        ff.Preprocessor(scale=True).fit(test[ff.FEATURES], test[["gvkey", "fyear"]], splits, "final", "financial")
    fit = sa.fit_rows(splits, "tuning", "text")[["gvkey", "fyear"]].head(500).merge(merged, on=["gvkey", "fyear"])
    ff.Preprocessor(scale=True).fit(fit[ff.FEATURES], fit[["gvkey", "fyear"]], splits, "tuning", "text")


def test_real_panel_features_have_no_infinities_and_cover_every_row():
    panel = ff.load_panel()
    f = ff.build_features(panel)
    assert len(f) == len(panel) == 146045
    assert not np.isinf(f[ff.FEATURES].to_numpy(dtype=float)).any()
    assert not f.duplicated(["gvkey", "fyear"]).any()
