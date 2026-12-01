"""Ask the filing: finds the passages of one filing that share the question's words. No language model.

Nothing is written or judged: the answer is exact passages, or "not enough evidence". These rules were fixed
before the evaluation questions in ask_eval/ were written, and are not tuned on them.

1. Words are lower-cased letters and numbers, reduced to a rough stem. Common words and question phrasing
   are ignored.
2. Passages (the same divisions as the evidence explorer) are ranked by BM25 over this filing only.
3. A passage counts as evidence only if it holds at least MIN_TERMS of the question's distinct words (or
   all of them, if there are fewer) carrying at least MIN_COVERAGE of the question's total rarity weight. A
   word that is nowhere in the filing counts fully against coverage.
4. Questions that ask for a judgement about fraud or wrongdoing are always declined.
"""

import math
import re
from collections import Counter

from evidence import split_passages
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

K1, B = 1.5, 0.75
MIN_TERMS, MIN_COVERAGE = 2, 0.5
MAX_RESULTS = 5

WORD = re.compile(r"[A-Za-z]+|\d+(?:[.,]\d+)*")
# phrasing that says how a question is asked, not what it is about
QUESTION_WORDS = frozenset((
    "company", "companys", "filing", "report", "explain", "explains", "explained", "describe", "describes", "tell", "say", "says",
    "said", "mention", "mentions", "mentioned", "discuss", "discusses", "according", "did", "does", "do", "much", "many", "happen",
    "happened", "give", "list", "show", "please",
))
JUDGEMENT = re.compile(r"\b(fraud\w*|manipulat\w*|misconduct|wrongdoing|guilt\w*|cook\w* the books|lying|lied|deceiv\w*|decept\w*|illegal\w*)\b", re.I)

METHOD = ("Word matching over this filing only: passages are ranked by how many of the question's less common words they contain. "
          "Nothing is written, calculated or interpreted. A passage that matches may still not answer the question, and one that "
          "words the answer differently can be missed.")
DECLINED = ("VERITAS cannot judge whether anyone committed fraud or acted wrongly. It can find passages on a topic, for example "
            "revenue recognition, legal proceedings or restatements.")


def stem(word: str) -> str:
    """A rough common stem, so that plurals and simple verb forms match. Applied alike to question and text."""
    if len(word) > 4 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    for ending in ("ing", "ed"):
        if len(word) - len(ending) >= 3 and word.endswith(ending):
            word = word[: -len(ending)]
            if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "lsz":
                word = word[:-1]
            break
    if len(word) > 3 and word.endswith("e"):
        word = word[:-1]
    return word


def tokens(text: str) -> list[tuple[str, int, int]]:
    """(stem, start, end) of every word and number in the text."""
    return [(stem(m.group().lower()), *m.span()) for m in WORD.finditer(text)]


def question_terms(question: str) -> dict[str, str]:
    """The stems that carry the question's meaning, each with the word as the user wrote it."""
    out: dict[str, str] = {}
    for m in WORD.finditer(question.replace("'s", "").replace("’s", "")):
        word = m.group().lower()
        if len(word) > 1 and word not in ENGLISH_STOP_WORDS and word not in QUESTION_WORDS:
            out.setdefault(stem(word), word)
    return out


def _sentence(passage: str, spans: list[tuple[str, int, int]], weight: dict[str, float]) -> tuple[int, int]:
    """The sentence of the passage whose distinct question words weigh most."""
    cuts = [0, *(m.end() for m in re.finditer(r"(?<=[.!?])\s+(?=[A-Z0-9\"(])|\n+", passage)), len(passage)]
    best, best_score = (0, len(passage)), -1.0
    for start, end in zip(cuts, cuts[1:], strict=False):
        score = sum(weight[t] for t in {t for t, a, b in spans if a >= start and b <= end})
        if score > best_score and passage[start:end].strip():
            best, best_score = (start, start + len(passage[start:end].rstrip())), score
    return best


def search(text: str, question: str, limit: int = MAX_RESULTS) -> dict:
    """Evidence passages for a question, or the reason none is given. Positions count characters of `text`."""
    spans = split_passages(text)
    terms = question_terms(question)
    out = {"question": question, "answerable": False, "reason": None, "terms": [], "passages": [], "passages_total": len(spans),
           "method": METHOD}
    docs = [tokens(text[s:e]) for s, e in spans]
    counts = [Counter(t for t, _, _ in d) for d in docs]
    frequency = {t: sum(t in c for c in counts) for t in terms}
    out["terms"] = [{"word": word, "found_in": frequency[t]} for t, word in terms.items()]
    if JUDGEMENT.search(question):
        out["reason"] = DECLINED
        return out
    if not terms:
        out["reason"] = "The question has no specific words to look for. Name the item or topic you mean."
        return out
    n = len(spans)
    weight = {t: math.log(1 + (n - df + 0.5) / (df + 0.5)) for t, df in frequency.items()}
    total, needed = sum(weight.values()), min(MIN_TERMS, len(terms))
    average = sum(len(d) for d in docs) / n if n else 0.0
    found = []
    for i, (count, doc) in enumerate(zip(counts, docs, strict=True)):
        held = [t for t in terms if count[t]]
        coverage = sum(weight[t] for t in held) / total
        if len(held) < needed or coverage < MIN_COVERAGE:
            continue
        score = sum(weight[t] * count[t] * (K1 + 1) / (count[t] + K1 * (1 - B + B * len(doc) / average)) for t in held)
        found.append((score, coverage, i, held))
    if not found:
        absent = [word for t, word in terms.items() if not frequency[t]]
        out["reason"] = ("Not enough evidence: no passage holds enough of the question's words."
                         + (f" Not found anywhere in this text: {', '.join(absent)}." if absent else ""))
        return out
    found.sort(key=lambda f: (-f[0], f[2]))
    for score, coverage, i, held in found[:limit]:
        start, end = spans[i]
        passage = text[start:end]
        hits = [(t, a, b) for t, a, b in docs[i] if t in held]
        out["passages"].append({
            "index": i + 1, "start": start, "end": end, "text": passage, "score": round(score, 4), "coverage": round(coverage, 3),
            "matched": [terms[t] for t in held], "highlights": [[a, b] for _, a, b in hits],
            "sentence": list(_sentence(passage, hits, weight)),
        })
    out["answerable"] = True
    return out
