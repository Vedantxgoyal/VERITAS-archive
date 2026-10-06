"""Numbers behind EXPERIMENT_PROTOCOL.md. Read-only on the frozen dataset_v1 artifacts.

Produces: split candidates (rows/positives per period), label availability under a provable
prediction cutoff, label maturity per fiscal year, AAER events and firms that span periods, and
exposure to duplicate filing versions. Output: printed tables and
ml/data/processed/protocol_analysis.json.

Cutoffs. The corpus has no filing dates, so none are invented. A 10-K for Compustat fiscal year T
covers a year ending on or after June 1 of T, so it cannot have been filed before that date;
T-06-01 is therefore a provable lower bound on the prediction date of any FY T filing.
"""

import gzip
import json

import numpy as np
import pandas as pd
from common import EDGAR_TEXT, FARR_CSV, FIRST_FYEAR, PROCESSED, RAW_AAER

LABEL_END = pd.Timestamp("2018-12-31")  # Bao et al. README: AAERs hand-collected to 2018-12-31
LOWEST_DATED_AAER = 1190  # first AAER number with a date in farr aaer_dates (1999-10-18)
PRE_DATES = pd.Timestamp("1999-10-17")
SPLITS = {
    "S1": {"train": (1994, 2001), "val": (2002, 2003), "test": (2004, 2008), "late": (2009, 2011)},
    "S2": {"train": (1994, 2000), "val": (2001, 2002), "test": (2004, 2008), "late": (2009, 2011)},
    "S3": {"train": (1994, 2001), "val": (2002, 2003), "test": (2004, 2011), "late": None},
    "S4": {"train": (1997, 2001), "val": (2002, 2003), "test": (2004, 2008), "late": (2009, 2011)},
    "S5": {"train": (1994, 1999), "val": (2000, 2001), "test": (2004, 2008), "late": (2009, 2011)},
}
PRIMARY_SPLIT = "S1"


def period_of(fyear: pd.Series, spec: dict) -> pd.Series:
    out = pd.Series("none", index=fyear.index)
    for name, years in spec.items():
        if years:
            out[fyear.between(*years)] = name
    return out


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    flags = pd.read_csv(PROCESSED / "firm_year_flags.csv.gz")
    raw = pd.read_csv(
        RAW_AAER / "jarfraud" / "data_FraudDetection_JAR2020.csv",
        usecols=["fyear", "gvkey", "misstate", "p_aaer"],
    )
    dates = pd.read_csv(FARR_CSV / "aaer_dates.csv", parse_dates=["aaer_date"])
    dates["num"] = dates.aaer_num.str.extract(r"(\d+)")[0].astype(int)
    first = dates.sort_values("aaer_date").drop_duplicates("num").set_index("num").aaer_date
    flags = flags.merge(raw[["gvkey", "fyear", "p_aaer"]], on=["gvkey", "fyear"], how="left")
    pos = flags.misstate == 1
    flags["aaer_num"] = flags.p_aaer.where(pos).astype("Int64")
    flags["aaer_public"] = flags.aaer_num.map(first)
    pre = pos & flags.aaer_public.isna() & (flags.aaer_num < LOWEST_DATED_AAER)
    flags.loc[pre, "aaer_public"] = PRE_DATES
    return flags, raw


def split_table(flags: pd.DataFrame) -> dict:
    text, fin = flags[flags.text_eligible], flags
    out = {}
    for name, spec in SPLITS.items():
        rows = {}
        for label, frame in (("text", text), ("financial", fin)):
            per = period_of(frame.fyear, spec)
            g = frame.groupby(per).misstate.agg(positives="sum", rows="size")
            rows[label] = {
                p: {"rows": int(g.loc[p, "rows"]), "positives": int(g.loc[p, "positives"]),
                    "rate_pct": round(100 * g.loc[p, "positives"] / g.loc[p, "rows"], 2)}
                for p in spec if spec[p] and p in g.index
            }
        out[name] = {"years": spec, **rows}
    return out


def label_availability(flags: pd.DataFrame) -> dict:
    text_pos = flags[flags.text_eligible & (flags.misstate == 1)]
    out = {}
    for name, spec in SPLITS.items():
        tau = pd.Timestamp(f"{spec['test'][0]}-06-01")
        row = {"tau": str(tau.date())}
        for period in ("train", "val"):
            p = text_pos[text_pos.fyear.between(*spec[period])]
            public = int((p.aaer_public <= tau).sum())
            undated = int(p.aaer_public.isna().sum())
            row[period] = {"positives": len(p), "public_by_tau": public, "undated": undated,
                           "share_public": round(public / len(p), 2)}
        out[name] = row
    by_fy = text_pos.groupby("fyear").apply(
        lambda g: pd.Series({"positives": len(g), "public_by_2004-06-01": int((g.aaer_public <= pd.Timestamp("2004-06-01")).sum())})
    )
    out["by_fyear_public_by_2004-06-01"] = by_fy.loc[1994:2008].astype(int).to_dict("index")
    return out


def label_maturity(flags: pd.DataFrame) -> dict:
    pos = flags[(flags.misstate == 1) & flags.aaer_public.notna() & flags.fyear.between(1999, 2003)]
    lag = (pos.aaer_public - pd.to_datetime(pos.fyear.astype(str) + "-12-31")).dt.days / 365.25
    out = {"reference_cohort": "FY1999-2003 (dates start 1999-10)", "n": len(lag),
           "lag_median_y": round(float(lag.median()), 2), "lag_p80_y": round(float(lag.quantile(.8)), 2),
           "lag_p90_y": round(float(lag.quantile(.9)), 2), "est_share_observed": {}}
    for fy in range(2004, 2015):
        max_lag = (LABEL_END - pd.Timestamp(f"{fy}-12-31")).days / 365.25
        out["est_share_observed"][fy] = round(float((lag <= max_lag).mean()), 2)
    return out


def spanning(flags: pd.DataFrame, spec: dict) -> dict:
    pos = flags[(flags.misstate == 1) & flags.text_eligible].copy()
    pos["period"] = period_of(pos.fyear, spec)
    ev = pos.groupby(["gvkey", "aaer_num"]).period.agg(lambda s: set(s))
    pos = pos.merge(ev.rename("event_periods"), left_on=["gvkey", "aaer_num"], right_index=True)
    earlier = {"val": {"train"}, "test": {"train", "val"}, "late": {"train", "val", "test"}}
    out = {}
    for period, prior in earlier.items():
        t = pos[pos.period == period]
        out[period] = {
            "positives": len(t),
            "event_also_in_earlier_period": int(t.event_periods.apply(lambda s: bool(s & prior)).sum()),
            "firm_has_other_earlier_positive": int(
                t.gvkey.isin(pos[pos.period.isin(prior)].gvkey).sum()
            ),
        }
    text = flags[flags.text_eligible].copy()
    text["period"] = period_of(text.fyear, spec)
    train_firms = set(text[text.period == "train"].gvkey)
    for period in ("val", "test", "late"):
        t = text[text.period == period]
        if len(t):
            out[period]["share_rows_from_firms_in_train"] = round(float(t.gvkey.isin(train_firms).mean()), 2)
    return out


def purge(flags: pd.DataFrame, spec: dict, population: str) -> dict:
    """Cost of purging: drop earlier-period positives whose AAER event continues into a later period.

    Event membership uses every positive firm-year from FY1994 on (not only text-eligible ones), so
    an event with a single non-text year in a later period still triggers the purge. Negatives are
    never purged. The test and late periods keep all their rows. `population` is "text" or
    "financial" and only selects which rows are counted.
    """
    pos = flags[(flags.misstate == 1) & flags.fyear.ge(FIRST_FYEAR)].copy()
    pos["period"] = period_of(pos.fyear, spec)
    events = pos.groupby(["gvkey", "aaer_num"]).period.agg(lambda s: set(s)).rename("event_periods")
    pos = pos.merge(events, left_on=["gvkey", "aaer_num"], right_index=True)
    if population == "text":
        pos = pos[pos.text_eligible]
    later = {"train": {"val", "test", "late"}, "val": {"test", "late"}}
    out = {}
    for period, reaching in later.items():
        p = pos[pos.period == period]
        hit = p.event_periods.apply(lambda s: bool(s & reaching))
        out[period] = {"positives": len(p), "purged": int(hit.sum()), "remaining": int((~hit).sum())}
    # the validation set is also scored against a model trained without events that reach it
    p = pos[pos.period == "val"]
    out["val_events_shared_with_train"] = int(p.event_periods.apply(lambda s: "train" in s).sum())
    return out


def version_exposure(flags: pd.DataFrame) -> dict:
    rows = []
    for path in sorted(EDGAR_TEXT.glob("*.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                m = r.get("fye_month")
                year = int(r["year"])
                rows.append((int(r["cik"]), year - 1 if m is not None and m <= 5 else year, r["filename"]))
    df = pd.DataFrame(rows, columns=["cik", "fyear", "filename"])
    n = df.groupby(["cik", "fyear"]).filename.nunique().rename("n_versions").reset_index()
    text = flags[flags.text_eligible].merge(n, on=["cik", "fyear"], how="left")
    multi = text[text.n_versions > 1]
    return {
        "text_eligible_rows_with_multiple_filings_for_same_cik_fyear": {
            "positive": int((multi.misstate == 1).sum()), "negative": int((multi.misstate == 0).sum()),
        },
        "distinct_filenames_total": int(df.filename.nunique()),
        "note": "form type (10-K vs 10-K/A) is not in the corpus; amended filings cannot be told apart",
    }


def integrity(raw: pd.DataFrame) -> dict:
    return {
        "p_aaer_non_null_only_for_positives": bool((raw.p_aaer.notna() == (raw.misstate == 1)).all()),
        "undated_text_eligible_positives": None,
    }


if __name__ == "__main__":
    flags, raw = load()
    result = {
        "splits": split_table(flags),
        "label_availability": label_availability(flags),
        "label_maturity": label_maturity(flags),
        "spanning": {name: spanning(flags, spec) for name, spec in SPLITS.items()},
        "purge": {
            name: {"text": purge(flags, spec, "text"), "financial": purge(flags, spec, "financial")}
            for name, spec in SPLITS.items()
        },
        "version_exposure": version_exposure(flags),
        "integrity": integrity(raw),
    }
    result["integrity"]["undated_text_eligible_positives"] = int(
        (flags.text_eligible & (flags.misstate == 1) & flags.aaer_public.isna()).sum()
    )
    (PROCESSED / "protocol_analysis.json").write_text(json.dumps(result, indent=2, default=int) + "\n")
    print(json.dumps(result, indent=2, default=int))
