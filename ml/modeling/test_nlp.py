"""Tests for the NLP features and Baseline 2 plumbing. The mini pipeline uses every positive and a
few negatives per split; test and late are never scored."""

import hashlib
import json
from collections import Counter

import evaluation as ev
import nlp_baseline as nb
import nlp_features as nf
import numpy as np
import pandas as pd
import pytest
import scipy.sparse as sp
import split_assignment as sa
from sklearn.feature_extraction.text import CountVectorizer

DOCS = ["the company may not recover the receivable", "the company expects revenue growth",
        "revenue growth may slow and the company may not recover", "unrelated filing text here"]


def test_select_terms_rank_by_document_frequency_then_alphabet_with_min_df_and_cap(monkeypatch):
    monkeypatch.setitem(nf.BLOCKS, "word", {**nf.BLOCKS["word"], "min_df": 2, "max_terms": 3})
    df = Counter({"zebra": 5, "apple": 5, "mango": 4, "rare": 1, "pear": 2})
    assert nf.select_terms(df, "word") == ["apple", "zebra", "mango"]


def test_document_frequency_counts_documents_not_occurrences():
    df = nf.document_frequencies(["alpha alpha alpha beta", "alpha gamma"], "word", n_jobs=1)
    assert df["alpha"] == 2 and df["beta"] == 1 and df["alpha beta"] == 1


def test_parallel_and_serial_document_frequencies_agree():
    texts = DOCS * 30
    assert nf.document_frequencies(texts, "word", n_jobs=1) == nf.document_frequencies(texts, "word", n_jobs=2)


@pytest.mark.parametrize("block", ["word", "char"])
def test_count_matrix_matches_a_plain_countvectorizer_with_the_same_vocabulary(block):
    df = nf.document_frequencies(DOCS, block, n_jobs=1)
    vocab = sorted(df)[:200]
    mine = nf.count_matrix(DOCS, vocab, block, n_jobs=1)
    spec = nf.BLOCKS[block]
    kwargs = {"analyzer": spec["analyzer"], "ngram_range": spec["ngram_range"], "vocabulary": vocab, "lowercase": True}
    if spec["token_pattern"]:
        kwargs["token_pattern"] = spec["token_pattern"]
    reference = CountVectorizer(**kwargs).transform([nf._prefix(d, block) for d in DOCS])
    assert (mine != reference).nnz == 0


def test_char_block_ignores_everything_after_its_prefix():
    prefix = nf.BLOCKS["char"]["prefix_chars"]
    a = "x" * 10 + " revenue " * 5 + "z" * prefix
    b = a[:prefix] + " zzzzz secret tail " * 50
    vocab = sorted(nf.document_frequencies([a], "char", n_jobs=1))
    assert (nf.count_matrix([a], vocab, "char", 1) != nf.count_matrix([b], vocab, "char", 1)).nnz == 0


def test_word_block_keeps_alphabetic_tokens_only():
    df = nf.document_frequencies(["revenue grew 25% to $1,200 in 2003"], "word", n_jobs=1)
    assert "revenue" in df and "revenue grew" in df
    assert not any(any(ch.isdigit() for ch in term) for term in df)


def test_tfidf_idf_depends_only_on_the_rows_it_is_fitted_on():
    counts = sp.csr_matrix(np.array([[2, 0, 1], [0, 3, 1], [1, 1, 0], [5, 5, 5]], dtype=np.float32))
    vocabs = {"union": ["a", "b", "c"], "tuning": ["a", "b", "c"], "final": ["a", "b"]}
    splits = pd.read_csv(sa.SPLITS_PATH, keep_default_na=False)
    for col in ("eligible_text", "purge", "in_fit_tuning", "in_fit_final"):
        splits[col] = splits[col].astype(bool)
    keys = sa.fit_rows(splits, "tuning", "text")[["gvkey", "fyear"]].head(3)
    a = nf.TfidfStage(counts, vocabs, "tuning").fit(np.array([0, 1, 2]), keys, splits, "text")
    changed = counts.copy().tolil()
    changed[3, :] = 1000  # row 3 is not a fit row
    b = nf.TfidfStage(changed.tocsr(), vocabs, "tuning").fit(np.array([0, 1, 2]), keys, splits, "text")
    assert np.allclose(a.tfidf.idf_, b.tfidf.idf_)
    assert nf.TfidfStage(counts, vocabs, "final").terms == ["a", "b"]
    validation = sa.eval_rows(splits, "validation", "text")[["gvkey", "fyear"]].head(3)
    with pytest.raises(sa.LeakageError):
        nf.TfidfStage(counts, vocabs, "tuning").fit(np.array([0, 1, 2]), validation, splits, "text")
    with pytest.raises(RuntimeError):
        nf.TfidfStage(counts, vocabs, "tuning").transform()


def test_scalar_features_have_the_documented_values():
    text = "We may not recover the amount. There is no assurance of growth. Sales did not fall."
    f = nf.scalar_features(text)
    words = 16  # We may not recover the amount / There is no assurance of growth / Sales did not fall
    assert f["log_words"] == pytest.approx(np.log(words))
    assert f["negation_ratio"] == pytest.approx(3 / words)  # not, no, not
    assert f["hedge_ratio"] == pytest.approx((1 + 1) / words)  # may, "no assurance"
    assert f["fog"] > 0


def test_previous_year_similarity_aligns_by_firm_and_fiscal_year():
    x = sp.csr_matrix(np.array([[1, 0], [1, 0], [0, 1], [1, 0]], dtype=float))
    sim = nf.previous_year_similarity(x, np.array([1, 1, 1, 2]), np.array([2000, 2001, 2003, 2001]))
    assert sim[0] != sim[0]  # no prior year: NaN
    assert sim[1] == pytest.approx(1.0)
    assert sim[2] != sim[2]  # 2003 follows a gap, never skips back to 2001
    assert sim[3] != sim[3]  # another firm's rows are never used


# ---------------------------------------------------------------- pipeline on a small real slice


@pytest.fixture(scope="module")
def mini():
    return nb.prepare_text(limit=40)


def _texts_hash(frame):
    return hashlib.sha256("".join(frame.text).encode()).hexdigest()


def test_mini_rows_keep_the_frozen_flags(mini):
    data, splits, _ = mini
    assert data.eligible_text.all() and not data.duplicated(["gvkey", "fyear"]).any()
    assert int(data[data.split == "test"].label.sum()) == 145  # every test positive is present
    assert data.text.str.len().min() >= 1000


def test_vocabularies_ignore_validation_test_and_late_documents_for_tuning_and_test_for_final(mini, tmp_path):
    data, splits, _ = mini
    nb.build_counts(data, splits, tmp_path / "a", n_jobs=1)
    changed = data.copy()
    held_out = changed.split.isin(["test", "late", sa.EXCLUDED])
    changed.loc[held_out, "text"] = "perturbed held out text about nothing relevant " * 200
    nb.build_counts(changed, splits, tmp_path / "b", n_jobs=1)
    for block in nf.BLOCKS:
        a = json.loads((tmp_path / "a" / f"{block}_vocab.json").read_text())
        b = json.loads((tmp_path / "b" / f"{block}_vocab.json").read_text())
        assert a == b


def test_counts_cache_is_rejected_when_the_rows_change(mini, tmp_path):
    data, splits, _ = mini
    nb.build_counts(data, splits, tmp_path, n_jobs=1)
    nb.load_counts(data, tmp_path)
    with pytest.raises(RuntimeError, match="rebuild"):
        nb.load_counts(data.iloc[1:].reset_index(drop=True), tmp_path)


def test_tune_and_final_run_end_to_end_without_touching_test_or_the_real_ledger(mini, tmp_path):
    data, splits, pins = mini
    ledger_before = ev.LEDGER_PATH.read_bytes() if ev.LEDGER_PATH.exists() else None
    root, out = tmp_path / "nlp", tmp_path / "results"
    nb.build_counts(data, splits, root, n_jobs=1)
    result = nb.tune(out_dir=out, root=root, data=data, splits=splits, pins=pins,
                     grid={"C": [1], "class_weight": ["balanced"]}, variants=["word", "char", "word+char"])
    assert result["selection"]["chosen"]["variant"] in nb.VARIANTS
    assert result["fit_set"]["stage"] == "tuning" and result["validation"]["positives"] == 119
    throwaway = sa.EvaluationLedger(tmp_path / "ledger.jsonl")
    final = nb.final(out_dir=out, root=root, data=data, splits=splits, pins=pins, score_splits=("validation",), ledger=throwaway)
    assert list(final["splits"]) == ["validation"]
    preds = pd.read_csv(out / "baseline2_text_predictions.csv.gz")
    assert set(preds.split) == {"validation"}
    assert (ev.LEDGER_PATH.read_bytes() if ev.LEDGER_PATH.exists() else None) == ledger_before
    tampered = json.loads(nb.tuning_path(out).read_text())
    tampered["code_sha256"]["nlp_features.py"] = "0" * 64
    nb.tuning_path(out).write_text(json.dumps(tampered))
    with pytest.raises(RuntimeError, match="code changed"):
        nb.final(out_dir=out, root=root, data=data, splits=splits, pins=pins, score_splits=("validation",), ledger=throwaway)


def test_tune_never_reads_test_or_late_rows(mini, tmp_path):
    data, splits, pins = mini
    root, out = tmp_path / "nlp", tmp_path / "results"
    nb.build_counts(data, splits, root, n_jobs=1)
    hidden = data.copy()
    hidden.loc[hidden.split.isin(["test", "late"]), "label"] = 1  # flipping held-out labels must change nothing
    a = nb.tune(out_dir=out, root=root, data=data, splits=splits, pins=pins,
                grid={"C": [1], "class_weight": [None]}, variants=["word"])
    b = nb.tune(out_dir=out, root=root, data=hidden, splits=splits, pins=pins,
                grid={"C": [1], "class_weight": [None]}, variants=["word"])
    assert a["grid_results"] == b["grid_results"] and a["validation_metrics"] == b["validation_metrics"]
