"""The public demo must not save anything or show real companies, even if such files are present."""

import json

import api
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient


@pytest.fixture
def public(tmp_path, monkeypatch):
    """public_app over a made-up website and a made-up "real companies" file; no model is needed."""
    real = tmp_path / "real.json"
    real.write_text(json.dumps({"companies": [{"id": "real-x", "name": "Real X", "real": True}]}), encoding="utf-8")
    (tmp_path / "site").mkdir()
    (tmp_path / "site" / "index.html").write_text("<title>site</title>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("secret", encoding="utf-8")
    monkeypatch.setenv("VERITAS_PUBLIC", "1")  # restored afterwards, although importing public_app sets it
    monkeypatch.setenv("VERITAS_REAL_DEMOS", str(real))
    monkeypatch.setenv("VERITAS_SITE", str(tmp_path / "site"))
    monkeypatch.setenv("VERITAS_CASES", str(tmp_path / "cases.db"))
    monkeypatch.setenv("VERITAS_MODEL_PATH", str(tmp_path / "no-model.joblib"))
    import public_app

    with TestClient(public_app.app, base_url="http://localhost") as client:
        yield client, tmp_path


def test_cases_are_refused_even_for_a_local_host_name(public):
    client, tmp_path = public
    assert client.get("/api/cases").status_code == 403
    assert client.post("/api/cases", json={}).status_code == 403
    assert client.delete("/api/cases/1").status_code == 403
    assert not (tmp_path / "cases.db").exists()


def test_only_fictional_examples_and_no_company_rows(public):
    client, _ = public
    assert all(not c["real"] for c in client.get("/api/demos").json()["companies"])
    assert client.get("/api/profiles").status_code == 404
    assert "top_ranked" not in client.get("/api/evidence").text
    assert api._peer_table() is None


def test_website_and_limits(public):
    client, _ = public
    assert "site" in client.get("/").text and "site" in client.get("/companies/anything").text
    assert "secret" not in client.get("/..%2Fsecret.txt").text
    assert client.get("/assets/missing.js").status_code == 404
    assert client.get("/api/health").json()["status"] == "model_unavailable"
    assert client.post("/api/predict", content=b"x" * 3_000_001).status_code == 413


def test_local_use_is_unchanged(monkeypatch):
    monkeypatch.delenv("VERITAS_PUBLIC", raising=False)
    assert not api.public_demo()
    with pytest.raises(HTTPException):
        api.local_only(type("R", (), {"url": type("U", (), {"hostname": "example.com"})(), "method": "GET"})())
