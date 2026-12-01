"""Peer comparison: the same fiscal year and similar total assets. Uses financial features only (no labels).

The research data holds no industry codes, so peers come from all industries and this is stated in the
result. If fewer than MIN_PEERS firms qualify, nothing is compared; the band is never widened.
"""

import math

import pandas as pd

MIN_PEERS = 30
SIZE_FACTOR = 2.0


def group(table: pd.DataFrame, fiscal_year: int, log_assets: float, exclude_gvkey: int | None = None) -> pd.DataFrame:
    """The peer firm-years: the same fiscal year and total assets within the size factor, without the company."""
    out = table[(table.fyear == fiscal_year) & ((table.log_at - log_assets).abs() <= math.log(SIZE_FACTOR))]
    return out if exclude_gvkey is None else out[out.gvkey != exclude_gvkey]


def compare(table: pd.DataFrame | None, factors: list[dict], fiscal_year: int | None, log_assets: float,
            exclude_gvkey: int | None = None, n_features: int = 8) -> dict:
    """Rank the largest supplied financial factors against peers in `table` (columns gvkey, fyear, features)."""
    out = {"available": False, "reason": None, "fiscal_year": fiscal_year, "peers": 0, "features": [],
           "definition": f"Same fiscal year, total assets between 1/{SIZE_FACTOR:g} and {SIZE_FACTOR:g} times the company's, "
                         "all industries (the data has no industry codes)."}
    if fiscal_year is None:
        out["reason"] = "The fiscal year is unknown for these inputs, so no peer group can be chosen."
        return out
    if table is None:
        out["reason"] = "The peer table has not been built (python ml/serving/make_peers.py)."
        return out
    selected = group(table, fiscal_year, log_assets, exclude_gvkey)
    out["peers"] = int(len(selected))
    if len(selected) < MIN_PEERS:
        out["reason"] = f"Only {len(selected)} comparable firms were found; at least {MIN_PEERS} are needed."
        return out
    chosen = [f for f in factors if f["value"] is not None and f["feature"] != "log_at" and f["feature"] in selected.columns]
    for f in chosen[:n_features]:
        values = selected[f["feature"]].dropna()
        enough = len(values) >= MIN_PEERS
        out["features"].append({
            "feature": f["feature"], "label": f["label"], "value": f["value"], "peers_with_value": int(len(values)),
            "peers_missing": int(len(selected) - len(values)),
            "percentile": float(100.0 * (values <= f["value"]).mean()) if enough else None,
            "peer_median": float(values.median()) if enough else None,
        })
    out["available"] = True
    return out
