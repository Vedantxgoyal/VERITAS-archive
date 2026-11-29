"""Build ml/data/processed/demo/real_companies.json: real, well-known public companies for the demo.

Source: the research dataset's text-eligible filings of FY2012-2014. Those rows sit in the frozen split
`excluded_immature`: they were never used to fit, tune or test any model, and no label is read or shown.
For each company the latest available year is used, with its real fundamentals (as supplied in the Bao et
al. public dataset, US$ millions), the previous year's, the 14 supplied ratios, and the MD&A (Item 7) as filed.

Companies are matched by SEC CIK and then VERIFIED against the filing text (the company's name must appear
in its own MD&A), so a wrong ID is dropped rather than shown. The list is a neutral spread of large, familiar
companies across sectors, chosen without looking at any model score. It deliberately omits companies known
for fraud allegations or distress, because a statistical rank next to a real name must not read as an accusation.

The output stays out of Git (ml/data/processed is ignored): it contains third-party data.

    python make_real_companies.py
"""

import gzip
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

MODELING = Path(__file__).resolve().parents[1] / "modeling"
sys.path.insert(0, str(MODELING))
sys.path.insert(0, str(MODELING.parent / "dataset"))
import financial_features as ff  # noqa: E402
from common import PROCESSED  # noqa: E402
from split_assignment import SPLITS_PATH  # noqa: E402

OUT = PROCESSED / "demo" / "real_companies.json"
YEARS = (2014, 2013, 2012)
# name, SEC CIK, text keyword (regex) that must appear in the company's own MD&A, sector tag
CANDIDATES = [
    ("Apple Inc.", 320193, r"Apple", "technology"),
    ("Microsoft Corporation", 789019, r"Microsoft", "technology"),
    ("Intel Corporation", 50863, r"Intel", "semiconductors"),
    ("Cisco Systems", 858877, r"Cisco", "technology"),
    ("Oracle Corporation", 1341439, r"Oracle", "software"),
    ("Exxon Mobil Corporation", 34088, r"Exxon", "energy"),
    ("Chevron Corporation", 93410, r"Chevron", "energy"),
    ("General Electric Company", 40545, r"General Electric|\bGE\b", "industrial conglomerate"),
    ("Caterpillar Inc.", 18230, r"Caterpillar", "machinery"),
    ("The Boeing Company", 12927, r"Boeing", "aerospace"),
    ("3M Company", 66740, r"\b3M\b", "industrial"),
    ("Ford Motor Company", 37996, r"Ford", "automotive"),
    ("Wal-Mart Stores, Inc.", 104169, r"Wal-?Mart", "retail"),
    ("The Home Depot", 354950, r"Home Depot", "retail"),
    ("Target Corporation", 27419, r"Target", "retail"),
    ("The Kroger Co.", 56873, r"Kroger", "grocery retail"),
    ("The Coca-Cola Company", 21344, r"Coca-?Cola", "beverages"),
    ("PepsiCo, Inc.", 77476, r"Pepsi", "beverages and food"),
    ("The Procter & Gamble Company", 80424, r"Procter", "consumer goods"),
    ("Johnson & Johnson", 200406, r"Johnson & Johnson", "healthcare"),
    ("Pfizer Inc.", 78003, r"Pfizer", "pharmaceuticals"),
    ("FedEx Corporation", 1048911, r"FedEx", "logistics"),
    ("The Walt Disney Company", 1001039, r"Disney", "media"),
    ("McDonald's Corporation", 63908, r"McDonald", "restaurants"),
    ("Starbucks Corporation", 829224, r"Starbucks", "restaurants"),
    ("NIKE, Inc.", 320187, r"NIKE", "apparel"),
    ("Amazon.com, Inc.", 1018724, r"Amazon", "e-commerce"),
    ("Netflix, Inc.", 1065280, r"Netflix", "media streaming"),
]


def main() -> None:
    splits = pd.read_csv(SPLITS_PATH, keep_default_na=False)
    for col in ("eligible_text", "in_fit_tuning", "in_fit_final"):
        splits[col] = splits[col].astype(str) == "True"
    elig = pd.read_csv(PROCESSED / "eligible_firm_years.csv.gz", usecols=["gvkey", "fyear", "cik"])
    flags = pd.read_csv(PROCESSED / "firm_year_flags.csv.gz", usecols=["gvkey", "fyear", "filename"])
    pool = splits[(splits.split == "excluded_immature") & splits.eligible_text & splits.fyear.isin(YEARS)]
    assert not pool.in_fit_tuning.any() and not pool.in_fit_final.any(), "pool must contain no fit rows"
    pool = pool[["gvkey", "fyear"]].merge(elig, on=["gvkey", "fyear"]).merge(flags, on=["gvkey", "fyear"])
    panel = ff.load_panel().set_index(["gvkey", "fyear"])

    chosen = {}
    for name, cik, _kw, _tag in CANDIDATES:
        rows = pool[pool.cik == cik].sort_values("fyear", ascending=False)
        for r in rows.itertuples():
            if (r.gvkey, r.fyear) in panel.index and (r.gvkey, r.fyear - 1) in panel.index:
                chosen[cik] = r
                break
    wanted = {r.filename: cik for cik, r in chosen.items()}
    texts = {}
    with gzip.open(PROCESSED / "mdna_item7.jsonl.gz", "rt", encoding="utf-8") as f:
        for line in f:
            if not any(fn in line[:80] for fn in wanted):
                continue
            rec = json.loads(line)
            if rec["filename"] in wanted:
                texts[wanted[rec["filename"]]] = rec["text"]

    out, dropped = [], []
    for name, cik, kw, tag in CANDIDATES:
        r = chosen.get(cik)
        text = texts.get(cik)
        if r is None or text is None:
            dropped.append((name, "no FY2012-2014 text-eligible filing in the dataset"))
            continue
        if len(re.findall(kw, text)) < 3:
            dropped.append((name, "company name not found in the matched filing text (CIK mismatch?)"))
            continue
        cur, prev = panel.loc[(r.gvkey, r.fyear)], panel.loc[(r.gvkey, r.fyear - 1)]
        items = lambda row: {k: round(float(row[k]), 4) for k in ff.RAW_ITEMS if pd.notna(row[k]) and np.isfinite(row[k])}  # noqa: E731
        ratios = {k: round(float(cur[k]), 6) for k in ff.RATIOS if pd.notna(cur[k]) and np.isfinite(cur[k])}
        out.append({
            "id": "real-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"), "name": name, "real": True, "fiscal_year": int(r.fyear),
            "description": f"Real public company, FY{int(r.fyear)} annual report (MD&A as filed). Not used to train, tune or test the models.",
            "tags": ["real filing", f"FY{int(r.fyear)}", tag],
            "filing": {"cik": int(cik), "filename": r.filename, "gvkey": int(r.gvkey), "section": "Item 7 (MD&A), via EDGAR-CORPUS"},
            "financial_features": items(cur), "previous_year_features": items(prev), "supplied_ratios": ratios, "mda_text": text,
        })
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"source": "SEC EDGAR Item 7 text and the Bao et al. public fundamentals dataset (research dataset v1); split excluded_immature",
                               "companies": out}, indent=1), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size / 1e6:.1f} MB): {len(out)} companies")
    for c in out:
        print(f"  {c['name']:34s} FY{c['fiscal_year']}  {len(c['mda_text']):>7,} chars  ratios {len(c['supplied_ratios'])}/14  items {len(c['financial_features'])}/28")
    for n, why in dropped:
        print(f"  dropped {n}: {why}")


if __name__ == "__main__":
    main()
