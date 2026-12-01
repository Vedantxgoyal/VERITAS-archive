"""Side-by-side comparison of chosen example companies: every financial feature, each against that company's
own peer group. Uses financial features only (no labels) and nothing is fitted."""

import pandas as pd
import peers

MIN_COMPANIES, MAX_COMPANIES = 2, 6
QUANTILES = {"p10": 0.10, "p25": 0.25, "median": 0.50, "p75": 0.75, "p90": 0.90}
NOTES = [
    "Each company is compared with its own peer group, so percentiles of companies from different years or sizes refer to different groups.",
    "Industry is not available: the research data has no industry codes, so peers come from all industries.",
    "A value that cannot be computed from the inputs is shown as missing. The model uses a training median for it; that estimate is not compared.",
    "Company size is not ranked against peers, because peers are chosen to be of similar size.",
]


def peer_stats(values: pd.Series, value: float, group_size: int) -> dict | None:
    """Where `value` sits among the peers that report it, or None when fewer than the minimum do."""
    reported = values.dropna()
    if len(reported) < peers.MIN_PEERS:
        return None
    return {"percentile": float(100.0 * (reported <= value).mean()),
            **{name: float(reported.quantile(q)) for name, q in QUANTILES.items()},
            "with_value": int(len(reported)), "missing": int(group_size - len(reported))}


def compare_company(factors: list[dict], table: pd.DataFrame | None, fiscal_year: int | None, log_assets: float,
                    gvkey: int | None) -> dict:
    """The company's features (one entry per feature) with peer statistics, and the description of its peer group."""
    summary = peers.compare(table, [], fiscal_year, log_assets, gvkey)
    group = peers.group(table, fiscal_year, log_assets, gvkey) if summary["available"] else None
    values = {}
    for f in factors:
        name = f["feature"]
        if name.endswith("__missing"):
            continue
        stats = None
        if group is not None and f["value"] is not None and name != "log_at" and name in group.columns:
            stats = peer_stats(group[name], f["value"], len(group))
        values[name] = {"value": f["value"], "estimated": f["estimated"], "clipped": f["clipped"], "peer": stats}
    return {"values": values,
            "peers": {k: summary[k] for k in ("available", "reason", "fiscal_year", "peers", "definition")}}
