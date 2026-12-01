"""Tests for the company comparison, using the synthetic model and made-up peer firms."""

import api
import comparison
import financial_features as ff
import numpy as np
import pandas as pd
import peers
import pytest
from test_api import LEDGER, PAYLOAD, client  # noqa: F401  (client is a fixture)


@pytest.fixture(autouse=True)
def no_local_files(tmp_path, monkeypatch):
    monkeypatch.setenv("VERITAS_REAL_DEMOS", str(tmp_path / "none.json"))
    monkeypatch.setenv("VERITAS_PROFILES", str(tmp_path / "none-profiles.json"))


def table(n: int, year: int = 2014, log_at: float = 5.0) -> pd.DataFrame:
    data = {name: np.arange(n, dtype=float) for name in ff.FEATURES}
    data |= {"gvkey": np.arange(n), "fyear": year, "log_at": log_at}
    return pd.DataFrame(data)


def factor(name: str, value: float | None) -> dict:
    return {"feature": name, "value": value, "estimated": value is None, "clipped": False}


def test_peer_statistics_match_the_existing_peer_comparison():
    t = table(41)
    side = comparison.compare_company([factor("bm", 10.0), factor("log_at", 5.0), factor("reoa", None),
                                       factor("dsri__missing", None)], t, 2014, 5.0, 0)
    old = peers.compare(t, [{"feature": "bm", "label": "b", "value": 10.0}], 2014, 5.0, 0)
    stats = side["values"]["bm"]["peer"]
    assert side["peers"]["peers"] == old["peers"] == 40  # the company itself is excluded
    assert stats["percentile"] == old["features"][0]["percentile"] and stats["median"] == old["features"][0]["peer_median"]
    assert stats["p10"] <= stats["p25"] <= stats["median"] <= stats["p75"] <= stats["p90"]
    assert side["values"]["log_at"]["peer"] is None and side["values"]["reoa"]["peer"] is None
    assert "dsri__missing" not in side["values"]


def test_too_few_peers_or_values_give_no_statistics():
    few = comparison.compare_company([factor("bm", 1.0)], table(10), 2014, 5.0, None)
    assert not few["peers"]["available"] and few["values"]["bm"]["peer"] is None and "Only 10" in few["peers"]["reason"]
    sparse = table(40)
    sparse.loc[sparse.index[:20], "bm"] = np.nan
    side = comparison.compare_company([factor("bm", 1.0)], sparse, 2014, 5.0, None)
    assert side["peers"]["available"] and side["values"]["bm"]["peer"] is None
    unknown = comparison.compare_company([factor("bm", 1.0)], table(40), None, 5.0, None)
    assert "fiscal year is unknown" in unknown["peers"]["reason"]


def ids(c, n):
    return ",".join(d["id"] for d in c.get("/demos").json()["companies"][:n])


def test_the_comparison_lists_every_feature_once_for_each_chosen_company(client):  # noqa: F811
    served = client.get("/system").json()["api"]["requests_served"]
    d = client.get("/compare", params={"ids": ids(client, 3)}).json()
    rows = client.get("/companies").json()["companies"]
    assert [c["id"] for c in d["companies"]] == [r["id"] for r in rows[:3]]
    assert sorted(f["feature"] for f in d["features"]) == sorted(ff.FEATURES)
    for company, row in zip(d["companies"], rows, strict=False):
        assert set(company["values"]) == set(ff.FEATURES) and company["history"] is None
        assert company["fusion_percentile"] == row["fusion_percentile"]
        assert not company["peers"]["available"]  # fictional examples have no fiscal year
    assert d["notes"] and client.get("/system").json()["api"]["requests_served"] == served


@pytest.mark.parametrize("bad", ["", "one", "one,one", ",".join("abcdefg")])
def test_the_number_of_companies_is_checked(client, bad):  # noqa: F811
    assert client.get("/compare", params={"ids": bad}).status_code == 422


def test_unknown_companies_and_thin_input_are_refused(client, monkeypatch):  # noqa: F811
    assert client.get("/compare", params={"ids": "nobody,else"}).status_code == 404
    full = {"id": "full", "name": "Full", **PAYLOAD}
    thin = {"id": "thin", "name": "Thin", "financial_features": {"at": 5.0}, "mda_text": PAYLOAD["mda_text"]}
    monkeypatch.setattr(api, "_demos", lambda: {"companies": [full, thin]})
    assert client.get("/compare", params={"ids": "full,thin"}).status_code == 422


def test_comparing_leaves_the_research_ledger_alone(client):  # noqa: F811
    before = LEDGER.read_bytes()
    assert client.get("/compare", params={"ids": ids(client, 2)}).status_code == 200
    assert LEDGER.read_bytes() == before
