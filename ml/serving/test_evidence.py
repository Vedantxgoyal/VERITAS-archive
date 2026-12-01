"""Tests for reason groups, passage attribution, peers and the case file, using the synthetic model."""

import copy
import hashlib
import json

import api
import evidence as ev
import numpy as np
import pandas as pd
import peers
import pytest
from test_api import LEDGER, PAYLOAD, RISKY, client, refused_fields  # noqa: F401  (client is a fixture)

TEXT = "\n".join(["Overview", "The company may not achieve revenue growth. " * 12,
                  "Liquidity and customers are discussed here with no investigation of any restatement. " * 40,
                  "Short tail about customers."])


def investigate(c, **over):
    body = copy.deepcopy(PAYLOAD)
    body.update(over)
    return c.post("/investigate", json=body)


def test_passage_spans_are_exact_slices_that_cover_all_text_without_overlap():
    spans = ev.split_passages(TEXT)
    assert all(a < b for a, b in spans) and all(x[1] <= y[0] for x, y in zip(spans, spans[1:], strict=False))
    assert all(b - a <= ev.MAX_PASSAGE_CHARS for a, b in spans)
    joined = "".join(TEXT[a:b] for a, b in spans)
    assert "".join(joined.split()) == "".join(TEXT.split())
    long_word = "x" * 4000
    assert "".join(long_word[a:b] for a, b in ev.split_passages(long_word)) == long_word


def test_generic_terms_are_only_those_made_entirely_of_generic_words():
    assert ev.is_generic("billion") and ev.is_generic("and billion") and ev.is_generic("the company")
    assert not ev.is_generic("investigation") and not ev.is_generic("our credit")


def test_highlight_spans_allow_numbers_between_words_but_not_other_words():
    s = "We spent and $5 billion on it; andbillion is not a match, nor is and the billion."
    assert [s[a:b] for a, b in ev.term_spans(s, "and billion")] == ["and $5 billion"]


def test_reason_groups_add_up_to_the_fusion_score(client):  # noqa: F811
    d = investigate(client).json()
    reasons = d["investigation"]["reasons"]
    total = reasons["intercept"] + sum(g["contribution"] for g in reasons["groups"])
    assert total == pytest.approx(d["result"]["fusion_score"]) == pytest.approx(reasons["fusion_score"])
    assert [g["group"] for g in reasons["groups"]] == ev.GROUP_ORDER


def test_passage_attribution_reconciles_with_the_text_score_and_quotes_the_input(client):  # noqa: F811
    text = TEXT + "\n" + RISKY
    d = investigate(client, mda_text=text).json()
    p = d["investigation"]["passages"]
    clean = text.strip()
    assert p["text_score_intercept"] + p["term_total"] == pytest.approx(p["text_score"])
    assert p["located_in_passages"] + p["not_located"] == pytest.approx(p["term_total"])
    for item in p["raising"] + p["lowering"]:
        assert clean[item["start"] : item["end"]] == item["text"]
        assert not any(ev.is_generic(t["term"]) for t in item["terms"])
    assert all(x["contribution"] > 0 for x in p["raising"]) and all(x["contribution"] < 0 for x in p["lowering"])
    assert p["method"].startswith("Approximation")


def test_all_passages_together_hold_the_located_total(client):  # noqa: F811
    investigate(client)
    model = api.app.state.model
    scored = model.score_features(model.features_from_items(PAYLOAD["financial_features"]), [TEXT])
    out = ev.passage_attribution(model, scored, TEXT, n_raise=1000, n_lower=1000)
    seen = {x["index"]: x for x in out["raising"] + out["lowering"]}
    assert sum(x["contribution_with_generic_terms"] for x in seen.values()) == pytest.approx(out["located_in_passages"], abs=1e-6)


def test_estimated_and_clipped_values_are_flagged(client):  # noqa: F811
    big = dict(PAYLOAD["financial_features"], at=1e12)
    factors = investigate(client, financial_features=big, previous_year_features=None).json()["investigation"]["factors"]
    by = {f["feature"]: f for f in factors}
    assert by["sgi"]["estimated"] and by["sgi"]["value"] is None
    assert by["log_at"]["clipped"] and not by["log_at"]["estimated"]


def test_source_comes_from_a_server_side_match_only(client):  # noqa: F811
    demo = client.get("/demos").json()["companies"][-1]
    body = {k: demo[k] for k in ("financial_features", "previous_year_features", "mda_text", "supplied_ratios") if k in demo}
    src = client.post("/investigate", json=body).json()["investigation"]["source"]
    assert src["company"] == demo["name"]
    assert src["text_sha256"] == hashlib.sha256(demo["mda_text"].strip().encode()).hexdigest()
    edited = client.post("/investigate", json=dict(body, mda_text=body["mda_text"] + " Edited.")).json()["investigation"]
    assert edited["source"]["company"] == "Unnamed company" and edited["source"]["fiscal_year"] is None
    assert edited["peers"]["available"] is False and "fiscal year is unknown" in edited["peers"]["reason"]
    assert client.post("/investigate", json=dict(body, company_name="Someone")).status_code == 422


def table(n, fyear=2014, log_at=5.0):
    return pd.DataFrame({"gvkey": np.arange(n), "fyear": fyear, "log_at": log_at, "reoa": np.arange(n, dtype=float)})


FACTOR = [{"feature": "reoa", "label": "Retained earnings / assets", "value": 9.0}]


def test_peers_use_year_and_size_exclude_the_subject_and_need_a_minimum_group():
    mixed = pd.concat([table(40), table(40, fyear=2013), table(40, log_at=9.0)])
    out = peers.compare(mixed, FACTOR, 2014, 5.0, exclude_gvkey=0)
    assert out["available"] and out["peers"] == 39 and out["features"][0]["percentile"] == pytest.approx(100 * 9 / 39)
    few = peers.compare(table(29), FACTOR, 2014, 5.0)
    assert not few["available"] and few["features"] == [] and "at least 30" in few["reason"]
    gaps = table(40)
    gaps.loc[:20, "reoa"] = np.nan
    f = peers.compare(gaps, FACTOR, 2014, 5.0)["features"][0]
    assert f["percentile"] is None and f["peers_missing"] == 21


def test_peers_report_why_they_are_unavailable():
    assert "fiscal year" in peers.compare(table(40), FACTOR, None, 5.0)["reason"]
    assert "make_peers" in peers.compare(None, FACTOR, 2014, 5.0)["reason"]


def test_case_file_is_self_contained_and_escapes_the_filing_text(client):  # noqa: F811
    attack = "<script>alert(1)</script> <img src=x onerror=alert(2)> investigation restatement customers liquidity. " * 5
    r = client.post("/casefile", json=dict(PAYLOAD, mda_text=attack))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    page = r.text
    assert "<script" not in page and "<img" not in page and "&lt;script&gt;" in page
    assert "default-src 'none'" in page and "http://" not in page and "https://" not in page
    for part in ("not a finding or accusation of fraud", "Text SHA-256", "Limitations", "Approximation", "No peer comparison"):
        assert part in page


def test_thin_input_gets_no_investigation_or_case_file(client):  # noqa: F811
    thin = {"financial_features": {"at": 100.0}, "mda_text": "zzqx blorf wibble " * 40}
    for path in ("/investigate", "/casefile"):
        assert refused_fields(client.post(path, json=thin)) == {"financial_features", "mda_text"}


def test_investigation_never_touches_the_ledger(client):  # noqa: F811
    before = LEDGER.read_bytes()
    investigate(client)
    client.post("/casefile", json=PAYLOAD)
    assert LEDGER.read_bytes() == before
    json.dumps(investigate(client).json())


def test_the_passage_index_covers_the_whole_text_with_exact_positions(client):  # noqa: F811
    text = "\U0001F4C8 r\u00e9sum\u00e9 \u2014 " + TEXT + "\n" + RISKY
    body = {**copy.deepcopy(PAYLOAD), "mda_text": text}
    d = client.post("/passages", json=body).json()
    whole = d["text"]
    assert whole == text.strip() and d["source"]["text_sha256"] == hashlib.sha256(whole.encode()).hexdigest()
    spans = [(p["start"], p["end"]) for p in d["passages"]]
    assert spans == ev.split_passages(whole) and [p["index"] for p in d["passages"]] == list(range(1, len(spans) + 1))
    assert "".join("".join(whole[a:b].split()) for a, b in spans) == "".join(whole.split())
    assert d["terms"] and any(t["spans"] for t in d["terms"])
    for term in d["terms"]:
        for a, b in term["spans"]:
            assert ev.term_spans(whole[a:b], term["term"]) == [(0, b - a)]
    for p in d["passages"]:
        length = p["end"] - p["start"]
        assert all(0 <= a < b <= length for a, b in p["highlights"])


def test_ranked_passages_are_the_same_entries_as_in_the_index(client):  # noqa: F811
    body = {**copy.deepcopy(PAYLOAD), "mda_text": TEXT + "\n" + RISKY}
    index = client.post("/passages", json=body).json()
    ranked = client.post("/investigate", json=body).json()["investigation"]["passages"]
    by_number = {p["index"]: p for p in index["passages"]}
    assert ranked["raising"] + ranked["lowering"]
    for p in ranked["raising"] + ranked["lowering"]:
        assert {k: v for k, v in p.items() if k != "text"} == by_number[p["index"]]
        assert p["text"] == index["text"][p["start"] : p["end"]]


def test_the_passage_index_refuses_thin_input_and_leaves_the_ledger_alone(client):  # noqa: F811
    before = LEDGER.read_bytes()
    thin = {"financial_features": {"at": 100.0}, "mda_text": "zzqx blorf wibble " * 40}
    assert refused_fields(client.post("/passages", json=thin)) == {"financial_features", "mda_text"}
    assert client.post("/passages", json=PAYLOAD).status_code == 200 and LEDGER.read_bytes() == before
