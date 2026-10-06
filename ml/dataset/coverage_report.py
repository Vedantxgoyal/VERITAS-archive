"""Measure eligible firm-year -> EDGAR 10-K -> MD&A coverage, and verify the fiscal-year alignment.

Needs the filtered corpus years written by edgar_filter.py. Coverage is reported for the fiscal
year equal to the first --years value; Jan-May year-end filers for that fiscal year live in the
next corpus year, so pass both (e.g. --years 2004 2005).

Alignment rule under test: corpus `year` is the calendar year of the period end, and Compustat
`fyear` is that year minus 1 when the fiscal year ends Jan-May. The check looks for the Compustat
sales figure of fyear-1 / fyear / fyear+1 in the filing text. A filing can contain its own and the
previous year's figure but never a future one, so the future-year hit rate should be near zero.
"""

import argparse
import gzip
import json

import pandas as pd
from common import EDGAR_TEXT, ELIGIBLE, RAW_AAER

MIN_MDNA_CHARS = 1000
RULES = {"T1": ("exact",), "T2": ("exact", "near1y"), "T3": ("exact", "near1y", "near2y")}


def load_filings(years: list[int]) -> pd.DataFrame:
    rows = []
    for year in years:
        for path in sorted(EDGAR_TEXT.glob(f"{year}_*.jsonl.gz")):
            with gzip.open(path, "rt", encoding="utf-8") as f:
                rows.extend(json.loads(line) for line in f)
    df = pd.DataFrame(rows)
    df["cik"] = df.cik.astype(int)
    df["year"] = df.year.astype(int)
    df["len7"] = df.section_7.fillna("").str.len()
    df["fyear_rule"] = df.year - df.fye_month.le(5).fillna(False).astype(int)
    df["fye_class"] = pd.cut(
        df.fye_month.fillna(0), [-1, 0, 5, 12], labels=["unknown", "Jan-May", "Jun-Dec"]
    )
    return df.drop_duplicates(["cik", "year"])


def sales_tokens(sale: float) -> list[str]:
    tokens = []
    if sale >= 1000:
        tokens += [f"{round(sale):,}", f"{sale:,.1f}"]
    tokens.append(f"{round(sale * 1000):,}")
    return [t for t in tokens if len(t) >= 5]


def alignment_check(filings: pd.DataFrame, eligible: pd.DataFrame, years: list[int]) -> None:
    main = pd.read_csv(
        RAW_AAER / "jarfraud" / "data_FraudDetection_JAR2020.csv", usecols=["fyear", "gvkey", "sale"]
    )
    sale = main.set_index(["gvkey", "fyear"]).sale
    gv = eligible[eligible.tier == "exact"].drop_duplicates("cik").set_index("cik").gvkey
    rows = []
    for r in filings[filings.year.isin(years)].itertuples():
        gvkey = gv.get(r.cik)
        if gvkey is None:
            continue
        text = f"{r.section_7 or ''} {r.section_6 or ''}"[:400_000]
        hit = {}
        for offset in (-1, 0, 1):
            value = sale.get((gvkey, r.year + offset))
            if pd.isna(value) or value <= 0:
                hit[offset] = None
            else:
                hit[offset] = any(t in text for t in sales_tokens(float(value)))
        if all(v is not None for v in hit.values()):
            rows.append((r.fye_class, hit[-1], hit[0], hit[1]))
    t = pd.DataFrame(rows, columns=["fye_class", "fy_minus1", "fy_same", "fy_plus1"])
    print("\n== alignment check: share of filings whose text contains the Compustat sales figure")
    print("   (rows = year-end class, columns = Compustat fyear relative to corpus year)")
    summary = t.groupby("fye_class", observed=True).agg(
        n=("fy_same", "size"), fy_minus1=("fy_minus1", "mean"), fy_same=("fy_same", "mean"),
        fy_plus1=("fy_plus1", "mean"),
    )
    print(summary.round(2).to_string())


def coverage(filings: pd.DataFrame, eligible: pd.DataFrame, target: int) -> None:
    link = filings[["cik", "fyear_rule", "len7"]].rename(columns={"fyear_rule": "fyear"})
    joined = eligible.merge(link, on=["cik", "fyear"], how="left", indicator=True)
    joined["has_filing"] = joined._merge == "both"
    joined["has_mdna"] = joined.has_filing & (joined.len7 >= MIN_MDNA_CHARS)
    print(f"\n== coverage for fiscal year {target} (eligible firm-years -> filing -> MD&A >= {MIN_MDNA_CHARS} chars)")
    print(f"{'rule':5s} {'class':9s} {'eligible':>9s} {'filing':>8s} {'%':>6s} {'MD&A':>7s} {'%':>6s}")
    for name, tiers in RULES.items():
        sub = joined[(joined.fyear == target) & joined.tier.isin(tiers)]
        per_fy = sub.groupby(["gvkey", "misstate"]).agg(
            filing=("has_filing", "any"), mdna=("has_mdna", "any")
        ).reset_index()
        for label, flag in (("positive", 1), ("negative", 0)):
            s = per_fy[per_fy.misstate == flag]
            print(
                f"{name:5s} {label:9s} {len(s):9d} {int(s.filing.sum()):8d} {s.filing.mean():6.1%} "
                f"{int(s.mdna.sum()):7d} {s.mdna.mean():6.1%}"
            )
    multi = joined[(joined.fyear == target) & joined.has_filing].groupby("gvkey").cik.nunique()
    print(f"\nfirm-years with filings under >1 candidate CIK (needs resolution): {int((multi > 1).sum())}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--years", type=int, nargs="+", required=True)
    args = parser.parse_args()
    filings = load_filings(args.years)
    eligible = pd.read_csv(ELIGIBLE)
    print(f"{len(filings)} filings loaded for corpus years {args.years}")
    print("year-end class:", filings.fye_class.value_counts().to_dict())
    alignment_check(filings, eligible, args.years)
    coverage(filings, eligible, args.years[0])
