"""Tests for the filing search: exact quotes, refusals and the rules it states. No model is involved."""

import copy
import hashlib
import json
import sys
from pathlib import Path

import ask
import evidence as ev
import pytest
from test_api import LEDGER, PAYLOAD, client  # noqa: F401  (client is a fixture)

sys.path.insert(0, str(Path(__file__).resolve().parent / "ask_eval"))
import evaluate  # noqa: E402

# each paragraph is long enough to be its own passage
FILLER = " This paragraph continues with general remarks about operations, markets and planning." * 5
TEXT = "\n".join((
    "\U0001F4C8 Receivables increased by $412 million because shipments rose late in the quarter." + FILLER,
    "Operating cash flow declined as inventories were built ahead of the product launch." + FILLER,
    "The Company repurchased shares under its buyback programme and paid dividends." + FILLER,
    "Legal proceedings: a lawsuit concerning patents is pending in a federal court." + FILLER,
    "Interest expense was stable and the credit facility remains undrawn." + FILLER,
))


def answer(question: str) -> dict:
    return ask.search(TEXT, question)


def test_passages_are_exact_slices_with_positions_on_the_matched_words():
    d = answer("Why did receivables increase?")
    assert d["answerable"] and d["passages"][0]["index"] == 1
    for p in d["passages"]:
        assert TEXT[p["start"] : p["end"]] == p["text"] and (p["start"], p["end"]) in ev.split_passages(TEXT)
        marked = {ask.stem(p["text"][a:b].lower()) for a, b in p["highlights"]}
        assert marked == {ask.stem(w) for w in p["matched"]}
    first = d["passages"][0]
    a, b = first["sentence"]
    assert first["text"][a:b].endswith("late in the quarter.") and "Receivables increased" in first["text"][a:b]


def test_the_best_passage_comes_first_and_word_forms_match():
    assert answer("What happened to operating cash flows and inventory?")["passages"][0]["index"] == 2
    assert answer("share repurchases and dividend")["passages"][0]["index"] == 3
    assert ask.stem("increased") == ask.stem("increase") and ask.stem("inventories") == ask.stem("inventory")
    assert ask.stem("shipping") == ask.stem("shipped") and ask.stem("paragraphs") == ask.stem("paragraph")


@pytest.mark.parametrize("question", [
    "What cryptocurrency holdings does the company have?",
    "How many employees were hired in Antarctica?",
    "receivables in cryptocurrency mining",
])
def test_it_declines_when_the_filing_does_not_cover_the_question(question):
    d = answer(question)
    assert not d["answerable"] and d["passages"] == [] and d["reason"].startswith("Not enough evidence")


def test_words_absent_from_the_filing_are_named():
    d = answer("cryptocurrency mining revenue")
    assert "cryptocurrency" in d["reason"] and next(t for t in d["terms"] if t["word"] == "cryptocurrency")["found_in"] == 0


def test_one_shared_word_is_not_enough_for_a_longer_question():
    assert not answer("lawsuit about employee pensions")["answerable"]
    assert answer("lawsuit")["answerable"]  # a one-word question needs only that word


@pytest.mark.parametrize("question", [
    "Did the company commit fraud?", "Is there evidence of earnings manipulation?", "Are the executives guilty of misconduct?",
    "Were receivables increased fraudulently?",
])
def test_it_never_judges_fraud_or_wrongdoing(question):
    d = answer(question)
    assert not d["answerable"] and d["passages"] == [] and d["reason"] == ask.DECLINED


def test_a_question_with_no_content_words_is_declined():
    d = answer("What did the company say about it?")
    assert not d["answerable"] and "no specific words" in d["reason"]


def test_results_are_limited_and_deterministic():
    many = "\n".join(f"Revenue growth in region {i} was strong." + FILLER for i in range(12))
    first, again = ask.search(many, "revenue growth"), ask.search(many, "revenue growth")
    assert first == again and len(first["passages"]) == ask.MAX_RESULTS
    assert [p["score"] for p in first["passages"]] == sorted((p["score"] for p in first["passages"]), reverse=True)


def test_the_endpoint_uses_no_model_and_names_the_source(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(client.app.state, "model", None)
    served = client.app.state.requests
    body = {**copy.deepcopy(PAYLOAD), "mda_text": TEXT}
    d = client.post("/ask", json={"request": body, "question": "Why did receivables increase?"}).json()
    assert d["answerable"] and d["source"]["company"] == "Unnamed company"
    assert d["source"]["text_sha256"] == hashlib.sha256(TEXT.encode()).hexdigest() and client.app.state.requests == served


def test_bad_questions_are_rejected_and_the_ledger_is_untouched(client):  # noqa: F811
    before = LEDGER.read_bytes()
    for question in ("", "  ", "ab", "x" * 301):
        assert client.post("/ask", json={"request": PAYLOAD, "question": question}).status_code == 422
    assert client.post("/ask", json={"question": "revenue"}).status_code == 422
    assert client.post("/ask", json={"request": PAYLOAD, "question": "revenue growth"}).status_code == 200
    assert LEDGER.read_bytes() == before


def spec() -> dict:
    return json.loads(evaluate.QUESTIONS.read_text(encoding="utf-8"))


def test_the_question_set_has_the_required_mix():
    questions = spec()["questions"]
    assert 20 <= len(questions) <= 30 and len({q["id"] for q in questions}) == len(questions)
    kinds = {q["kind"] for q in questions}
    assert {"numerical", "comparison", "several passages", "unanswerable", "judgement"} <= kinds
    assert all(bool(q["evidence"]) != (q["kind"] in ("unanswerable", "judgement")) for q in questions)


def test_grading_distinguishes_complete_partial_missed_and_declined():
    q = {"id": 1, "kind": "several passages", "evidence": [["alpha  rose"], ["beta fell", "beta sank"]]}
    found = lambda *texts: {"answerable": bool(texts), "passages": [{"index": i, "text": t} for i, t in enumerate(texts, 1)]}  # noqa: E731
    assert evaluate.grade(q, found("alpha\nrose", "then beta sank"))["outcome"] == "complete"
    assert evaluate.grade(q, found("x", "alpha rose"))["outcome"] == "partial"
    assert evaluate.grade(q, found("x"))["outcome"] == "missed" and evaluate.grade(q, found())["outcome"] == "wrongly declined"
    none = {"id": 2, "kind": "unanswerable", "evidence": []}
    assert evaluate.grade(none, found())["outcome"] == "correctly declined"
    assert evaluate.grade(none, found("x"))["outcome"] == "wrongly answered"


def test_the_saved_results_describe_the_current_search_and_questions(client):  # noqa: F811
    saved = json.loads(evaluate.RESULTS.read_text(encoding="utf-8"))
    assert saved["search_sha256"] == evaluate.fingerprint(Path(ask.__file__)), "ask.py changed: rerun the evaluation"
    assert saved["questions_sha256"] == evaluate.fingerprint(evaluate.QUESTIONS), "questions changed: rerun the evaluation"
    assert saved["summary"] == evaluate.summarise(saved["questions"]) and saved["quotes_that_differ_from_the_filing"] == 0
    served = client.get("/ask/evaluation").json()
    assert served["current"] and served["summary"] == saved["summary"] and served["verified_by"] == spec()["verified_by"]


@pytest.mark.skipif(not evaluate.FILINGS.exists(), reason="the real filings are not built on this computer")
def test_the_saved_results_reproduce_from_the_filings():
    texts = evaluate.filings()
    saved = {e["id"]: e for e in json.loads(evaluate.RESULTS.read_text(encoding="utf-8"))["questions"]}
    for q in spec()["questions"]:
        assert all(evaluate.squash(quote) in evaluate.squash(texts[q["company"]]) for group in q["evidence"] for quote in group), q["id"]
        assert evaluate.grade(q, ask.search(texts[q["company"]], q["question"])) == saved[q["id"]], q["id"]
