"""Build ml/data/processed/demo/profiles.json: multi-year profiles of the real example companies.

Needs make_real_companies.py to have run (it fixes which companies appear) and the persisted model.
For every dataset fiscal year of those companies it keeps a few reported figures and, only where allowed,
the model's ranks (see profiles.year_status): years used to fit the model are marked in-sample, years
never used are marked unused, and research test years (FY2004-2011) are NOT scored. No label is read.
The output stays out of Git because it is derived from third-party data.

    python make_profiles.py
"""

import gzip
import json
import re
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import profiles  # noqa: E402
import serving_model  # noqa: E402  (also puts the research code on the path)
from make_real_companies import CANDIDATES, ff  # noqa: E402
from common import PROCESSED  # noqa: E402
from split_assignment import SPLITS_PATH  # noqa: E402

MODEL = PROCESSED / "models" / "veritas_fusion_v1.joblib"
REAL = PROCESSED / "demo" / "real_companies.json"
OUT = PROCESSED / "demo" / "profiles.json"


def read_texts(filenames: set[str]) -> dict[str, str]:
    texts = {}
    with gzip.open(PROCESSED / "mdna_item7.jsonl.gz", "rt", encoding="utf-8") as f:
        for line in f:
            if not any(fn in line[:80] for fn in filenames):
                continue
            rec = json.loads(line)
            if rec["filename"] in filenames:
                texts[rec["filename"]] = rec["text"]
    return texts


def main() -> None:
    real = json.loads(REAL.read_text(encoding="utf-8"))["companies"]
    model = joblib.load(MODEL)
    sha = json.loads(MODEL.with_suffix(".json").read_text(encoding="utf-8"))["artifact_sha256"]
    keywords = {name: kw for name, _cik, kw, _tag in CANDIDATES}
    # only these columns: the label and event columns are never loaded
    splits = pd.read_csv(SPLITS_PATH, keep_default_na=False, usecols=["gvkey", "fyear", "split", "eligible_text", "in_fit_final"])
    for col in ("eligible_text", "in_fit_final"):
        splits[col] = splits[col].astype(str) == "True"
    splits = splits.set_index(["gvkey", "fyear"])
    flags = pd.read_csv(PROCESSED / "firm_year_flags.csv.gz", usecols=["gvkey", "fyear", "cik", "filename"]).set_index(["gvkey", "fyear"])
    panel = ff.load_panel().set_index(["gvkey", "fyear"]).sort_index()

    plan = {}  # (gvkey, fyear) -> (status, filename)
    for company in real:
        gvkey = company["filing"]["gvkey"]
        for fyear in panel.loc[gvkey].index:
            key = (gvkey, int(fyear))
            if key not in splits.index:
                continue
            row = splits.loc[key]
            status = profiles.year_status(row["split"], bool(row["in_fit_final"]), bool(row["eligible_text"]))
            filename = flags.filename.get(key)
            plan[key] = (status, filename if isinstance(filename, str) else None)
    texts = read_texts({fn for status, fn in plan.values() if status in profiles.SCORED and fn})

    def items(row):
        return {k: float(row[k]) for k in ff.RAW_ITEMS if pd.notna(row[k]) and np.isfinite(row[k])}

    out = []
    for company in real:
        gvkey, company_cik = company["filing"]["gvkey"], company["filing"]["cik"]
        years = []
        for (g, fyear), (status, filename) in sorted(plan.items()):
            if g != gvkey:
                continue
            row = panel.loc[(g, fyear)]
            values = items(row)
            entry = {"fiscal_year": fyear, "status": status, "filing": None, "score": None,
                     "facts": {name: values.get(item) for item, name in profiles.FACTS}}
            if status in profiles.SCORED:
                text = texts.get(filename)
                filing_cik = None if text is None else int(flags.cik[(g, fyear)])
                # the filer is this company if the filing carries its verified CIK, or the text names it
                if text is None or (filing_cik != company_cik and len(re.findall(keywords[company["name"]], text)) < 3):
                    entry["status"] = "unverified_text"
                elif len(text.strip()) < profiles.MIN_TEXT_CHARS:
                    entry["status"] = "short_text"
                else:
                    previous = items(panel.loc[(g, fyear - 1)]) if (g, fyear - 1) in panel.index else None
                    ratios = {k: float(row[k]) for k in ff.RATIOS if pd.notna(row[k]) and np.isfinite(row[k])}
                    entry["filing"] = {"cik": filing_cik, "filename": filename}
                    try:
                        result = model.predict(values, text.strip(), previous, ratios)
                        entry["score"] = {k: result[k] for k in profiles.SCORE_KEYS}
                    except serving_model.InsufficientInput:
                        entry["status"] = "insufficient_input"
            years.append(entry)
        out.append({"id": company["id"], "name": company["name"], "years": years})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"model_version": model.version, "artifact_sha256": sha, "companies": out}, indent=1), encoding="utf-8")
    counts = pd.Series([y["status"] for c in out for y in c["years"]]).value_counts()
    print(f"wrote {OUT} ({OUT.stat().st_size / 1e3:.0f} kB): {len(out)} companies, {int(counts.sum())} firm-years")
    print(counts.to_string())


if __name__ == "__main__":
    main()
