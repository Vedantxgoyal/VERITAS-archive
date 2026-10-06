"""Deterministic split assignment and AAER-event purge (EXPERIMENT_PROTOCOL.md sections 5 and 7).

Every FY1994-2014 row of the financial benchmark gets a split from its fiscal year alone:
train 1994-2001, validation 2002-2003, test 2004-2008, late 2009-2011, and FY2012-2014 excluded
(immature labels). An AAER event is `(gvkey, p_aaer)`. Event purge: a train positive is dropped
from fitting when its event has a positive firm-year in validation, test or late; a validation
positive is dropped when its event reaches test or late. Negatives, and every test, late and
excluded row, are never purged.

Events are defined from all FY1994+ positives, text-eligible or not, so the purge flag is a
property of the firm-year and identical for the financial benchmark and for the text-eligible
population. Counts are reported per population.

The module also exposes the guards downstream code must use: a feature deny-list, a fit-set check
that rejects rows outside the allowed fit set, grouped out-of-fold folds, and a ledger that allows
each model to score the test and late sets once.

    python split_assignment.py              build ml/dataset/splits_v1.csv.gz
    python split_assignment.py --manifest   also run the leakage tests and write manifests/splits_v1.json
"""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from common import FIRST_FYEAR, PROCESSED, RAW_AAER

HERE = Path(__file__).parent
SPLITS_PATH = HERE / "splits_v1.csv.gz"
MANIFEST_PATH = HERE / "manifests" / "splits_v1.json"
DATASET_MANIFEST = HERE / "manifests" / "dataset_v1.json"
PROTOCOL_PATH = HERE / "EXPERIMENT_PROTOCOL.md"
TEST_PATH = HERE / "test_split_assignment.py"

PERIODS = {
    "train": (1994, 2001),
    "validation": (2002, 2003),
    "test": (2004, 2008),
    "late": (2009, 2011),
}
ORDER = list(PERIODS)
EXCLUDED = "excluded_immature"  # FY2012-2014
LAST_FYEAR = 2014
LAST_PERIOD_END = PERIODS["late"][1]
REACHES = {"train": {"validation", "test", "late"}, "validation": {"test", "late"}}
EVALUATION = ("validation", "test", "late")
SCORED_ONCE = ("test", "late")
COLUMNS = [
    "gvkey", "fyear", "split", "eligible_text", "label", "event_id", "event_periods", "purge",
    "purge_reason", "in_fit_tuning", "in_fit_final",
]
# Columns that identify or encode the label, the event, a date of enforcement, or a time index.
DENIED_FEATURES = {
    "misstate", "label", "p_aaer", "aaer_num", "aaer_public", "aaer_date", "event_id",
    "event_periods", "purge", "purge_reason", "split", "gvkey", "fyear", "cik", "filename",
    "eligible_text", "text_eligible",
}
DENIED_PREFIXES = ("aaer", "event", "purge", "in_fit")


class LeakageError(RuntimeError):
    """A rule of the experiment protocol would be violated."""


def assign_period(fyear: pd.Series) -> pd.Series:
    if fyear.min() < FIRST_FYEAR or fyear.max() > LAST_FYEAR:
        raise LeakageError(f"fiscal years outside {FIRST_FYEAR}-{LAST_FYEAR}: {fyear.min()}-{fyear.max()}")
    out = pd.Series(EXCLUDED, index=fyear.index, dtype="object")
    for name, (first, last) in PERIODS.items():
        out[fyear.between(first, last)] = name
    return out


def load_inputs() -> pd.DataFrame:
    flags = pd.read_csv(
        PROCESSED / "firm_year_flags.csv.gz", usecols=["gvkey", "fyear", "misstate", "text_eligible"]
    )
    raw = pd.read_csv(
        RAW_AAER / "jarfraud" / "data_FraudDetection_JAR2020.csv", usecols=["gvkey", "fyear", "p_aaer"]
    )
    return flags.merge(raw, on=["gvkey", "fyear"], how="left", validate="one_to_one")


def _periods_text(periods: frozenset[str]) -> str:
    return "+".join(p for p in ORDER if p in periods)


def build_splits(inputs: pd.DataFrame | None = None) -> pd.DataFrame:
    df = (load_inputs() if inputs is None else inputs).copy()
    if df.duplicated(["gvkey", "fyear"]).any():
        raise LeakageError("duplicate (gvkey, fyear)")
    df["label"] = df.misstate.astype(int)
    df["eligible_text"] = df.text_eligible.astype(bool)
    df["split"] = assign_period(df.fyear)
    positive = df.label == 1
    df["event_id"] = ""
    df.loc[positive, "event_id"] = df.gvkey.astype(str) + "-" + df.p_aaer.astype("Int64").astype(str)

    # an event's periods come from every positive firm-year, whatever the population
    in_periods = positive & df.split.isin(ORDER)
    events = df[in_periods].groupby("event_id").split.agg(frozenset)
    df["event_periods"] = df.event_id.map(events).apply(lambda s: "" if not isinstance(s, frozenset) else _periods_text(s))

    df["purge"] = False
    df["purge_reason"] = ""
    for split, reach in REACHES.items():
        hit = positive & (df.split == split)
        later = df.loc[hit, "event_periods"].apply(
            lambda text: [p for p in text.split("+") if p in reach]
        )
        flagged = later.apply(bool)
        idx = later.index[flagged]
        df.loc[idx, "purge"] = True
        df.loc[idx, "purge_reason"] = later[flagged].apply(lambda ps: "event_continues_into:" + "+".join(ps))
    df["in_fit_tuning"] = (df.split == "train") & ~df.purge
    df["in_fit_final"] = df.split.isin(["train", "validation"]) & ~df.purge
    out = df[COLUMNS].sort_values(["fyear", "gvkey"]).reset_index(drop=True)
    validate(out)
    return out


def validate(splits: pd.DataFrame) -> None:
    """Structural invariants of the protocol; raises LeakageError on the first violation."""
    if splits.duplicated(["gvkey", "fyear"]).any():
        raise LeakageError("duplicate (gvkey, fyear)")
    if splits[splits.split.isin(["test", "late", EXCLUDED])].purge.any():
        raise LeakageError("a test, late or excluded row was purged")
    if splits[splits.label == 0].purge.any():
        raise LeakageError("a negative was purged")
    retained = splits[(splits.label == 1) & ~splits.purge]
    tuning = set(retained[retained.in_fit_tuning].event_id)
    final = set(retained[retained.in_fit_final].event_id)
    leaked_tuning = tuning & set(splits[(splits.label == 1) & (splits.split == "validation")].event_id)
    leaked_final = final & set(
        splits[(splits.label == 1) & splits.split.isin(SCORED_ONCE)].event_id
    )
    if leaked_tuning or leaked_final:
        raise LeakageError(f"events shared by fit and evaluation sets: {len(leaked_tuning | leaked_final)}")


def population_rows(splits: pd.DataFrame, population: str) -> pd.DataFrame:
    if population == "financial":
        return splits
    if population == "text":
        return splits[splits.eligible_text]
    raise ValueError(population)


def fit_rows(splits: pd.DataFrame, stage: str, population: str) -> pd.DataFrame:
    """Rows a model may be fitted on. Stage "tuning" is scored on validation, "final" on test/late."""
    flag = {"tuning": "in_fit_tuning", "final": "in_fit_final"}[stage]
    rows = population_rows(splits, population)
    return rows[rows[flag]]


def eval_rows(splits: pd.DataFrame, split: str, population: str) -> pd.DataFrame:
    if split not in EVALUATION:
        raise ValueError(split)
    return population_rows(splits, population)[lambda r: r.split == split]


def assert_fit_only(keys: pd.DataFrame, splits: pd.DataFrame, stage: str, population: str) -> None:
    """Preprocessing statistics (scalers, imputers, vocabularies, selectors) must pass the keys
    of the rows they are fitted on here first."""
    allowed = fit_rows(splits, stage, population)[["gvkey", "fyear"]]
    merged = keys[["gvkey", "fyear"]].merge(allowed, how="left", indicator=True)
    bad = merged[merged._merge != "both"]
    if len(bad):
        raise LeakageError(f"{len(bad)} rows outside the {stage} fit set ({population})")


def check_features(columns: list[str]) -> None:
    bad = [c for c in columns if c in DENIED_FEATURES or c.lower().startswith(DENIED_PREFIXES)]
    if bad:
        raise LeakageError(f"denied feature columns: {bad}")


def grouped_folds(gvkeys: pd.Series, n_folds: int = 5, seed: int = 0) -> pd.Series:
    """Fold per row, constant within a firm, for out-of-fold stacking; deterministic."""
    fold = {
        g: int(hashlib.sha256(f"{seed}:{g}".encode()).hexdigest()[:8], 16) % n_folds
        for g in gvkeys.unique()
    }
    return gvkeys.map(fold)


class EvaluationLedger:
    """Each (model, split, population) may be scored once on the test and late sets."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def record(self, model_id: str, split: str, population: str) -> None:
        if split not in SCORED_ONCE:
            return
        seen = []
        if self.path.exists():
            seen = [json.loads(line) for line in self.path.read_text().splitlines() if line]
        if any((e["model_id"], e["split"], e["population"]) == (model_id, split, population) for e in seen):
            raise LeakageError(f"{model_id} already scored on {split} ({population})")
        entry = {"model_id": model_id, "split": split, "population": population,
                 "at": datetime.now(UTC).isoformat(timespec="seconds")}
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")


def counts(splits: pd.DataFrame) -> dict:
    out: dict = {}
    for population in ("financial", "text"):
        rows = population_rows(splits, population)
        per = {}
        for split in [*ORDER, EXCLUDED]:
            s = rows[rows.split == split]
            per[split] = {"rows": len(s), "positives": int(s.label.sum()),
                          "purged_positives": int(s.purge.sum())}
        for stage in ("tuning", "final"):
            f = fit_rows(splits, stage, population)
            per[f"fit_{stage}"] = {"rows": len(f), "positives": int(f.label.sum())}
        out[population] = per
    return out


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write_splits(splits: pd.DataFrame, force: bool) -> str:
    """Write byte-deterministic gzip so the file hash is reproducible."""
    tmp = SPLITS_PATH.with_suffix(".tmp")
    splits.to_csv(tmp, index=False, compression={"method": "gzip", "mtime": 0})
    if SPLITS_PATH.exists() and sha256(SPLITS_PATH) != sha256(tmp) and not force:
        tmp.unlink()
        raise SystemExit(f"{SPLITS_PATH.name} exists with different content; pass --force to replace")
    tmp.replace(SPLITS_PATH)
    return sha256(SPLITS_PATH)


def run_tests() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "junit.xml"
        proc = subprocess.run(  # noqa: S603
            [sys.executable, "-m", "pytest", str(TEST_PATH), "-q", f"--junitxml={report}", "-p", "no:cacheprovider"],
            capture_output=True, text=True, check=False, cwd=HERE,
        )
        results = {}
        for case in ET.parse(report).getroot().iter("testcase"):
            outcome = "passed"
            reason = None
            for child in case:
                if child.tag in ("failure", "error"):
                    outcome, reason = "failed", (child.get("message") or "")[:300]
                elif child.tag == "skipped":
                    outcome, reason = "skipped", child.get("message")
            results[case.get("name")] = {"outcome": outcome, **({"reason": reason} if reason else {})}
    return {"pytest_exit_code": proc.returncode, "tests": results,
            "summary": {o: sum(1 for r in results.values() if r["outcome"] == o) for o in ("passed", "failed", "skipped")}}


def manifest(splits: pd.DataFrame, splits_hash: str, tests: dict) -> dict:
    dataset = json.loads(DATASET_MANIFEST.read_text())
    raw_csv = RAW_AAER / "jarfraud" / "data_FraudDetection_JAR2020.csv"
    return {
        "splits_version": "splits_v1",
        "protocol": {"file": PROTOCOL_PATH.name, "version": "1.0", "sha256": sha256(PROTOCOL_PATH)},
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "inputs": {
            "dataset_manifest": {"file": DATASET_MANIFEST.name, "sha256": sha256(DATASET_MANIFEST),
                                 "dataset_version": dataset["dataset_version"]},
            "firm_year_flags_csv_gz": sha256(PROCESSED / "firm_year_flags.csv.gz"),
            "financial_csv": {"sha256": sha256(raw_csv),
                              "matches_dataset_manifest": sha256(raw_csv) == dataset["sources"]["raw_files"]["jarfraud\\data_FraudDetection_JAR2020.csv"]["sha256"]},
        },
        "code_sha256": {p.name: sha256(p) for p in (HERE / "split_assignment.py", TEST_PATH, HERE / "common.py")},
        "output": {"file": SPLITS_PATH.name, "sha256": splits_hash, "rows": len(splits), "columns": COLUMNS},
        "rules": {
            "periods": {k: list(v) for k, v in PERIODS.items()},
            "excluded": f"FY{LAST_PERIOD_END + 1}-FY{LAST_FYEAR} ({EXCLUDED}): immature labels, never fitted or scored",
            "event": "(gvkey, p_aaer); periods taken from every FY1994+ positive firm-year, text-eligible or not",
            "purge": "train positives whose event reaches validation, test or late; validation positives whose event reaches test or late",
            "never_purged": "negatives, test, late, excluded",
            "fit_sets": {"tuning": "train and not purged (scored on validation)",
                         "final": "train and validation and not purged (scored once on test and late)"},
            "populations": "financial = all rows; text = eligible_text rows; purge flag identical per row",
        },
        "counts": counts(splits),
        "tests": tests,
        "unresolved_issues": [
            "L12 and L15 are not testable yet: no LLM/embedding features and no evaluation module exist.",
            "L2 is only partly verified: the ratio definitions are not in the repository (U9).",
            "L3, L13: restated 2017 financial vintage and LLM world knowledge are documented limitations, not controls (U2, U10).",
            "No filing dates or form types (U1); event definition (gvkey, p_aaer) is an assumption (U4).",
            "12 text-eligible positives have an undated AAER (U3); they stay in the primary split.",
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", action="store_true", help="run the tests and write splits_v1.json")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    result = build_splits()
    digest = write_splits(result, args.force)
    print(f"wrote {SPLITS_PATH} ({len(result)} rows, sha256 {digest[:16]}...)")
    print(json.dumps(counts(result), indent=2))
    if args.manifest:
        if MANIFEST_PATH.exists() and not args.force:
            raise SystemExit(f"{MANIFEST_PATH.name} exists; split versions are immutable (use --force)")
        tests = run_tests()
        MANIFEST_PATH.write_text(json.dumps(manifest(result, digest, tests), indent=2) + "\n")
        print(f"wrote {MANIFEST_PATH}: {tests['summary']}")
        if tests["summary"]["failed"]:
            raise SystemExit("leakage tests failed")
