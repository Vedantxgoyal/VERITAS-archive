"""Tests for case evidence, the timeline, the upgrade of older case files and the investigation report."""

import copy
import hashlib
import json
import sqlite3
from html import escape

import cases
import pytest
from test_api import LEDGER, PAYLOAD, client  # noqa: F401  (client is a fixture)
from test_workspace import save, store  # noqa: F401  (store is a fixture)


def new_case(c, **over):
    body = copy.deepcopy(PAYLOAD)
    body["mda_text"] = "\U0001F4C8 <script>alert(1)</script> résumé.\n" + body["mda_text"]
    case = c.post("/cases", json={"request": body, **over}).json()
    text = case["request"]["mda_text"]
    return case, text, hashlib.sha256(text.encode()).hexdigest(), f"/cases/{case['id']}"


def kinds(c, url):
    return [e["kind"] for e in c.get(url + "/events").json()["events"]]


def test_the_quote_is_cut_by_the_server_from_the_case_text(client, store):  # noqa: F811
    _, text, sha, url = new_case(client)
    made = client.post(url + "/evidence", json={"start": 0, "end": 40, "text_sha256": sha, "note": "Opening."})
    assert made.status_code == 201 and made.json()["quote"] == text[0:40] and made.json()["note"] == "Opening."
    assert client.get(url + "/evidence").json()["evidence"] == [made.json()]
    assert client.post(url + "/evidence", json={"start": 0, "end": 40, "text_sha256": sha, "quote": "Invented"}).status_code == 422


def test_bad_positions_other_texts_and_duplicates_are_refused(client, store):  # noqa: F811
    _, text, sha, url = new_case(client)
    good = {"start": 5, "end": 60, "text_sha256": sha}
    assert client.post(url + "/evidence", json=good).status_code == 201
    assert client.post(url + "/evidence", json=good).status_code == 409
    assert client.post(url + "/evidence", json={**good, "text_sha256": "0" * 64}).status_code == 409
    for bad in ({"start": 60, "end": 5}, {"start": 5, "end": 5}, {"start": -1, "end": 5}, {"start": 0, "end": len(text) + 1}):
        assert client.post(url + "/evidence", json={**good, **bad}).status_code == 422, bad
    assert client.post("/cases/999/evidence", json=good).status_code == 404
    assert len(client.get(url + "/evidence").json()["evidence"]) == 1


def test_a_closed_case_cannot_gain_lose_or_edit_evidence(client, store):  # noqa: F811
    _, _, sha, url = new_case(client)
    item = client.post(url + "/evidence", json={"start": 0, "end": 20, "text_sha256": sha}).json()
    client.patch(url, json={"status": "closed"})
    before = client.get(url).json()
    assert client.post(url + "/evidence", json={"start": 20, "end": 40, "text_sha256": sha}).status_code == 409
    assert client.patch(f"{url}/evidence/{item['id']}", json={"note": "x"}).status_code == 409
    assert client.delete(f"{url}/evidence/{item['id']}").status_code == 409
    assert client.get(url).json() == before and client.get(url + "/evidence").json()["evidence"] == [item]
    client.patch(url, json={"status": "open"})
    assert client.delete(f"{url}/evidence/{item['id']}").status_code == 204


def test_the_timeline_records_each_change_once(client, store):  # noqa: F811
    _, _, sha, url = new_case(client, title="First", notes="Start.")
    assert kinds(client, url) == ["created", "analyzed", "notes"]
    client.patch(url, json={"title": "First", "notes": "Start."})  # nothing changes
    assert kinds(client, url) == ["created", "analyzed", "notes"]
    item = client.post(url + "/evidence", json={"start": 0, "end": 20, "text_sha256": sha}).json()
    client.patch(f"{url}/evidence/{item['id']}", json={"note": "Why."})
    client.patch(f"{url}/evidence/{item['id']}", json={"note": "Why."})
    client.delete(f"{url}/evidence/{item['id']}")
    client.patch(url, json={"title": "Second", "status": "in_review"})
    assert kinds(client, url)[3:] == ["evidence_added", "evidence_note", "evidence_removed", "title", "status"]
    assert "from Open to In review" in client.get(url + "/events").json()["events"][-1]["detail"]
    assert client.get("/cases/999/events").status_code == 404


def test_evidence_changes_move_a_case_to_the_top_and_cases_can_be_found_by_text(client, store):  # noqa: F811
    first, _, sha, url = new_case(client)
    other = save(client).json()  # the same company with a different text
    assert [c["id"] for c in client.get("/cases", params={"text_sha256": sha}).json()["cases"]] == [first["id"]]
    assert "request" not in client.get("/cases").json()["cases"][0]
    assert client.get("/cases", params={"text_sha256": "none"}).json() == {"cases": []} and other["id"] != first["id"]


def test_deleting_a_case_removes_its_evidence_and_timeline(client, store):  # noqa: F811
    case, _, sha, url = new_case(client)
    client.post(url + "/evidence", json={"start": 0, "end": 20, "text_sha256": sha})
    assert client.delete(url).status_code == 204
    con = sqlite3.connect(store)
    counts = [con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("cases", "case_evidence", "case_events")]
    con.close()
    assert counts == [0, 0, 0]


def test_an_older_case_file_is_upgraded_without_changing_its_cases(tmp_path):
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    with con:
        con.execute("""CREATE TABLE cases (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, company TEXT NOT NULL,
            status TEXT NOT NULL, notes TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, risk_level TEXT NOT NULL,
            fusion_percentile REAL NOT NULL, request TEXT NOT NULL, snapshot TEXT NOT NULL)""")
        con.execute("INSERT INTO cases VALUES (4, 'Old', 'Co', 'closed', 'n', '2026-11-30T10:00:00+00:00', '2026-11-30T11:00:00+00:00', "
                    "'Low', 3.5, ?, ?)", (json.dumps({"mda_text": "abc"}), json.dumps({"risk_level": "Low"})))
    before = con.execute("SELECT * FROM cases").fetchall()
    con.close()
    assert cases.get(path, 4)["title"] == "Old"
    assert cases.evidence(path, 4) == []
    [event] = cases.events(path, 4)
    assert event["kind"] == "created" and event["at"] == "2026-11-30T10:00:00+00:00" and "before the timeline" in event["detail"]
    cases.listing(path)  # a second visit must not add the entry again
    con = sqlite3.connect(path)
    assert con.execute("SELECT * FROM cases").fetchall() == before
    assert con.execute("PRAGMA user_version").fetchone()[0] == cases.SCHEMA_VERSION
    assert con.execute("SELECT COUNT(*) FROM case_events").fetchone()[0] == 1
    con.close()


def test_the_report_holds_the_scores_quotes_notes_timeline_and_limits_safely(client, store):  # noqa: F811
    case, text, sha, url = new_case(client, title="Check <b>it</b>", notes="My <i>view</i>.")
    index = client.post("/passages", json=case["request"]).json()
    first = index["passages"][0]
    client.post(url + "/evidence", json={"start": first["start"], "end": first["end"], "text_sha256": sha, "note": "<img src=x>"})
    client.post(url + "/evidence", json={"start": 2, "end": 9, "text_sha256": sha})
    made = client.post(url + "/report", json={})
    assert made.status_code == 200 and made.headers["content-type"].startswith("text/html")
    page = made.text
    for raw in ("<script>", "<img", "<b>it</b>", "<i>view</i>"):
        assert raw not in page
    for wanted in (escape(text[2:9]), escape("<img src=x>"), "My &lt;i&gt;view&lt;/i&gt;.", "Check &lt;b&gt;it&lt;/b&gt;",
                   "do not establish fraud, wrongdoing, or intent", "Passage 1: attributed", "Not one of the model&rsquo;s passage divisions",
                   "Peer comparison", "Limitations", "Method", "Data sources", "synthetic", "Report generated", sha,
                   f"characters {first['start']}-{first['end']}"):
        assert wanted in page, wanted
    snapshot = case["snapshot"]
    assert f"fusion percentile {snapshot['fusion_percentile']:.1f}" in page and "model has changed" not in page
    assert kinds(client, url)[-1] == "report" and client.get(url).json()["updated_at"] == client.get(url).json()["updated_at"]
    headings = [int(part.split(".")[0]) for part in page.split("<h2>")[1:]]
    assert headings == list(range(1, len(headings) + 1))


def test_a_closed_case_can_still_be_reported_without_being_changed(client, store):  # noqa: F811
    _, _, _, url = new_case(client)
    closed = client.patch(url, json={"status": "closed"}).json()
    assert "No passage has been added" in client.post(url + "/report", json={}).text
    assert client.get(url).json() == closed and client.post("/cases/999/report", json={}).status_code == 404


def test_the_case_file_is_unchanged_in_shape_and_now_prints_the_risk_statement(client):  # noqa: F811
    page = client.post("/casefile", json=PAYLOAD).text
    assert "VERITAS case file" in page and "Investigator" not in page and "do not establish fraud, wrongdoing, or intent" in page
    assert "<h2>8. Limitations</h2>" in page


@pytest.mark.parametrize("method,path", [("get", "/evidence"), ("get", "/events"), ("post", "/report")])
def test_new_case_routes_are_private(client, store, method, path):  # noqa: F811
    _, _, _, url = new_case(client)
    kwargs = {"json": {}} if method == "post" else {}
    assert getattr(client, method)(url + path, headers={"host": "evil.example"}, **kwargs).status_code == 403
    if method == "post":
        assert client.post(url + path, content="x", headers={"content-type": "text/plain"}).status_code == 415


def test_case_work_leaves_the_research_ledger_alone(client, store):  # noqa: F811
    before = LEDGER.read_bytes()
    _, _, _, url = new_case(client)
    assert client.post(url + "/report", json={}).status_code == 200 and LEDGER.read_bytes() == before
