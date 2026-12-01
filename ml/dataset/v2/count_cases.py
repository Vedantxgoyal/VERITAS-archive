"""First count gate of dataset v2 (LABEL_RULES.md sections 3-6), on SEC data only.

Builds one row per original 10-K, labels it from 8-K Item 4.02 notices, applies the exclusions that need
no filing text, and counts distinct events per set. No model is fitted. The MD&A requirement is not
applied here, so the second count (after text) can only be lower.

    python ml/dataset/v2/count_cases.py

Writes ml/data/processed/v2/filings.csv.gz (per filing, not committed) and count_report.json (totals).
"""

import csv
import json
import zipfile
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ML = HERE.parents[1]
SEC_DIR = ML / "data" / "raw" / "sec"
OUT_DIR = ML / "data" / "processed" / "v2"
REPORT = HERE / "count_report.json"

FIRST_FILED, LAST_FILED = pd.Timestamp("2011-01-01"), pd.Timestamp("2020-12-31 23:59:59")
HORIZON = pd.Timedelta(days=365)
CHAIN = pd.Timedelta(days=180)
MIN_ASSETS = 1_000_000
SETS = {"tuning_fit": (2011, 2014), "validation": (2016, 2016), "final_fit": (2011, 2016),
        "test": (2018, 2019), "late": (2020, 2020)}
FIT_SETS = ("tuning_fit", "validation", "final_fit")
MINIMUM_EVENTS = {"tuning_fit": 300, "validation": 75, "test": 200}


def read_table(archive: zipfile.ZipFile, name: str, columns: list[str], **kwargs):
    return pd.read_csv(archive.open(name), sep="\t", usecols=columns, dtype=str, quoting=csv.QUOTE_NONE,
                       encoding="utf-8", encoding_errors="replace", **kwargs)


def total_assets(numbers: pd.DataFrame, filings: pd.DataFrame) -> pd.Series:
    """Consolidated US-dollar total assets at each filing's own balance sheet date, by accession."""
    n = numbers[(numbers.tag == "Assets") & (numbers.qtrs == "0") & (numbers.uom == "USD") & numbers.coreg.isna()]
    if "segments" in n.columns:
        n = n[n.segments.isna()]
    n = n[n.version.str.startswith("us-gaap")]
    n = n.merge(filings[["adsh", "period"]], on="adsh")
    n = n[n.ddate == n.period]
    return pd.to_numeric(n.set_index("adsh").value, errors="coerce").dropna().groupby(level=0).max()


def load_quarter(path: Path) -> pd.DataFrame:
    with zipfile.ZipFile(path) as archive:
        sub = read_table(archive, "sub.txt", ["adsh", "cik", "sic", "form", "period", "accepted"])
        sub = sub[sub.form == "10-K"].copy()
        header = archive.open("num.txt").readline().decode().rstrip("\r\n").split("\t")
        columns = [c for c in ("adsh", "tag", "version", "ddate", "qtrs", "uom", "segments", "coreg", "value")
                   if c in header]
        wanted = set(sub.adsh)
        parts = [chunk[(chunk.tag == "Assets") & chunk.adsh.isin(wanted)]
                 for chunk in read_table(archive, "num.txt", columns, chunksize=500_000)]
    numbers = pd.concat(parts)
    if "coreg" not in numbers.columns:
        numbers["coreg"] = None
    sub["assets"] = sub.adsh.map(total_assets(numbers, sub))
    return sub


def load_filings() -> pd.DataFrame:
    frames = []
    for path in sorted(SEC_DIR.glob("fsds_*.zip")):
        frames.append(load_quarter(path))
        print(f"{path.name}: {len(frames[-1])} original 10-K", flush=True)
    df = pd.concat(frames, ignore_index=True)
    df["cik"] = df.cik.astype(int)
    df["sic"] = pd.to_numeric(df.sic, errors="coerce")
    df["accepted"] = pd.to_datetime(df.accepted, format="mixed")
    df["period"] = pd.to_datetime(df.period, format="%Y%m%d", errors="coerce")
    return df


def submission_blocks(archive: zipfile.ZipFile, ciks: set[int]):
    """(cik, column dict) for every filing-history file of the wanted companies."""
    for name in archive.namelist():
        if not name.startswith("CIK"):
            continue
        cik = int(name[3:13])
        if cik not in ciks:
            continue
        data = json.loads(archive.read(name))
        yield cik, data["filings"]["recent"] if "filings" in data else data


def load_submissions(ciks: set[int]) -> pd.DataFrame:
    """Every 8-K, 8-K/A and original 10-K of the wanted companies."""
    rows = []
    with zipfile.ZipFile(SEC_DIR / "submissions.zip") as archive:
        for cik, block in submission_blocks(archive, ciks):
            for accession, form, items, accepted in zip(
                block["accessionNumber"], block["form"], block["items"], block["acceptanceDateTime"], strict=True
            ):
                if form in ("8-K", "8-K/A", "10-K"):
                    rows.append((cik, accession, form, items or "", accepted))
    df = pd.DataFrame(rows, columns=["cik", "accession", "form", "items", "accepted"])
    df["accepted"] = pd.to_datetime(df.accepted.str.slice(0, 19), format="%Y-%m-%dT%H:%M:%S")
    return df.drop_duplicates(["cik", "accession"])


def to_eastern(times: pd.Series) -> pd.Series:
    return times.dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.tz_localize(None)


def timezone_check(filings: pd.DataFrame, submissions: pd.DataFrame) -> dict:
    """The two sources must share a clock: compare acceptance times of the same 10-K accessions."""
    m = filings[["adsh", "accepted"]].merge(
        submissions[submissions.form == "10-K"][["accession", "accepted"]],
        left_on="adsh", right_on="accession", suffixes=("_fsds", "_sub"))
    tolerance = pd.Timedelta(minutes=2)
    as_is = ((m.accepted_sub - m.accepted_fsds).abs() <= tolerance).mean()
    converted = ((to_eastern(m.accepted_sub) - m.accepted_fsds).abs() <= tolerance).mean()
    return {"matched_10k": len(m), "share_equal_as_is": round(float(as_is), 4),
            "share_equal_if_submissions_is_utc": round(float(converted), 4)}


def build_events(notices: pd.DataFrame) -> pd.DataFrame:
    """One row per event: notices of a company chain when each follows the previous within 180 days."""
    n = notices.sort_values(["cik", "accepted", "accession"]).reset_index(drop=True)
    new = (n.cik != n.cik.shift()) | (n.accepted - n.accepted.shift() > CHAIN)
    n["event"] = new.cumsum()
    return n.groupby("event").agg(cik=("cik", "first"), event_id=("accession", "first"),
                                  dated=("accepted", "first"), notices=("accession", "size")).reset_index(drop=True)


def label(filings: pd.DataFrame, events: pd.DataFrame, notices: pd.DataFrame) -> pd.DataFrame:
    """event_id of the first event within the horizon, and whether a notice was already public."""
    event_times = {c: list(zip(g.dated, g.event_id, strict=True)) for c, g in events.sort_values("dated").groupby("cik")}
    notice_times = {c: g.accepted.tolist() for c, g in notices.groupby("cik")}
    ids, prior = [], []
    for cik, t in zip(filings.cik, filings.accepted, strict=True):
        ids.append(next((e for d, e in event_times.get(cik, []) if t < d <= t + HORIZON), ""))
        prior.append(any(t - HORIZON <= d <= t for d in notice_times.get(cik, [])))
    return filings.assign(event_id=ids, prior_notice=prior)


def apply_exclusions(df: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    """Applied in order; each row of the log counts what that rule removed from what was left."""
    rules = [
        ("accepted outside 2011-2020", lambda d: ~d.accepted.between(FIRST_FILED, LAST_FILED)),
        ("same accession listed twice", lambda d: d.adsh.duplicated()),
        ("no period date", lambda d: d.period.isna()),
        ("SIC 6770 blank check", lambda d: d.sic == 6770),
        ("SIC 6189 asset-backed", lambda d: d.sic == 6189),
        ("total assets not reported", lambda d: d.assets.isna()),
        ("total assets under US$1 million", lambda d: d.assets < MIN_ASSETS),
        ("several 10-K for one CIK and period year",
         lambda d: d.assign(year=d.period.dt.year).duplicated(["cik", "year"], keep=False)),
        ("notice already public", lambda d: d.prior_notice),
    ]
    log = []
    for name, rule in rules:
        drop = rule(df)
        log.append({"rule": name, "removed": int(drop.sum()), "removed_with_event": int((df[drop].event_id != "").sum())})
        df = df[~drop]
    return df, log


def in_set(df: pd.DataFrame, name: str) -> pd.DataFrame:
    first, last = SETS[name]
    return df[df.accepted.dt.year.between(first, last)]


def count_sets(df: pd.DataFrame) -> dict:
    evaluated = set(in_set(df, "test").event_id) | set(in_set(df, "late").event_id)
    validation = set(in_set(df, "validation").event_id)
    purge = {"tuning_fit": evaluated | validation, "validation": evaluated, "final_fit": evaluated}
    out = {}
    for name in SETS:
        rows = in_set(df, name)
        positive = rows[rows.event_id != ""]
        shared = positive.event_id.isin(purge.get(name, set()) - {""})
        positive = positive[~shared]
        out[name] = {"filings": len(rows) - int(shared.sum()), "companies": int(rows.cik.nunique()),
                     "positive_filings": len(positive), "events": int(positive.event_id.nunique()),
                     "purged_positive_filings": int(shared.sum())}
    seen = set(in_set(df, "final_fit").cik)
    for name in ("test", "late"):
        positive = in_set(df, name)
        positive = positive[positive.event_id != ""]
        new = ~positive.cik.isin(seen)
        out[name]["events_unseen_companies"] = int(positive[new].event_id.nunique())
    return out


def gate(sets: dict) -> dict:
    return {name: {"events": sets[name]["events"], "minimum": minimum, "met": sets[name]["events"] >= minimum}
            for name, minimum in MINIMUM_EVENTS.items()}


def profile(df: pd.DataFrame) -> dict:
    """Context for reading the counts: who the positives are."""
    size = pd.cut(df.assets, [0, 1e7, 1e8, 1e9, 1e10, float("inf")],
                  labels=["1-10m", "10-100m", "100m-1bn", "1-10bn", "over 10bn"], right=False)
    positive = df.event_id != ""
    by_size = {str(k): {"filings": int(v["size"]), "positive_pct": round(100 * float(v["mean"]), 2)}
               for k, v in positive.groupby(size, observed=False).agg(["size", "mean"]).iterrows()}
    financial = df.sic.between(6000, 6999)
    return {"by_total_assets": by_size,
            "financial_sic_6000_6999": {"filings": int(financial.sum()), "positive_filings": int((financial & positive).sum())},
            "by_accepted_year": {int(y): {"filings": len(g), "positive_filings": int((g.event_id != "").sum())}
                                 for y, g in df.groupby(df.accepted.dt.year)}}


def main() -> None:
    filings = load_filings()
    submissions = load_submissions(set(filings.cik))
    clock = timezone_check(filings, submissions)
    print("clock check:", clock, flush=True)
    if clock["share_equal_if_submissions_is_utc"] > clock["share_equal_as_is"]:
        submissions["accepted"] = to_eastern(submissions.accepted)
        clock["used"] = "submissions times converted from UTC to US Eastern"
    else:
        clock["used"] = "submissions times as given"
    if max(clock["share_equal_as_is"], clock["share_equal_if_submissions_is_utc"]) < 0.95:
        raise SystemExit(f"acceptance times of the two sources do not agree: {clock}")

    eight_k = submissions[submissions.form.isin(["8-K", "8-K/A"])]
    notices = eight_k[eight_k["items"].str.split(",").apply(lambda i: "4.02" in [x.strip() for x in i])]
    events = build_events(notices)
    kept, log = apply_exclusions(label(filings, events, notices))
    sets = count_sets(kept)
    years = eight_k.accepted.dt.year
    report = {
        "rules": "LABEL_RULES.md draft 0.1; MD&A text requirement NOT yet applied",
        "inputs": json.loads((SEC_DIR / "downloads.json").read_text()),
        "clock_check": clock,
        "original_10k_rows": len(filings),
        "companies_without_history_file": len(set(filings.cik) - set(submissions.cik)),
        "eight_k_by_year": {int(y): {"filings": len(g), "without_item_numbers": int((g["items"] == "").sum()),
                                     "item_4_02": int(g.accession.isin(notices.accession).sum())}
                            for y, g in eight_k[years.between(2010, 2021)].groupby(years)},
        "exclusions": log,
        "filings_kept": len(kept),
        "sets": sets,
        "gate": gate(sets),
        "profile": profile(kept),
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    kept.sort_values(["accepted", "adsh"]).to_csv(OUT_DIR / "filings.csv.gz", index=False,
                                                   compression={"method": "gzip", "mtime": 0})
    REPORT.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("exclusions", "sets", "gate")}, indent=2))


if __name__ == "__main__":
    main()
