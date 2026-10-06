"""MD&A text features for Baseline 2 (EXPERIMENT_PROTOCOL.md sections 8 and 9).

Two TF-IDF blocks, both fitted on a stage's fit rows only (the fit-set guard is mandatory):

  word  unigrams + bigrams of the whole Item 7, alphabetic tokens, at most 50,000 terms
  char  `char_wb` 3-5-grams of the first 6,000 characters of Item 7, at most 20,000 terms
        (character n-grams over the full text would need billions of non-zeros)

Both keep terms with document frequency >= 5 in the fit rows, ranked by document frequency with
ties broken alphabetically, so the selection is deterministic. Vocabularies are chosen once per
stage ("tuning": purged train; "final": purged train + purged validation); counts are taken once
over the union of the two vocabularies, so no document is tokenised twice per block and no
statistic is computed from rows outside the fit set. TF-IDF uses sublinear term frequency and L2
norm with inverse document frequencies from the fit rows only.

Scalar features (secondary ablation) are crude, documented heuristics, not the Loughran-McDonald
dictionary (not in the repository, U12): log word count, Gunning-Fog readability, negation ratio,
hedging ratio from the explicit list below, and cosine similarity to the firm's previous-year MD&A.
"""

import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.sparse as sp
from joblib import Parallel, delayed
from sklearn.feature_extraction.text import CountVectorizer, TfidfTransformer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dataset"))
from split_assignment import assert_fit_only  # noqa: E402

BLOCKS = {
    "word": {"analyzer": "word", "ngram_range": (1, 2), "token_pattern": r"(?u)\b[a-z][a-z]+\b",
             "max_terms": 50_000, "min_df": 5, "prefix_chars": None},
    "char": {"analyzer": "char_wb", "ngram_range": (3, 5), "token_pattern": None,
             "max_terms": 20_000, "min_df": 5, "prefix_chars": 6_000},
}
CHUNK = 1_000
HEDGE = ["may", "might", "could", "would", "possibly", "perhaps", "uncertain", "uncertainty",
         "approximately", "believe", "expect", "anticipate", "estimate", "assume", "depend",
         "unclear", "potential", "contingent", "subject to", "no assurance"]
NEGATION = ["no", "not", "never", "none", "neither", "nor", "cannot", "without"]
_WORD = re.compile(r"[a-z]+(?:'[a-z]+)?")
_SENTENCE = re.compile(r"[.!?]+(?:\s|$)")
_SYLLABLE = re.compile(r"[aeiouy]+")


def _analyzer(block: str):
    spec = BLOCKS[block]
    kwargs = {"analyzer": spec["analyzer"], "ngram_range": spec["ngram_range"], "lowercase": True}
    if spec["token_pattern"]:
        kwargs["token_pattern"] = spec["token_pattern"]
    return CountVectorizer(**kwargs).build_analyzer()


def _prefix(text: str, block: str) -> str:
    n = BLOCKS[block]["prefix_chars"]
    return text if n is None else text[:n]


def _df_chunk(texts: list[str], block: str) -> Counter:
    analyze, out = _analyzer(block), Counter()
    for t in texts:
        out.update(set(analyze(_prefix(t, block))))
    return out


def document_frequencies(texts: list[str], block: str, n_jobs: int = 2) -> Counter:
    chunks = [texts[i:i + CHUNK] for i in range(0, len(texts), CHUNK)]
    total: Counter = Counter()
    for part in Parallel(n_jobs=n_jobs)(delayed(_df_chunk)(c, block) for c in chunks):
        total.update(part)
    return total


def select_terms(df: Counter, block: str) -> list[str]:
    spec = BLOCKS[block]
    kept = [(term, n) for term, n in df.items() if n >= spec["min_df"]]
    kept.sort(key=lambda item: (-item[1], item[0]))
    return [term for term, _ in kept[: spec["max_terms"]]]


def fit_vocabularies(texts_a: list[str], texts_b: list[str], block: str, n_jobs: int = 2) -> dict:
    """Tuning vocabulary from the purged-train texts (A); final vocabulary from A plus the
    purged-validation texts (B). Callers must have checked A and B against the fit-set guard."""
    df_a = document_frequencies(texts_a, block, n_jobs)
    df_b = document_frequencies(texts_b, block, n_jobs)
    tuning = select_terms(df_a, block)
    final = select_terms(df_a + df_b, block)
    union = list(dict.fromkeys([*tuning, *final]))
    return {"tuning": tuning, "final": final, "union": union}


def _count_chunk(texts: list[str], vocabulary: dict[str, int], block: str) -> sp.csr_matrix:
    spec = BLOCKS[block]
    kwargs = {"analyzer": spec["analyzer"], "ngram_range": spec["ngram_range"], "lowercase": True,
              "vocabulary": vocabulary, "dtype": np.float32}
    if spec["token_pattern"]:
        kwargs["token_pattern"] = spec["token_pattern"]
    return CountVectorizer(**kwargs).transform([_prefix(t, block) for t in texts])


def count_matrix(texts: list[str], vocab: list[str], block: str, n_jobs: int = 2) -> sp.csr_matrix:
    index = {term: i for i, term in enumerate(vocab)}
    chunks = [texts[i:i + CHUNK] for i in range(0, len(texts), CHUNK)]
    parts = Parallel(n_jobs=n_jobs)(delayed(_count_chunk)(c, index, block) for c in chunks)
    return sp.vstack(parts, format="csr")


def stage_columns(vocabs: dict, stage: str) -> np.ndarray:
    position = {term: i for i, term in enumerate(vocabs["union"])}
    return np.array([position[t] for t in vocabs[stage]], dtype=np.int64)


class TfidfStage:
    """TF-IDF over one block for one stage; the inverse document frequencies come from fit rows only."""

    def __init__(self, counts: sp.csr_matrix, vocabs: dict, stage: str) -> None:
        self.stage = stage
        self.columns = stage_columns(vocabs, stage)
        self.terms = vocabs[stage]
        self.counts = counts[:, self.columns].tocsr()
        self.fitted = False

    def fit(self, rows: np.ndarray, keys: pd.DataFrame, splits: pd.DataFrame, population: str) -> "TfidfStage":
        assert_fit_only(keys, splits, self.stage, population)
        self.tfidf = TfidfTransformer(sublinear_tf=True, norm="l2").fit(self.counts[rows])
        self.fitted = True
        return self

    def transform(self, rows: np.ndarray | None = None) -> sp.csr_matrix:
        if not self.fitted:
            raise RuntimeError("TF-IDF stage is not fitted")
        x = self.counts if rows is None else self.counts[rows]
        return self.tfidf.transform(x).astype(np.float32).tocsr()


# ------------------------------------------------------------------ scalar ablation features


def scalar_features(text: str) -> dict[str, float]:
    low = text.lower()
    words = _WORD.findall(low)
    n = max(len(words), 1)
    sentences = max(len(_SENTENCE.findall(text)), 1)
    complex_words = sum(1 for w in words if len(_SYLLABLE.findall(w)) >= 3)
    counts = Counter(words)
    hedge = sum(counts[h] for h in HEDGE if " " not in h) + sum(low.count(h) for h in HEDGE if " " in h)
    negation = sum(counts[w] for w in NEGATION) + low.count("n't")
    return {
        "log_words": float(np.log(n)),
        "fog": 0.4 * (n / sentences + 100 * complex_words / n),
        "negation_ratio": negation / n,
        "hedge_ratio": hedge / n,
    }


def previous_year_similarity(tfidf: sp.csr_matrix, gvkey: np.ndarray, fyear: np.ndarray) -> np.ndarray:
    """Cosine similarity of each row to the same firm's fiscal year fyear - 1 row (NaN if absent).
    Rows are L2-normalised, so the dot product is the cosine."""
    index = {(g, y): i for i, (g, y) in enumerate(zip(gvkey, fyear, strict=True))}
    prev = np.array([index.get((g, y - 1), -1) for g, y in zip(gvkey, fyear, strict=True)])
    out = np.full(len(gvkey), np.nan)
    have = np.flatnonzero(prev >= 0)
    for start in range(0, len(have), 2000):
        part = have[start:start + 2000]
        out[part] = np.asarray(tfidf[part].multiply(tfidf[prev[part]]).sum(axis=1)).ravel()
    return out
