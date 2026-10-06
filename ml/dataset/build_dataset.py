"""Per-firm-year text-eligibility flags, attrition tables, quality checks and the dataset manifest.

The text population is defined operationally: a firm-year is text_eligible when it has a T2
candidate CIK (cik_eligible), EDGAR-CORPUS holds a 10-K for one of those CIKs mapped to that
fiscal year (filing_found), and its Item 7 has at least MIN_MDNA_CHARS characters (mda_usable).
No firm is labelled domestic or foreign; a foreign issuer without a qualifying 10-K simply fails
filing_found. The financial rows are never modified: text_eligible is a flag, the text dataset is
a filtered view of firm_year_flags.csv.gz.

Corpus `year` is the calendar year of the period end, and Compustat `fyear` is that year minus 1
for Jan-May year-ends (verified in coverage_report.py); filings with no detectable year-end are
mapped to the corpus year.

Run `python build_dataset.py` for a draft written to ml/data/processed/, or add --freeze to write
the immutable manifest to ml/dataset/manifests/ (refuses to overwrite an existing version).
"""

import argparse
import gzip
import hashlib
import json
import re
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from common import EDGAR_TEXT, ELIGIBLE, FARR_CSV, FIRST_FYEAR, PROCESSED, RAW_AAER, ROOT

MIN_MDNA_CHARS = 1000
RULES = {"T1": ("exact",), "T2": ("exact", "near1y"), "T3": ("exact", "near1y", "near2y")}
PRIMARY = "T2"
LAST_FYEAR = 2014
MANIFESTS = Path(__file__).parent / "manifests"
EDGAR_CORPUS_REVISION = "7e90f0f342569b35213445f809cfaf3b91f9964f"  # HF dataset sha when streamed
AAER_TEXT = re.compile(r"accounting\s+and\s+auditing\s+enforcement\s+release|\bAAER\b", re.I)
TEXT_FIELDS = ("section_1A", "section_6", "section_7", "section_7A")
STAGES = ["financial_rows", f"fy{FIRST_FYEAR}_plus", "cik_eligible", "filing_found", "text_eligible"]


def filing_index() -> tuple[pd.DataFrame, dict[str, int]]:
    """One row per (cik, fiscal year): the filing with the longest Item 7, plus duplicate stats."""
    rows = []
    for path in sorted(EDGAR_TEXT.glob("*.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                month, fye_year, year = r.get("fye_month"), r.get("fye_year"), int(r["year"])
                text = " ".join(r.get(c) or "" for c in TEXT_FIELDS)
                rows.append(
                    (
                        int(r["cik"]),
                        year,
                        year - 1 if month is not None and month <= 5 else year,
                        r["filename"],
                        len(r.get("section_7") or ""),
                        month is None,
                        fye_year is not None and fye_year > year,
                        bool(AAER_TEXT.search(text)),
                    )
                )
    df = pd.DataFrame(
        rows,
        columns=["cik", "corpus_year", "fyear", "filename", "len7", "fye_unknown", "later_period",
                 "mentions_aaer"],
    )
    stats = {"corpus_rows": len(df), "unique_filenames": int(df.filename.nunique())}
    out = df.sort_values("len7", ascending=False).drop_duplicates(["cik", "fyear"])
    stats["duplicate_cik_fyear_rows_dropped"] = len(df) - len(out)
    return out, stats


def flag_firm_years(
    main: pd.DataFrame, eligible: pd.DataFrame, filings: pd.DataFrame, tiers: tuple[str, ...]
) -> pd.DataFrame:
    cand = eligible[eligible.tier.isin(tiers)]
    m = cand.merge(filings, on=["cik", "fyear"], how="left")
    m["found"] = m.filename.notna()
    m["usable"] = m.len7 >= MIN_MDNA_CHARS
    key = ["gvkey", "fyear"]
    best = m.sort_values(
        [*key, "usable", "found", "gap_days", "len7"],
        ascending=[True, True, False, False, True, False],
    ).drop_duplicates(key)
    per_year = best[
        [*key, "cik", "filename", "len7", "found", "usable", "later_period", "mentions_aaer",
         "fye_unknown"]
    ].rename(columns={"found": "filing_found", "usable": "mda_usable"})
    counts = pd.concat(
        [
            m.groupby(key).cik.nunique().rename("n_candidate_ciks"),
            m[m.found].groupby(key).filename.nunique().rename("n_filings"),
            m[m.usable].groupby(key).cik.nunique().rename("n_usable_ciks"),
        ],
        axis=1,
    ).reset_index()
    out = main.merge(per_year, on=key, how="left").merge(counts, on=key, how="left")
    out["cik_eligible"] = out.cik.notna()
    for col in ("filing_found", "mda_usable"):
        out[col] = out[col].fillna(False).astype(bool)
    for col in ("n_candidate_ciks", "n_filings", "n_usable_ciks"):
        out[col] = out[col].fillna(0).astype(int)
    out["text_eligible"] = out.cik_eligible & out.filing_found & out.mda_usable
    return out


def stage_frames(raw: pd.DataFrame, flags: pd.DataFrame) -> dict[str, pd.DataFrame]:
    return {
        STAGES[0]: raw,
        STAGES[1]: flags,
        STAGES[2]: flags[flags.cik_eligible],
        STAGES[3]: flags[flags.cik_eligible & flags.filing_found],
        STAGES[4]: flags[flags.text_eligible],
    }


def attrition(rule: str, raw: pd.DataFrame, flags: pd.DataFrame) -> pd.DataFrame:
    rows, prev = [], None
    for name, s in stage_frames(raw, flags).items():
        pos = int(s.misstate.sum())
        neg = len(s) - pos
        keep = (lambda a, b: round(100 * a / b, 1) if b else None)
        rows.append(
            (rule, name, len(s), pos, neg, round(100 * pos / len(s), 2),
             keep(len(s), prev[0]) if prev else None,
             keep(pos, prev[1]) if prev else None,
             keep(neg, prev[2]) if prev else None)
        )
        prev = (len(s), pos, neg)
    return pd.DataFrame(
        rows,
        columns=["rule", "stage", "rows", "positives", "negatives", "pos_rate_pct",
                 "kept_rows_pct", "kept_pos_pct", "kept_neg_pct"],
    )


def by_year(flags: pd.DataFrame) -> pd.DataFrame:
    frames = stage_frames(flags, flags)
    parts = []
    for name in STAGES[1:]:
        g = frames[name].groupby("fyear").misstate.agg(positives="sum", rows="size")
        g["negatives"] = g.rows - g.positives
        g.columns = pd.MultiIndex.from_product([[name], g.columns])
        parts.append(g)
    return pd.concat(parts, axis=1).fillna(0).astype(int)


def quality_checks(raw: pd.DataFrame, flags: pd.DataFrame, index_stats: dict[str, int],
                   filings: pd.DataFrame, eligible: pd.DataFrame) -> dict:
    found = flags[flags.cik_eligible & flags.filing_found]
    text = flags[flags.text_eligible]

    def split(s: pd.DataFrame) -> dict[str, int]:
        return {"positive": int(s.misstate.sum()), "negative": int((s.misstate == 0).sum())}

    return {
        "duplicate_gvkey_fyear_in_raw": int(raw.duplicated(["gvkey", "fyear"]).sum()),
        "duplicate_gvkey_fyear_in_flags": int(flags.duplicated(["gvkey", "fyear"]).sum()),
        "duplicate_cik_fyear_corpus_rows_dropped": index_stats["duplicate_cik_fyear_rows_dropped"],
        "candidate_table_firm_years_with_multiple_ciks": int(
            eligible[eligible.tier.isin(RULES[PRIMARY])].groupby(["gvkey", "fyear"]).cik.nunique().gt(1).sum()
        ),
        "firm_years_with_filings_under_multiple_ciks": split(flags[flags.n_filings > 1]),
        "text_eligible_with_usable_filings_under_multiple_ciks": split(text[text.n_usable_ciks > 1]),
        "invalid_fiscal_years_in_raw": int((~raw.fyear.between(1990, LAST_FYEAR)).sum() + raw.fyear.isna().sum()),
        "corpus_filings_outside_expected_years": int((~filings.corpus_year.between(FIRST_FYEAR, LAST_FYEAR + 1)).sum()),
        "filings_found_but_mdna_shorter_than_min": split(found[~found.mda_usable]),
        "text_eligible_with_unknown_year_end_alignment": split(text[text.fye_unknown.fillna(False)]),
        "text_eligible_document_covers_later_period_than_corpus_year": split(text[text.later_period.fillna(False)]),
        "text_eligible_text_mentions_AAER": split(text[text.mentions_aaer.fillna(False)]),
    }


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def git_info() -> dict[str, str | bool | None]:
    git = shutil.which("git")
    head = (ROOT / ".git" / "HEAD").read_text().strip()
    ref = ROOT / ".git" / head.removeprefix("ref: ")
    commit = ref.read_text().strip() if head.startswith("ref: ") and ref.exists() else head
    dirty = None
    if git:
        out = subprocess.run(  # noqa: S603
            [git, "status", "--porcelain", "--", "ml"], cwd=ROOT, capture_output=True, text=True, check=False
        )
        dirty = bool(out.stdout.strip())
    return {"commit": commit, "ml_tree_dirty": dirty, "git_cli_available": git is not None}


def manifest(version: str, attr: pd.DataFrame, years: pd.DataFrame, checks: dict) -> dict:
    sources = [*RAW_AAER.glob("jarfraud/*"), *RAW_AAER.glob("farr/*")]
    corpus = sorted(EDGAR_TEXT.glob("*.jsonl.gz"))
    code = sorted(Path(__file__).parent.glob("*.py"))
    primary = attr[attr.rule == PRIMARY].set_index("stage")
    return {
        "dataset_version": version,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "git": git_info(),
        "code_sha256": {p.name: sha256(p) for p in code},
        "sources": {
            "financials_and_labels": "JarFraud/FraudDetection (Bao et al. 2020)",
            "gvkey_cik_link": "iangow/farr gvkey_ciks (MIT)",
            "text": "eloukas/edgar-corpus, Item 6/7/7A (+1A when present)",
            "edgar_corpus_revision": EDGAR_CORPUS_REVISION,
            "raw_files": {str(p.relative_to(RAW_AAER)): {"bytes": p.stat().st_size, "sha256": sha256(p)}
                          for p in sources},
        },
        "matching_rule": {
            "primary": PRIMARY,
            "tiers": {k: list(v) for k, v in RULES.items()},
            "exact": "link window covers the fiscal year-end",
            "near1y": "nearest link window within 365 days of the fiscal year-end",
            "fiscal_year_end_proxy": "Dec 31 of Compustat fyear",
            "aaer_only_cik_rescue": False,
            "fiscal_year_alignment": "corpus year minus 1 when the detected year-end month is Jan-May",
        },
        "eligibility_rule": {
            "text_eligible": f"cik_eligible AND filing_found AND len(section_7) >= {MIN_MDNA_CHARS}",
            "window": f"FY{FIRST_FYEAR}-FY{LAST_FYEAR}",
            "financial_rows_modified": False,
        },
        "counts": {
            stage: {
                "rows": int(r.rows), "positives": int(r.positives), "negatives": int(r.negatives),
                "positive_rate_pct": float(r.pos_rate_pct),
            }
            for stage, r in primary.iterrows()
        },
        "sensitivity_text_eligible": {
            rule: {"rows": int(g.iloc[-1].rows), "positives": int(g.iloc[-1].positives)}
            for rule, g in attr.groupby("rule")
        },
        "text_coverage_of_cik_eligible": {
            "positive_pct": round(100 * primary.loc["text_eligible", "positives"] / primary.loc["cik_eligible", "positives"], 1),
            "negative_pct": round(100 * primary.loc["text_eligible", "negatives"] / primary.loc["cik_eligible", "negatives"], 1),
        },
        "text_eligible_positives_by_fyear": {
            int(y): int(v) for y, v in years[("text_eligible", "positives")].items()
        },
        "quality_checks": checks,
        "edgar_text_files": {
            "count": len(corpus),
            "bytes": sum(p.stat().st_size for p in corpus),
            "sha256": {p.name: sha256(p) for p in corpus},
        },
        "unresolved_issues": [
            "Single labelling universe: Bao/Dechow AAER labels only; no independent label source.",
            "AAER labels are right-censored: median enforcement lag is 4.7 years and labels end 2018-12-10, so FY2012+ positives are undercounted.",
            "Training labels are not all public at prediction time (37-96% depending on the test year); the split policy is undecided.",
            "No filing dates in the corpus: data_cutoff cannot be enforced until EDGAR index dates are added.",
            "Text coverage is size-selective: small firms (10-KSB era) and foreign filers (20-F) are mostly absent; MD&A incorporated by reference (Exhibit 13) appears as a stub.",
            "Fiscal year-end is proxied as Dec 31 for link matching, and about 10% of filings have no detectable year-end (mapped to the corpus year).",
            "Positive rate in the text set is higher than in the financial set, so PR-AUC is not comparable across the two.",
            "Early-year yield is low: FY1994-1998 keeps about half of the positives (CIK links start 1993-08, many 1990s filings incorporate MD&A by reference).",
            "Stub Item 7 (under 1,000 chars) removes about 16% of found positives and 14% of found negatives; most positive stubs refer to the annual report or Exhibit 13. Not recovered.",
            "The later-period text check is noisy: flagged filings are mostly forward-looking statements inside the same filing, not leakage. Real cutoff enforcement needs filing dates.",
            "Firm-years with usable filings under more than one candidate CIK are resolved by smallest link gap then longest Item 7, not verified against the SEC.",
            "Train/validation/test years are not frozen.",
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--freeze", metavar="VERSION", help="write ml/dataset/manifests/<VERSION>.json")
    args = parser.parse_args()

    raw = pd.read_csv(
        RAW_AAER / "jarfraud" / "data_FraudDetection_JAR2020.csv", usecols=["fyear", "gvkey", "misstate"]
    )
    main = raw[raw.fyear >= FIRST_FYEAR]
    eligible = pd.read_csv(ELIGIBLE)
    filings, index_stats = filing_index()
    print(f"{index_stats['corpus_rows']} corpus rows, {len(filings)} unique (cik, fiscal year)")

    tables = []
    for rule, tiers in RULES.items():
        flags = flag_firm_years(main, eligible, filings, tiers)
        tables.append(attrition(rule, raw, flags))
        if rule == PRIMARY:
            primary_flags = flags
    attr = pd.concat(tables)
    years = by_year(primary_flags)
    checks = quality_checks(raw, primary_flags, index_stats, filings, eligible)

    PROCESSED.mkdir(parents=True, exist_ok=True)
    keep = ["gvkey", "fyear", "misstate", "cik", "filename", "len7", "n_candidate_ciks", "n_filings",
            "n_usable_ciks", "cik_eligible", "filing_found", "mda_usable", "text_eligible"]
    primary_flags[keep].to_csv(PROCESSED / "firm_year_flags.csv.gz", index=False)
    attr.to_csv(PROCESSED / "attrition.csv", index=False)
    years.to_csv(PROCESSED / "attrition_by_year.csv")

    pd.set_option("display.width", 200)
    print("\n" + attr.to_string(index=False))
    print("\npositives by fiscal year (stage -> positives):")
    print(years.xs("positives", axis=1, level=1).T.to_string())
    print("\nquality checks:\n" + json.dumps(checks, indent=2))

    if args.freeze:
        MANIFESTS.mkdir(exist_ok=True)
        target = MANIFESTS / f"{args.freeze}.json"
        if target.exists():
            raise SystemExit(f"{target} already exists; dataset versions are immutable")
        target.write_text(json.dumps(manifest(args.freeze, attr, years, checks), indent=2) + "\n")
        print(f"wrote {target}")
