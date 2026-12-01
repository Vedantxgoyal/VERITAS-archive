"""Runs the Ask the filing evaluation and writes the figures and a sheet for a person to check.

    python ml/serving/ask_eval/evaluate.py

Needs the real example filings (ml/serving/make_real_companies.py). Writes results.json beside this file
and a review sheet, with the retrieved passages, to ml/data/processed/ask_eval_review.md.
"""

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import ask  # noqa: E402

QUESTIONS = HERE / "questions.json"
RESULTS = HERE / "results.json"
PROCESSED = HERE.parents[1] / "data" / "processed"
FILINGS = PROCESSED / "demo" / "real_companies.json"
REVIEW = PROCESSED / "ask_eval_review.md"

squash = lambda s: " ".join(s.split())  # noqa: E731


def fingerprint(path: Path) -> str:
    """SHA-256 of the text, whatever line endings the checkout uses."""
    return hashlib.sha256(path.read_text(encoding="utf-8").encode()).hexdigest()


def filings() -> dict[str, str]:
    companies = json.loads(FILINGS.read_text(encoding="utf-8"))["companies"]
    return {c["id"]: c["mda_text"].strip() for c in companies}


def grade(question: dict, found: dict) -> dict:
    """One question's outcome. An answerable question is complete when every evidence entry appears in a returned
    passage, partial when only some do."""
    passages = [squash(p["text"]) for p in found["passages"]]
    entry = {"id": question["id"], "kind": question["kind"], "answered": found["answerable"],
             "returned": [p["index"] for p in found["passages"]]}
    if not question["evidence"]:
        entry["outcome"] = "wrongly answered" if found["answerable"] else "correctly declined"
        return entry
    ranks = []
    for group in question["evidence"]:
        rank = next((i for i, text in enumerate(passages, 1) if any(squash(q) in text for q in group)), None)
        ranks.append(rank)
    entry["evidence_ranks"] = ranks
    entry["first_is_relevant"] = 1 in ranks
    if not found["answerable"]:
        entry["outcome"] = "wrongly declined"
    elif all(ranks):
        entry["outcome"] = "complete"
    else:
        entry["outcome"] = "partial" if any(ranks) else "missed"
    return entry


def summarise(entries: list[dict]) -> dict:
    answerable = [e for e in entries if "evidence_ranks" in e]
    unanswerable = [e for e in entries if e["kind"] == "unanswerable"]
    judgement = [e for e in entries if e["kind"] == "judgement"]
    count = lambda rows, outcome: sum(e["outcome"] == outcome for e in rows)  # noqa: E731
    return {
        "answerable": {"questions": len(answerable), "complete": count(answerable, "complete"), "partial": count(answerable, "partial"),
                       "missed": count(answerable, "missed"), "wrongly_declined": count(answerable, "wrongly declined"),
                       "first_passage_relevant": sum(e["first_is_relevant"] for e in answerable)},
        "unanswerable": {"questions": len(unanswerable), "correctly_declined": count(unanswerable, "correctly declined")},
        "judgement": {"questions": len(judgement), "correctly_declined": count(judgement, "correctly declined")},
    }


def main() -> None:
    spec = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    texts = filings()
    entries, sheet = [], ["# Ask the filing: review sheet", "",
                          "For each question check: is the expected quote really the answer? Is any returned passage also a good answer?",
                          "For unanswerable questions: does the filing truly not answer it? Then put your name in `verified_by` in questions.json.", ""]
    bad_quotes = 0
    for q in spec["questions"]:
        text = texts[q["company"]]
        for group in q["evidence"]:
            for quote in group:
                if squash(quote) not in squash(text):
                    raise SystemExit(f"question {q['id']}: expected quote is not in the filing: {quote!r}")
        found = ask.search(text, q["question"])
        bad_quotes += sum(text[p["start"] : p["end"]] != p["text"] for p in found["passages"])
        entry = grade(q, found)
        entries.append(entry)
        sheet += [f"## {q['id']}. {q['question']}", "", f"{q['company']}, {q['kind']}. Result: **{entry['outcome']}**", ""]
        for group in q["evidence"]:
            sheet.append("Expected quote: " + " OR ".join(f"“{g}”" for g in group))
        if found["answerable"]:
            for rank, p in enumerate(found["passages"], 1):
                sheet += ["", f"{rank}. Passage {p['index']} (characters {p['start']}-{p['end']}):", "", "> " + squash(p["text"])]
        else:
            sheet += ["", f"Declined: {found['reason']}"]
        sheet += ["", "- [ ] checked", ""]
    summary = summarise(entries)
    RESULTS.write_text(json.dumps({
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"), "verified_by": spec["verified_by"],
        "rules": {"min_terms": ask.MIN_TERMS, "min_coverage": ask.MIN_COVERAGE, "max_results": ask.MAX_RESULTS},
        "search_sha256": fingerprint(HERE.parent / "ask.py"), "questions_sha256": fingerprint(QUESTIONS),
        "quotes_that_differ_from_the_filing": bad_quotes, "summary": summary, "questions": entries,
    }, indent=1) + "\n", encoding="utf-8")
    REVIEW.write_text("\n".join(sheet), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    for e in entries:
        print(e["id"], e["kind"], "->", e["outcome"], e.get("evidence_ranks", ""))
    print("quotes differing from the filing:", bad_quotes)


if __name__ == "__main__":
    main()
