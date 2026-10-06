"""Build the candidate GVKEY -> CIK table for every Compustat firm-year, applying one rule to both classes.

A firm-year gets a candidate CIK from gvkey_ciks when the link window covers the fiscal year-end
(tier "exact") or lies within 365 / 730 days of it ("near1y" / "near2y"). The AAER-file CIK is
deliberately not used: it only exists for positives and would give that class information the
controls cannot have.

Fiscal year-end is proxied as Dec 31 of the Compustat fyear; true year-ends are not in the data.
Rules reported: T1 = exact, T2 = exact or near1y (pre-specified primary), T3 = up to near2y.
"""

import numpy as np
import pandas as pd
from common import ELIGIBLE, FARR_CSV, FIRST_FYEAR, RAW_AAER

RULES = {"T1": ("exact",), "T2": ("exact", "near1y"), "T3": ("exact", "near1y", "near2y")}


def build() -> pd.DataFrame:
    main = pd.read_csv(
        RAW_AAER / "jarfraud" / "data_FraudDetection_JAR2020.csv",
        usecols=["fyear", "gvkey", "misstate"],
    )
    main = main[main.fyear >= FIRST_FYEAR].copy()
    main["fye"] = pd.to_datetime(main.fyear.astype(str) + "-12-31")

    link = pd.read_csv(FARR_CSV / "gvkey_ciks.csv", parse_dates=["first_date", "last_date"])
    link = link.dropna(subset=["cik"])
    link["cik"] = link.cik.astype(int)

    m = main.merge(link[["gvkey", "cik", "first_date", "last_date"]], on="gvkey")
    inside = (m.first_date <= m.fye) & (m.fye <= m.last_date)
    before = (m.fye - m.last_date).dt.days
    after = (m.first_date - m.fye).dt.days
    m["gap_days"] = np.where(inside, 0, np.where(m.fye < m.first_date, after, before))
    m = m[m.gap_days <= 730]
    m["tier"] = np.select(
        [m.gap_days == 0, m.gap_days <= 365], ["exact", "near1y"], default="near2y"
    )
    out = (
        m.sort_values("gap_days")
        .drop_duplicates(["gvkey", "fyear", "cik"])[
            ["gvkey", "fyear", "misstate", "cik", "gap_days", "tier"]
        ]
        .sort_values(["fyear", "gvkey", "gap_days"])
    )
    return out


def report(eligible: pd.DataFrame, total: pd.DataFrame) -> None:
    base_pos = int(total.misstate.sum())
    print(f"FY>={FIRST_FYEAR}: {len(total)} firm-years, {base_pos} positive")
    for name, tiers in RULES.items():
        kept = eligible[eligible.tier.isin(tiers)].drop_duplicates(["gvkey", "fyear"])
        pos = int(kept.misstate.sum())
        print(
            f"  {name}: {len(kept):>7} firm-years kept, {pos} positive "
            f"({pos / base_pos:.1%} of positives, rate {pos / len(kept):.2%})"
        )


if __name__ == "__main__":
    table = build()
    ELIGIBLE.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(ELIGIBLE, index=False)
    total = pd.read_csv(
        RAW_AAER / "jarfraud" / "data_FraudDetection_JAR2020.csv",
        usecols=["fyear", "gvkey", "misstate"],
    )
    report(table, total[total.fyear >= FIRST_FYEAR])
    print(f"wrote {ELIGIBLE}")
