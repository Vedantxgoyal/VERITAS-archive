"""Label, event, exclusion and split rules of the v2 count, on made-up filings."""

import pandas as pd
from count_cases import apply_exclusions, build_events, count_sets, gate, label, total_assets


def notices(*rows):
    return pd.DataFrame([(c, a, pd.Timestamp(t)) for c, a, t in rows], columns=["cik", "accession", "accepted"])


def filings(*rows):
    return pd.DataFrame(
        [{"adsh": f"f{i}", "cik": c, "accepted": pd.Timestamp(t), "period": pd.Timestamp(t) - pd.Timedelta(days=60),
          "sic": 3570.0, "assets": 5e7} for i, (c, t) in enumerate(rows)])


def labelled(f, n):
    return label(f, build_events(n), n)


def test_notices_chain_into_one_event():
    events = build_events(notices((1, "a", "2012-01-01"), (1, "b", "2012-05-01"), (1, "c", "2012-10-01"),
                                  (1, "d", "2013-09-01"), (2, "e", "2012-01-02")))
    assert events.event_id.tolist() == ["a", "d", "e"]
    assert events.notices.tolist() == [3, 1, 1]


def test_positive_only_after_the_filing_and_within_a_year():
    n = notices((1, "a", "2013-03-01 17:00:00"))
    f = filings((1, "2013-03-01 16:00:00"), (1, "2012-03-01 17:00:00"), (1, "2012-02-28 09:00:00"),
                (1, "2013-03-01 17:00:00"), (2, "2012-06-01"))
    out = labelled(f, n)
    assert out.event_id.tolist() == ["a", "a", "", "", ""]
    assert out.prior_notice.tolist() == [False, False, False, True, False]


def test_a_later_notice_of_an_old_event_is_not_a_new_positive():
    n = notices((1, "a", "2012-01-01"), (1, "b", "2012-06-01"))
    out = labelled(filings((1, "2012-03-01")), n)
    assert out.event_id.tolist() == [""]
    assert out.prior_notice.tolist() == [True]


def test_exclusions_are_counted_in_order():
    f = filings(*[(i, "2012-03-01") for i in range(1, 7)], (7, "2010-12-30"))
    f.loc[0, "sic"] = 6770
    f.loc[1, "assets"] = None
    f.loc[2, "assets"] = 999_999
    f.loc[4, "cik"] = 4  # two original 10-K for one company and period year
    kept, log = apply_exclusions(f.assign(event_id="", prior_notice=False))
    removed = {row["rule"]: row["removed"] for row in log}
    assert removed["accepted outside 2011-2020"] == 1
    assert removed["SIC 6770 blank check"] == removed["total assets not reported"] == 1
    assert removed["total assets under US$1 million"] == 1
    assert removed["several 10-K for one CIK and period year"] == 2
    assert kept.cik.tolist() == [6]


def test_total_assets_uses_the_consolidated_value_at_the_period_end():
    sub = pd.DataFrame({"adsh": ["x"], "period": ["20121231"]})
    base = {"adsh": "x", "tag": "Assets", "version": "us-gaap/2012", "ddate": "20121231", "qtrs": "0",
            "uom": "USD", "coreg": None, "segments": None, "value": "100"}
    rows = [base, {**base, "ddate": "20111231", "value": "900"}, {**base, "coreg": "Sub", "value": "800"},
            {**base, "segments": "Region=US;", "value": "700"}, {**base, "uom": "EUR", "value": "600"}]
    assert total_assets(pd.DataFrame(rows), sub).to_dict() == {"x": 100}


def test_sets_follow_acceptance_year_and_gate_counts_events():
    f = filings((1, "2012-03-01"), (2, "2016-03-01"), (3, "2018-03-01"), (3, "2019-03-01"), (4, "2017-03-01"))
    f["event_id"] = ["a", "b", "c", "c", "d"]
    sets = count_sets(f)
    assert sets["tuning_fit"]["events"] == sets["validation"]["events"] == 1
    assert sets["final_fit"]["events"] == 2
    assert sets["test"] == {"filings": 2, "companies": 1, "positive_filings": 2, "events": 1,
                            "purged_positive_filings": 0, "events_unseen_companies": 1}
    assert not gate(sets)["test"]["met"]


def test_an_event_shared_with_the_test_set_is_purged_from_fitting():
    f = filings((1, "2012-03-01"), (1, "2018-03-01"))
    f["event_id"] = ["a", "a"]
    sets = count_sets(f)
    assert sets["tuning_fit"]["events"] == 0 and sets["tuning_fit"]["purged_positive_filings"] == 1
    assert sets["test"]["events"] == 1
