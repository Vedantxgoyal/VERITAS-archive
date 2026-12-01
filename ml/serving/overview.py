"""Counts and company lists for the overview, search and workspace pages. Inference only.

Scores are computed for the example companies the API already serves and for nothing else. No research
dataset row is scored here: multi-year scores come from the profile file, whose rules (profiles.py)
withhold the research test and late-check years.
"""

from collections import Counter

LEVELS = ("Low", "Medium", "High")
OPEN_STATUSES = ("open", "in_review")

# Boundaries of the frozen experiment protocol (ml/dataset/EXPERIMENT_PROTOCOL.md), by fiscal year.
PERIODS = (("training", 1994, 2001), ("validation", 2002, 2003), ("test", 2004, 2008), ("late", 2009, 2011),
           ("after", 2012, 2014))


def period_of(fiscal_year: int) -> str:
    return next((name for name, first, last in PERIODS if first <= fiscal_year <= last), "outside")


def company_row(company: dict, result: dict | None, reason: str | None) -> dict:
    """One example company as listed in search: what is known about it and its rank, if it could be scored."""
    return {
        "id": company["id"], "name": company["name"], "real": bool(company.get("real")),
        "fiscal_year": company.get("fiscal_year"), "description": company.get("description", ""),
        "tags": company.get("tags", []), "cik": (company.get("filing") or {}).get("cik"),
        "total_assets": company["financial_features"].get("at"),
        "risk_level": None if result is None else result["risk_level"],
        **{key: None if result is None else result[key]
           for key in ("fusion_percentile", "financial_percentile", "nlp_percentile")},
        "unscored_reason": reason,
    }


def distribution(rows: list[dict]) -> dict:
    """Risk levels of real and fictional examples, kept apart because they are not comparable."""
    out = {}
    for kind, real in (("real", True), ("fictional", False)):
        counts = Counter(r["risk_level"] or "Unscored" for r in rows if r["real"] is real)
        out[kind] = {level: counts.get(level, 0) for level in (*LEVELS, "Unscored")}
    return out


def profile_counts(data: dict | None) -> dict:
    if data is None:
        return {"available": False}
    years = [y for c in data["companies"] for y in c["years"]]
    status = Counter(y["status"] for y in years)
    scored = sum(y["score"] is not None for y in years)
    return {"available": True, "companies": len(data["companies"]), "firm_years": len(years), "scored": scored,
            "in_sample": status["in_sample"], "unused": status["unused"], "withheld": status["withheld"],
            "scores_current": data["scores_current"]}


def case_counts(summaries: list[dict]) -> dict:
    status = Counter(c["status"] for c in summaries)
    return {"total": len(summaries), "open": status["open"], "in_review": status["in_review"], "closed": status["closed"],
            "high_active": sum(c["status"] in OPEN_STATUSES and c["risk_level"] == "High" for c in summaries)}
