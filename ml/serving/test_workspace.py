"""Tests for company profiles and saved cases, using the synthetic model."""

import copy
import json

import api
import pandas as pd
import profiles
import pytest
from split_assignment import SPLITS_PATH
from test_api import LEDGER, PAYLOAD, client, refused_fields  # noqa: F401  (client is a fixture)


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / "cases" / "cases.db"
    monkeypatch.setenv("VERITAS_CASES", str(path))
    return path


def save(c, **over):
    return c.post("/cases", json={"request": copy.deepcopy(PAYLOAD), **over})


def test_a_case_can_be_saved_closed_and_reopened(client, store):  # noqa: F811
    assert client.get("/cases").json() == {"cases": []} and not store.exists()
    made = save(client, notes="First look.")
    assert made.status_code == 201
    case = made.json()
    assert case["status"] == "open" and case["notes"] == "First look."
    url = f"/cases/{case['id']}"
    closed = client.patch(url, json={"status": "closed", "notes": "Done."}).json()
    assert closed["status"] == "closed" and closed["notes"] == "Done."
    assert client.patch(url, json={"notes": "Sneaky edit"}).status_code == 409
    assert client.get(url).json()["notes"] == "Done."
    reopened = client.patch(url, json={"status": "open"}).json()
    assert reopened["status"] == "open" and reopened["request"] == case["request"] and reopened["snapshot"] == case["snapshot"]
    assert client.patch(url, json={"notes": "Edited again"}).json()["notes"] == "Edited again"
    assert [c["id"] for c in client.get("/cases").json()["cases"]] == [case["id"]]


def test_saved_cases_survive_a_restart(client, store):  # noqa: F811
    case = save(client, title="Keep me").json()
    with type(client)(api.app) as again:
        assert again.get(f"/cases/{case['id']}").json()["title"] == "Keep me"


def test_the_saved_result_is_computed_by_the_server(client, store):  # noqa: F811
    result = client.post("/predict", json=PAYLOAD).json()
    case = save(client).json()
    assert case["snapshot"]["fusion_score"] == result["fusion_score"] and case["risk_level"] == result["risk_level"]
    assert client.post("/predict", json=case["request"]).json()["fusion_score"] == result["fusion_score"]
    assert save(client, snapshot={"risk_level": "Low"}).status_code == 422
    assert save(client, company="Someone").status_code == 422


def test_company_name_comes_only_from_a_server_side_match(client, store):  # noqa: F811
    demo = client.get("/demos").json()["companies"][-1]
    body = {k: demo[k] for k in ("financial_features", "previous_year_features", "mda_text", "supplied_ratios") if k in demo}
    assert client.post("/cases", json={"request": body}).json()["company"] == demo["name"]
    body["mda_text"] += " Edited."
    case = client.post("/cases", json={"request": body, "title": demo["name"]}).json()
    assert case["company"] == "Unnamed company" and case["snapshot"]["matched_example"] is False


def test_refused_input_saves_nothing(client, store):  # noqa: F811
    thin = {"financial_features": {"at": 100.0}, "mda_text": "zzqx blorf wibble " * 40}
    assert refused_fields(client.post("/cases", json={"request": thin})) == {"financial_features", "mda_text"}
    assert client.get("/cases").json() == {"cases": []}


def test_bad_changes_and_unknown_cases_are_rejected(client, store):  # noqa: F811
    assert client.get("/cases/1").status_code == 404
    assert client.patch("/cases/1", json={"status": "open"}).status_code == 404
    case = save(client).json()
    url = f"/cases/{case['id']}"
    for bad in ({"status": "guilty"}, {"title": "  "}, {"notes": "x" * 20_001}, {"request": PAYLOAD}):
        assert client.patch(url, json=bad).status_code == 422
    assert client.delete(url).status_code == 204 and client.delete(url).status_code == 404


def test_cases_answer_only_this_computer_and_only_json_writes(client, store):  # noqa: F811
    save(client)
    assert client.get("/cases", headers={"host": "attacker.example"}).status_code == 403
    assert client.get("/cases", headers={"host": "127.0.0.1:8000"}).status_code == 200
    r = client.post("/cases", content=json.dumps({"request": PAYLOAD}), headers={"content-type": "text/plain"})
    assert r.status_code == 415 and len(client.get("/cases").json()["cases"]) == 1


def test_year_status_never_scores_research_test_years():
    for split in ("test", "late"):
        for fit in (True, False):
            for text in (True, False):
                assert profiles.year_status(split, fit, text) == "withheld"
    assert profiles.year_status("train", True, True) == "in_sample"
    assert profiles.year_status("validation", True, True) == "in_sample"
    assert profiles.year_status("excluded_immature", False, True) == "unused"
    assert profiles.year_status("train", False, True) == "not_scored"
    assert profiles.year_status("train", False, False) == "no_text"


def profile_file(tmp_path, sha):
    score = {"fusion_percentile": 50.0}
    years = [{"fiscal_year": y, "status": s, "score": score, "facts": {}, "filing": None}
             for y, s in ((2001, "in_sample"), (2005, "withheld"), (2013, "unused"))]
    path = tmp_path / "profiles.json"
    path.write_text(json.dumps({"artifact_sha256": sha, "companies": [{"id": "real-x", "name": "X", "years": years}]}), encoding="utf-8")
    return path


def test_profiles_hide_withheld_and_outdated_scores(client, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(api, "_artifact_sha", lambda: "abc")
    monkeypatch.setenv("VERITAS_PROFILES", str(profile_file(tmp_path, "abc")))
    assert client.get("/profiles").json()["companies"][0]["years"] == 3
    d = client.get("/profiles/real-x").json()
    assert [bool(y["score"]) for y in d["years"]] == [True, False, True]
    assert "must not be compared" in d["years"][0]["note"]
    assert client.get("/profiles/nobody").status_code == 404
    monkeypatch.setenv("VERITAS_PROFILES", str(profile_file(tmp_path, "older-model")))
    d = client.get("/profiles/real-x").json()
    assert d["scores_current"] is False and not any(y["score"] for y in d["years"])


def test_profiles_say_when_they_are_not_built(client, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setenv("VERITAS_PROFILES", str(tmp_path / "none.json"))
    r = client.get("/profiles")
    assert r.status_code == 404 and "make_profiles" in r.json()["detail"]


@pytest.mark.skipif(not (api.HERE.parent / "data" / "processed" / "demo" / "profiles.json").exists(), reason="profiles not built")
def test_built_profiles_follow_the_frozen_splits():
    data = json.loads((api.HERE.parent / "data" / "processed" / "demo" / "profiles.json").read_text(encoding="utf-8"))
    real = json.loads((api.HERE.parent / "data" / "processed" / "demo" / "real_companies.json").read_text(encoding="utf-8"))
    gvkeys = {c["id"]: c["filing"]["gvkey"] for c in real["companies"]}
    splits = pd.read_csv(SPLITS_PATH, keep_default_na=False, usecols=["gvkey", "fyear", "split", "in_fit_final"]).set_index(["gvkey", "fyear"])
    for company in data["companies"]:
        for year in company["years"]:
            row = splits.loc[(gvkeys[company["id"]], year["fiscal_year"])]
            if year["score"]:
                assert row["split"] not in ("test", "late")
                assert year["status"] == ("in_sample" if str(row["in_fit_final"]) == "True" else "unused")
            assert not {"label", "misstate", "event_id", "purge"} & set(year)


def test_workspace_never_touches_the_ledger(client, store):  # noqa: F811
    before = LEDGER.read_bytes()
    save(client)
    client.get("/cases")
    assert LEDGER.read_bytes() == before
