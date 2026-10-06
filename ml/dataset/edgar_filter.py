"""Stream EDGAR-CORPUS and keep only filings whose CIK is a candidate in the eligibility table.

Nothing is stored raw: each split file is read line by line (from Hugging Face, or from a local
copy with --local) and only eligible rows, with a few sections, are written to
ml/data/processed/edgar_text/{year}_{split}.jsonl.gz. Output files are written atomically and a
finished file is skipped on rerun, so an interrupted run resumes at the first missing split.

The corpus `year` is the fiscal-period year, not the filing year. The year-end month found in the
text is stored so the fiscal-year alignment can be resolved downstream.
"""

import argparse
import gzip
import json
import re
import time
import urllib.request
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd
from common import EDGAR_TEXT, ELIGIBLE

HF_URL = "https://huggingface.co/datasets/eloukas/edgar-corpus/resolve/main/{year}/{split}.jsonl"
SPLITS = ("train", "validate", "test")
KEEP = ("filename", "cik", "year", "section_1A", "section_6", "section_7", "section_7A")
SCAN = ("section_6", "section_7", "section_8")
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
FYE = re.compile(
    r"(?:fiscal\s+)?years?\s+ended\s*:?\s*(" + "|".join(MONTHS) + r")[a-z]*\.?\s+\d{1,2},?\s+(\d{4})",
    re.I,
)
RETRIES = 3


def detect_year_end(row: dict) -> tuple[int | None, int | None]:
    """Month and year of the most recent 'year ended <date>' phrase in the financial sections."""
    text = " ".join(str(row.get(c) or "") for c in SCAN)[:200_000]
    found = [(int(m.group(2)), m.group(1).lower()[:3]) for m in FYE.finditer(text)]
    found = [(y, m) for y, m in found if 1990 <= y <= 2030]
    if not found:
        return None, None
    year = max(y for y, _ in found)
    months = [m for y, m in found if y == year]
    return MONTHS.index(max(set(months), key=months.count)) + 1, year


def open_lines(year: int, split: str, local: Path | None) -> Iterator[bytes]:
    if local is not None:
        with open(local / str(year) / f"{split}.jsonl", "rb") as f:
            yield from f
        return
    request = urllib.request.Request(
        HF_URL.format(year=year, split=split), headers={"User-Agent": "veritas-research"}
    )
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310
        yield from response


def eligible_ciks(year: int) -> set[int]:
    table = pd.read_csv(ELIGIBLE, usecols=["fyear", "cik"])
    return set(table[table.fyear.isin([year - 1, year])].cik)


def filter_split(year: int, split: str, ciks: set[int], local: Path | None) -> dict[str, int]:
    final = EDGAR_TEXT / f"{year}_{split}.jsonl.gz"
    partial = final.with_suffix(".tmp")
    seen = kept = 0
    with gzip.open(partial, "wt", encoding="utf-8") as out:
        for raw in open_lines(year, split, local):
            seen += 1
            row = json.loads(raw)
            try:
                cik = int(row["cik"])
            except (KeyError, ValueError):
                continue
            if cik not in ciks:
                continue
            record = {k: row.get(k) for k in KEEP}
            record["fye_month"], record["fye_year"] = detect_year_end(row)
            out.write(json.dumps(record) + "\n")
            kept += 1
    partial.replace(final)
    return {"seen": seen, "kept": kept}


def run(year: int, local: Path | None, force: bool) -> None:
    EDGAR_TEXT.mkdir(parents=True, exist_ok=True)
    ciks = eligible_ciks(year)
    print(f"{year}: {len(ciks)} candidate CIKs", flush=True)
    for split in SPLITS:
        final = EDGAR_TEXT / f"{year}_{split}.jsonl.gz"
        if final.exists() and not force:
            print(f"{year} {split}: already done, skipping", flush=True)
            continue
        for attempt in range(1, RETRIES + 1):
            started = time.time()
            try:
                stats = filter_split(year, split, ciks, local)
                print(f"{year} {split}: {stats} in {time.time() - started:.0f}s", flush=True)
                break
            except OSError as exc:
                print(f"{year} {split}: attempt {attempt} failed ({exc})", flush=True)
                if attempt == RETRIES:
                    raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--years", type=int, nargs="+", required=True)
    parser.add_argument("--workers", type=int, default=1, help="corpus years to stream in parallel")
    parser.add_argument("--local", type=Path, help="read {local}/{year}/{split}.jsonl instead of HF")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if args.workers == 1:
        for year in args.years:
            run(year, args.local, args.force)
    else:
        with ProcessPoolExecutor(args.workers) as pool:
            for future in [pool.submit(run, y, args.local, args.force) for y in args.years]:
                future.result()
