"""Rules and reading for multi-year company profiles (the file is built by make_profiles.py).

A year is scored only if scoring it cannot be mistaken for, or add to, research testing:
  in_sample  the firm-year was used to fit the model, so its rank is not evidence of performance;
  unused     FY2012-2014, never used to fit, tune or test (other years of the same company may have been);
  withheld   research test and late-check years (FY2004-2011): never scored here.
Anything else gets no score. Labels are never read.
"""

import json
from pathlib import Path

SCORED = ("in_sample", "unused")
# below this the "MD&A" is usually only a pointer to another document, so a text score would not mean anything
MIN_TEXT_CHARS = 5000
SCORE_KEYS = ("fusion_score", "fusion_percentile", "financial_percentile", "nlp_percentile", "risk_level")
# (Compustat item, profile name); US$ millions
FACTS = (("at", "total_assets"), ("sale", "sales"), ("ni", "net_income"), ("che", "cash"), ("dltt", "long_term_debt"), ("ceq", "common_equity"))
STATUS_NOTES = {
    "in_sample": "Used to fit the model. The rank is in-sample: it says nothing about how well the model performs, "
                 "and must not be compared with ranks for unused years.",
    "unused": "Not used to fit, tune or test the model. Other years of the same company may have been used to fit it.",
    "withheld": "Research test year (FY2004-2011). Not scored, so that the research test results stay untouched.",
    "no_text": "No usable filing text for this year, so no score.",
    "short_text": "The filing text is very short, often only a pointer to another document, so no score.",
    "not_scored": "No score for this year.",
    "unverified_text": "The filing text could not be verified as this company's, so no score.",
    "insufficient_input": "Too little input to give a score.",
}


def year_status(split: str, in_fit_final: bool, eligible_text: bool) -> str:
    if split in ("test", "late"):
        return "withheld"
    if not eligible_text:
        return "no_text"
    if in_fit_final:
        return "in_sample"
    if split == "excluded_immature":
        return "unused"
    return "not_scored"


def load(path: Path, artifact_sha256: str | None) -> dict | None:
    """The profile file, or None if it was never built. Scores made by a different model are removed."""
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    data["scores_current"] = artifact_sha256 is not None and data.get("artifact_sha256") == artifact_sha256
    for company in data["companies"]:
        for year in company["years"]:
            if year["status"] not in SCORED or not data["scores_current"]:
                year["score"] = None
            year["note"] = STATUS_NOTES[year["status"]]
    return data
