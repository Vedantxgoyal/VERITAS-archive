"""Tests for the overview, company search and company investigation endpoints, using the synthetic model."""

import api
import evidence as ev
import financial_features as ff
import overview
import pandas as pd
import pytest
from split_assignment import SPLITS_PATH
from test_api import LEDGER, PAYLOAD, client  # noqa: F401  (client is a fixture)
from test_workspace import save, store  # noqa: F401  (store is a fixture)


@pytest.fixture(autouse=True)
def no_local_files(tmp_path, monkeypatch):
    """Only the fictional examples, and no profile file, whatever exists on this computer."""
    monkeypatch.setenv("VERITAS_REAL_DEMOS", str(tmp_path / "none.json"))
    monkeypatch.setenv("VERITAS_PROFILES", str(tmp_path / "none-profiles.json"))


def test_every_financial_feature_has_exactly_one_category():
    members = [name for group in ev.CATEGORIES.values() for name in group]
    assert sorted(members) == sorted(ff.FEATURES)
    assert ev.category_of("dsri__missing") == ev.NOT_SUPPLIED


def test_periods_agree_with_the_frozen_split_file():
    splits = pd.read_csv(SPLITS_PATH, usecols=["fyear", "split"], keep_default_na=False)
    names = {"train": "training", "validation": "validation", "test": "test", "late": "late", "excluded_immature": "after"}
    for split, name in names.items():
        years = splits.fyear[splits.split == split].unique()
        assert len(years) and {overview.period_of(int(y)) for y in years} == {name}, split
    assert overview.period_of(1990) == overview.period_of(2020) == "outside"


def test_the_company_list_matches_predict_and_is_not_counted_as_predictions(client):  # noqa: F811
    served = client.get("/system").json()["api"]["requests_served"]
    rows = client.get("/companies").json()["companies"]
    demos = client.get("/demos").json()["companies"]
    assert [r["id"] for r in rows] == [d["id"] for d in demos] and not any(r["real"] for r in rows)
    assert client.get("/system").json()["api"]["requests_served"] == served
    first = demos[0]
    body = {k: first[k] for k in ("financial_features", "previous_year_features", "mda_text", "supplied_ratios") if k in first}
    result = client.post("/predict", json=body).json()
    assert rows[0]["fusion_percentile"] == result["fusion_percentile"] and rows[0]["risk_level"] == result["risk_level"]
    assert rows[0]["total_assets"] == first["financial_features"]["at"]


def test_the_company_list_follows_a_change_in_the_examples(client, monkeypatch):  # noqa: F811
    thin = {"id": "thin", "name": "Thin", "real": False, "financial_features": {"at": 5.0}, "mda_text": PAYLOAD["mda_text"]}
    monkeypatch.setattr(api, "_demos", lambda: {"companies": [thin]})
    [row] = client.get("/companies").json()["companies"]
    assert row["risk_level"] is None and row["fusion_percentile"] is None and "Too little input" in row["unscored_reason"]


def test_a_company_investigation_is_consistent_and_can_be_saved_under_its_name(client, store):  # noqa: F811
    demo = client.get("/demos").json()["companies"][2]
    d = client.get(f"/companies/{demo['id']}/investigation").json()
    assert d["company"]["name"] == demo["name"] and d["investigation"]["source"]["company"] == demo["name"]
    factors = d["investigation"]["factors"]
    financial = [g for g in d["investigation"]["reasons"]["groups"] if g["group"] != "MD&A text"]
    assert sum(f["contribution"] for f in factors) == pytest.approx(sum(g["contribution"] for g in financial))
    assert {f["category"] for f in factors} <= set(ev.CATEGORY_ORDER)
    sized = next(f for f in factors if f["feature"] == "log_at")
    assert sized["training_low"] <= sized["training_median"] <= sized["training_high"]
    case = client.post("/cases", json={"request": d["request"]}).json()
    assert case["company"] == demo["name"] and case["snapshot"]["matched_example"]
    assert case["snapshot"]["fusion_score"] == d["result"]["fusion_score"]
    assert client.get("/companies/nobody/investigation").status_code == 404


def test_overview_counts_examples_and_saved_cases(client, store):  # noqa: F811
    empty = client.get("/overview").json()
    assert empty["cases"] == {"total": 0, "open": 0, "in_review": 0, "closed": 0, "high_active": 0, "recent": []}
    assert empty["profiles"] == {"available": False} and not store.exists()
    total = empty["companies"]["total"]
    assert total == empty["companies"]["fictional"] == len(client.get("/demos").json()["companies"])
    assert sum(empty["distribution"]["fictional"].values()) == total and sum(empty["distribution"]["real"].values()) == 0
    ids = [save(client, title=f"Case {i}").json()["id"] for i in range(6)]
    client.patch(f"/cases/{ids[0]}", json={"status": "closed"})
    seen = client.get("/overview").json()["cases"]
    assert (seen["total"], seen["open"], seen["closed"], len(seen["recent"])) == (6, 5, 1, 5)
    assert all("fiscal_year" in c for c in seen["recent"])


def test_overview_is_private_like_the_cases(client, store):  # noqa: F811
    assert client.get("/overview", headers={"host": "evil.example"}).status_code == 403


def test_case_counts_ignore_closed_high_ranked_cases():
    rows = [{"status": s, "risk_level": level} for s, level in (("open", "High"), ("in_review", "High"), ("closed", "High"), ("open", "Low"))]
    assert overview.case_counts(rows)["high_active"] == 2


def test_profile_counts_and_periods():
    years = [{"status": "in_sample", "score": {"x": 1}}, {"status": "withheld", "score": None}, {"status": "unused", "score": {"x": 1}}]
    out = overview.profile_counts({"companies": [{"years": years}], "scores_current": True})
    assert (out["firm_years"], out["scored"], out["in_sample"], out["unused"], out["withheld"]) == (3, 2, 1, 1, 1)


def test_new_endpoints_leave_the_research_ledger_alone(client, store):  # noqa: F811
    before = LEDGER.read_bytes()
    first = client.get("/demos").json()["companies"][0]["id"]
    for url in ("/overview", "/companies", f"/companies/{first}/investigation"):
        assert client.get(url).status_code == 200
    assert LEDGER.read_bytes() == before
