"""Cache the Item 7 (MD&A) text of every text-eligible firm-year for the NLP models.

Reads the filtered EDGAR-CORPUS files and the frozen flags, writes
ml/data/processed/mdna_item7.jsonl.gz (one {filename, text} per filing, deterministic gzip) and
checks every cached length against the `len7` recorded when dataset_v1 was built. `load_mdna`
returns a frame keyed by (gvkey, fyear) with the text.
"""

import gzip
import io
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dataset"))
from common import EDGAR_TEXT, PROCESSED  # noqa: E402

CACHE = PROCESSED / "mdna_item7.jsonl.gz"
EXPECTED_ROWS = 64749


def build() -> int:
    flags = pd.read_csv(PROCESSED / "firm_year_flags.csv.gz", usecols=["gvkey", "fyear", "text_eligible", "filename", "len7"])
    text = flags[flags.text_eligible]
    want = dict(zip(text.filename, text.len7.astype(int), strict=True)) if text.filename.is_unique else None
    if want is None:  # one filename shared by several firm-years: keep the set of lengths
        want = {}
        for fn, n in zip(text.filename, text.len7.astype(int), strict=True):
            want.setdefault(fn, set()).add(n)
    done: set[str] = set()
    tmp = CACHE.with_suffix(".tmp")
    with open(tmp, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz, io.TextIOWrapper(gz, encoding="utf-8") as out:
        for path in sorted(EDGAR_TEXT.glob("*.jsonl.gz")):
            with gzip.open(path, "rt", encoding="utf-8") as f:
                for line in f:
                    if '"filename": "' not in line:
                        continue
                    r = json.loads(line)
                    fn = r["filename"]
                    if fn not in want or fn in done:
                        continue
                    body = r.get("section_7") or ""
                    expected = want[fn] if isinstance(want[fn], set) else {want[fn]}
                    if len(body) not in expected:
                        continue  # a different version of the same filename; the recorded length decides
                    out.write(json.dumps({"filename": fn, "text": body}) + "\n")
                    done.add(fn)
    tmp.replace(CACHE)
    return len(done)


def load_mdna() -> pd.DataFrame:
    flags = pd.read_csv(PROCESSED / "firm_year_flags.csv.gz", usecols=["gvkey", "fyear", "text_eligible", "filename", "len7"])
    flags = flags[flags.text_eligible]
    with gzip.open(CACHE, "rt", encoding="utf-8") as f:
        texts = {r["filename"]: r["text"] for r in map(json.loads, f)}
    out = flags[["gvkey", "fyear", "filename"]].copy()
    out["text"] = out.filename.map(texts)
    if out.text.isna().any():
        raise RuntimeError(f"{int(out.text.isna().sum())} filings missing from the MD&A cache")
    if not (out.text.str.len().to_numpy() == flags.len7.astype(int).to_numpy()).all():
        raise RuntimeError("cached text lengths differ from the frozen dataset")
    return out.reset_index(drop=True)


if __name__ == "__main__":
    n = build()
    print(f"cached {n} filings -> {CACHE} ({CACHE.stat().st_size / 1e6:.0f} MB)")
    frame = load_mdna()
    assert len(frame) == EXPECTED_ROWS, len(frame)
    print(f"verified {len(frame)} rows; text length median {int(frame.text.str.len().median())} chars, "
          f"total {frame.text.str.len().sum() / 1e9:.2f}G chars")
