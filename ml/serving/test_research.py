"""Tests for the saved-results, dataset and status endpoints."""

import json

import api
import monitor
import pytest
import research
from test_api import LEDGER, client  # noqa: F401  (client is a fixture)
from test_workspace import save, store  # noqa: F401  (store is a fixture)

saved = lambda name: json.loads((api.RESULTS_DIR / f"{name}.json").read_text(encoding="utf-8"))  # noqa: E731


def split_of(d: dict, population: str, split: str) -> dict:
    p = next(p for p in d["populations"] if p["id"] == population)
    return next(s for s in p["splits"] if s["split"] == split)


def model_of(block: dict, model: str) -> dict:
    return next(m for m in block["models"] if m["id"] == model)


def test_every_figure_comes_from_its_own_split_and_population(client):  # noqa: F811
    d = client.get("/models").json()
    assert d["unavailable"] == []
    for split in ("test", "late"):
        text = split_of(d, "text", split)
        for model, source in (("fusion", saved("fusion_text_results")["splits"][split]),
                              ("baseline1", saved("baseline1_text_results")["splits"][split]["baseline1"]),
                              ("baseline2_nlp", saved("baseline2_text_results")["splits"][split])):
            shown = model_of(text, model)
            assert all(shown["metrics"][k] == source[k] for k in shown["metrics"]), (split, model)
            assert (text["rows"], text["positives"]) == (source["rows"], source["positives"])
            low, high = shown["intervals"]["pr_auc"]
            assert low <= shown["metrics"]["pr_auc"] <= high
        everything = split_of(d, "financial", split)
        source = saved("baseline1_financial_results")["splits"][split]["baseline1"]
        assert model_of(everything, "baseline1")["metrics"]["pr_auc"] == source["pr_auc"] and everything["rows"] > text["rows"]
    validation = split_of(d, "text", "validation")
    assert model_of(validation, "fusion")["metrics"]["pr_auc"] == saved("fusion_text_tuning")["validation_metrics"]["fusion"]["pr_auc"]
    assert "optimistic" in validation["role"]
    saved_boot = saved("fusion_text_tuning")["validation_bootstrap"]
    for model in ("fusion", "financial", "nlp"):
        assert model_of(validation, model)["intervals"] == {"pr_auc": saved_boot["models"][model]["ci95"]}
    assert {c["model"] for c in validation["comparisons"]} == {"Financial + text", "MD&A text"}
    assert len({(s["rows"], s["positives"]) for p in d["populations"] for s in p["splits"]}) == 6


def test_each_model_is_labelled_with_the_learner_the_saved_results_record(client):  # noqa: F811
    d = client.get("/models").json()
    names = {m["id"]: m["name"] for p in d["populations"] for s in p["splits"] for m in s["models"]}
    assert saved("baseline1_text_results")["chosen"]["family"] == saved("baseline1_financial_results")["chosen"]["family"] == "lr"
    assert names["baseline1"] == "Financial (logistic regression)" and names["fusion"] == "Financial + text (stacked logistic regression)"
    assert names["baseline2_nlp"] == "MD&A text (TF-IDF + logistic regression)" and names["b0_altman_z"] == "Altman Z (fixed formula, benchmark)"
    assert not any("XGBoost" in n or "LightGBM" in n for n in names.values())


def test_compared_options_are_the_saved_validation_results(client):  # noqa: F811
    groups = {g["title"]: g for g in client.get("/models").json()["compared"]}
    assert len(groups) == 4
    for g in groups.values():
        assert sum(o["chosen"] for o in g["options"]) == 1
        assert [o["pr_auc"] for o in g["options"]] == sorted((o["pr_auc"] for o in g["options"]), reverse=True)
    text = groups["Financial model, firm-years with usable text"]
    tuning = saved("baseline1_text_tuning")
    values = {o["name"]: (o["pr_auc"], o["chosen"]) for o in text["options"]}
    # the trees scored higher and were still not chosen, because the interval of the gain reaches below zero
    assert values["LightGBM (boosted trees)"] == (tuning["selection"]["best_gbm"]["val_pr_auc"], False)
    assert values["Logistic regression"] == (tuning["selection"]["best_lr"]["val_pr_auc"], True)
    assert values["LightGBM (boosted trees)"][0] > values["Logistic regression"][0] and text["difference"]["ci95"][0] < 0
    assert (text["rows"], text["positives"]) == (6278, 119)
    for title in ("Text features", "Way of combining numbers and text"):
        assert groups[title]["options"][0]["chosen"] and groups[title]["difference"] is None


def test_intervals_belong_to_the_model_they_are_shown_with(client):  # noqa: F811
    d = client.get("/models").json()
    for p in d["populations"]:
        for s in p["splits"]:
            for m in s["models"]:
                for metric, (low, high) in m["intervals"].items():
                    assert low - 1e-9 <= m["metrics"][metric] <= high + 1e-9, (p["id"], s["split"], m["id"], metric)


def test_training_performance_is_reported_as_not_saved(client):  # noqa: F811
    for p in client.get("/models").json()["populations"]:
        assert p["training"]["metrics"] is None and "not saved" in p["training"]["note"]
        assert p["training"]["fit_sets"]["final"]["positives"] > 0
        assert [s["split"] for s in p["splits"]] == ["validation", "test", "late"]


def test_missing_result_files_are_named_and_leave_gaps(tmp_path):
    d = research.models(tmp_path, tmp_path)
    assert "fusion_text_results.json" in d["unavailable"] and d["size_control"] is None and d["power"] is None and d["compared"] == []
    assert all(p["splits"] == [] and p["training"]["fit_sets"] is None for p in d["populations"])
    data = research.dataset(tmp_path, tmp_path / "none.json")
    assert data["version"] is None and data["splits"] is None and data["v2"] is None and "dataset_v1.json" in data["unavailable"]


def test_dataset_facts_match_the_manifests_and_show_the_stopped_v2(client):  # noqa: F811
    d = client.get("/dataset").json()
    rows = [s["rows"] for s in d["version"]["attrition"]]
    assert rows == sorted(rows, reverse=True) and d["version"]["attrition"][-1] == {"step": "Usable MD&A text", "rows": 64749, "positives": 599}
    assert d["splits"]["periods"]["test"] == [2004, 2008] and d["splits"]["counts"]["text"]["test"]["positives"] == 145
    summary = d["leakage_tests"]["summary"]
    assert summary["failed"] == 0 and summary["skipped"] == sum(t["outcome"] == "skipped" for t in d["leakage_tests"]["tests"])
    assert d["v2"]["status"] == "stopped" and any(not g["met"] for g in d["v2"]["gate"])
    assert "raw_files" not in json.dumps(d)


def test_status_lists_each_part_in_its_actual_state(client, store, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setenv("VERITAS_PEERS", str(tmp_path / "none.csv.gz"))
    parts = lambda: {c["name"]: c for c in client.get("/system").json()["components"]}  # noqa: E731
    seen = parts()
    assert seen["Case storage (SQLite)"]["status"] == "ok" and "No case saved yet" in seen["Case storage (SQLite)"]["detail"]
    assert not store.exists()  # checking must not create the file
    assert seen["Peer table"]["status"] == "unavailable" and seen["Scoring models"]["status"] == "ok"
    assert seen["Login and PostgreSQL service"]["status"] == "not_connected"
    assert seen["Language model and semantic search"]["status"] == "not_implemented"
    save(client)
    assert "layout version 1" in parts()["Case storage (SQLite)"]["detail"]
    store.write_bytes(b"not a database" * 100)
    assert parts()["Case storage (SQLite)"]["status"] == "unavailable"


def test_request_timings_use_route_templates_and_skip_polling(client, store):  # noqa: F811
    client.app.state.timings = monitor.Requests()
    client.get("/cases/12345"), client.get("/system"), client.get("/health"), client.get("/nothing-here")
    seen = client.get("/system").json()["requests"]
    routes = {r["route"] for r in seen["routes"]}
    assert routes == {"/cases/{case_id}", "unknown address"} and "12345" not in json.dumps(seen)
    assert seen["overall"]["count"] == 2 and seen["refused"] == 2 and seen["server_errors"] == []


def test_server_errors_are_listed_without_their_content(client, monkeypatch):  # noqa: F811
    client.app.state.timings = monitor.Requests()

    def boom(*a, **k):
        raise RuntimeError("secret path C:/x")

    monkeypatch.setattr(api.research, "dataset", boom)
    with pytest.raises(RuntimeError):
        client.get("/dataset")
    [error] = client.get("/system").json()["requests"]["server_errors"]
    assert error["route"] == "/dataset" and error["status"] == 500 and "secret" not in json.dumps(error)


def test_percentiles_of_timings():
    seen = monitor.Requests()
    for ms in range(1, 101):
        seen.add("/x", "GET", 200, float(ms))
    assert seen.summary()["overall"] == {"count": 100, "median_ms": 50.5, "p95_ms": 95.0, "max_ms": 100.0}


def test_the_new_endpoints_leave_the_research_ledger_alone(client):  # noqa: F811
    before = LEDGER.read_bytes()
    assert all(client.get(u).status_code == 200 for u in ("/models", "/dataset", "/system"))
    assert LEDGER.read_bytes() == before
    assert "test_ledger" not in (api.HERE / "research.py").read_text(encoding="utf-8").replace("test ledger", "")
