"""API tests. A tiny synthetic ServingModel exercises the HTTP layer and validation quickly; the
integration tests at the bottom run the same checks against the real persisted artifact when it exists.
Nothing here scores the research test set or touches the evaluation ledger."""

import copy
import json
import os
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.feature_extraction.text import CountVectorizer, TfidfTransformer
from sklearn.linear_model import LogisticRegression

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import api  # noqa: E402
import financial_features as ff  # noqa: E402
from serving_model import ServingModel  # noqa: E402

LEDGER = HERE.parent / "evaluation" / "results" / "test_ledger.jsonl"
REAL = api.DEFAULT_MODEL
TERMS = ["revenue", "growth", "liquidity", "going concern", "may not", "restatement", "investigation", "customers"]
DEMO = json.loads(api.DEMO_PATH.read_text(encoding="utf-8"))["companies"][0]
PAYLOAD = {k: DEMO[k] for k in ("financial_features", "previous_year_features", "mda_text")}
RISKY = ("The Company may not be able to continue as a going concern and received an investigation notice regarding a restatement. "
         "Liquidity is limited, revenue growth was achieved only through aggressive terms with customers. ") * 8


class Stub:
    def __init__(self, mean, std):
        self.mean, self.std = mean, std

    def transform(self, v):
        return (np.asarray(v, dtype=float) - self.mean) / self.std


def synthetic_model() -> ServingModel:
    rng = np.random.default_rng(0)
    feats = pd.DataFrame(rng.lognormal(0, 0.5, (400, len(ff.FEATURES))), columns=ff.FEATURES)
    pre = ff.Preprocessor(scale=True).fit(feats, unchecked=True)
    x_fin = pre.transform(feats)
    y = (rng.random(400) < 0.2).astype(int)
    docs = [" ".join(rng.choice(TERMS + ["the", "company"], 40)) for _ in range(400)]
    vec = CountVectorizer(analyzer="word", ngram_range=(1, 2), lowercase=True, token_pattern=r"(?u)\b[a-z][a-z]+\b",
                          vocabulary=TERMS, dtype=np.float32)
    tfidf = TfidfTransformer(sublinear_tf=True).fit(vec.transform(docs))
    nlp = LogisticRegression().fit(tfidf.transform(vec.transform(docs)), y)
    nlp_s = nlp.decision_function(tfidf.transform(vec.transform(docs)))
    z = Stub(nlp_s.mean(), nlp_s.std())
    fin = LogisticRegression(max_iter=500).fit(x_fin, y)
    fus = LogisticRegression(max_iter=500).fit(np.column_stack([x_fin, z.transform(nlp_s)]), y)
    ref = {k: np.sort(rng.normal(0, 1, 500)) for k in ("financial", "nlp", "fusion")}
    model = ServingModel("synthetic-test", vec, np.array(TERMS), tfidf, nlp, pre, fin, z, fus, "features", ref)
    model.min_text_terms = 1  # the synthetic vocabulary has only 8 terms
    return model


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    path = tmp_path_factory.mktemp("m") / "m.joblib"
    joblib.dump(synthetic_model(), path)
    os.environ["VERITAS_MODEL_PATH"] = str(path)
    with TestClient(api.app) as c:
        yield c
    os.environ.pop("VERITAS_MODEL_PATH", None)


def same(a, b):
    """Responses are deterministic apart from the measured server time."""
    strip = lambda r: {k: v for k, v in r.json().items() if k != "timing_ms"}  # noqa: E731
    return strip(a) == strip(b)


def post(c, **over):
    body = copy.deepcopy(PAYLOAD)
    body.update(over)
    return c.post("/predict", json=body)


def test_health_and_demo_contain_no_predictions(client):
    h = client.get("/health").json()
    assert h["status"] == "ok" and h["model_loaded"] and h["model_version"] == "synthetic-test"
    demo = client.get("/demo").json()
    assert {"financial_features", "mda_text"} <= set(demo)
    assert not any("score" in k or "risk" in k for k in demo)


def test_predict_returns_the_documented_fields_and_is_deterministic(client):
    a, b = post(client), post(client)
    assert a.status_code == 200 and same(a, b)
    r = a.json()
    for key in ("financial_score", "nlp_score", "fusion_score", "risk_level", "top_financial_factors", "top_text_signals",
                "limitations", "model_agreement", "score_type", "warnings", "model_version"):
        assert key in r
    assert r["risk_level"] in {"Low", "Medium", "High"}
    assert 0 <= r["fusion_percentile"] <= 100
    assert "not a determination" in " ".join(r["limitations"])
    assert "uncalibrated" in r["score_type"]
    assert len(r["top_financial_factors"]) == 5


def test_output_responds_to_the_inputs_and_is_not_static(client):
    base = post(client).json()
    risky = post(client, mda_text=RISKY).json()
    assert risky["nlp_score"] != base["nlp_score"]
    assert any(s["term"] in TERMS for s in risky["top_text_signals"])
    fin = copy.deepcopy(PAYLOAD["financial_features"])
    fin["at"], fin["lt"] = fin["at"] * 5, fin["lt"] * 9
    changed = post(client, financial_features=fin).json()
    assert changed["financial_score"] != base["financial_score"]


def test_factor_contributions_sum_exactly_to_the_fusion_logit(client):
    model = api.app.state.model
    feats = ServingModel.features_from_items(PAYLOAD["financial_features"], PAYLOAD["previous_year_features"])
    s = model.score_features(feats, [PAYLOAD["mda_text"]])
    coef = model.fusion_model.coef_[0]
    total = float((coef[:-1] * s["x_fin"][0]).sum() + coef[-1] * s["z_nlp"][0] + model.fusion_model.intercept_[0])
    assert total == pytest.approx(float(s["fusion"][0]))


def test_revt_is_an_alias_for_sale(client):
    fin = {k: v for k, v in PAYLOAD["financial_features"].items() if k != "sale"}
    fin["revt"] = PAYLOAD["financial_features"]["sale"]
    assert same(post(client, financial_features=fin), post(client))


def test_missing_previous_year_still_scores_and_warns_about_imputation(client):
    r = post(client, previous_year_features=None).json()
    assert any("could not be computed" in w for w in r["warnings"])


def refused_fields(r):
    assert r.status_code == 422 and "score" not in r.text and "risk_level" not in r.text
    detail = r.json()["detail"]
    assert all(d["type"] == "insufficient_input" and "no risk level" in d["msg"] for d in detail)
    return {d["loc"][-1] for d in detail}


def test_too_few_financial_items_get_no_risk_level(client):
    r = post(client, financial_features={"at": 1000.0, "sale": 500.0, "rect": 80.0, "lt": 200.0}, previous_year_features=None)
    assert refused_fields(r) == {"financial_features"}


def test_a_full_current_year_alone_is_enough(client):
    assert post(client, previous_year_features=None).status_code == 200


def test_text_with_no_known_terms_gets_no_risk_level(client):
    assert refused_fields(post(client, mda_text="zzqx blorf wibble " * 40)) == {"mda_text"}


def test_both_shortfalls_are_reported_together(client):
    r = post(client, financial_features={"at": 100.0}, previous_year_features=None, mda_text="zzqx blorf wibble " * 40)
    assert refused_fields(r) == {"financial_features", "mda_text"}


@pytest.mark.parametrize("patch", [
    {"financial_features": {"sale": 5.0}},                      # total assets missing
    {"financial_features": {"at": -4.0}},                       # non-positive assets
    {"financial_features": {"at": 100.0, "bogus": 1.0}},        # unknown item
    {"financial_features": {"at": "abc"}},                      # not a number
    {"mda_text": "too short"},
    {"mda_text": "1234 5678 " * 100},                           # no ordinary words
    {"mda_text": 12345},                                        # wrong type
    {"supplied_ratios": {"nope": 1.0}},
])
def test_bad_input_is_a_422_not_a_crash(client, patch):
    assert post(client, **patch).status_code == 422


def test_missing_body_fields_are_rejected(client):
    assert client.post("/predict", json={"mda_text": PAYLOAD["mda_text"]}).status_code == 422
    assert client.post("/predict", json={}).status_code == 422


def test_control_characters_in_text_are_cleaned(client):
    r = post(client, mda_text=PAYLOAD["mda_text"].replace(" ", " \x00 ", 20))
    assert r.status_code == 200


def test_demos_are_fictional_inputs_only_and_all_score(client):
    d = client.get("/demos").json()
    assert len(d["companies"]) >= 10 and "fictional" in d["disclaimer"]
    for co in d["companies"]:
        assert {"id", "name", "description", "financial_features", "mda_text"} <= set(co)
        assert co["real"] or "synthetic" in co["name"]
        assert not {"label", "misstate"} & set(co)
        assert not any("score" in k or "risk" in k for k in co)
        body = {k: co[k] for k in ("financial_features", "previous_year_features", "mda_text", "supplied_ratios") if k in co}
        assert client.post("/predict", json=body).status_code == 200


def test_real_companies_are_listed_first_only_when_their_local_file_exists(client, tmp_path, monkeypatch):
    monkeypatch.setenv("VERITAS_REAL_DEMOS", str(tmp_path / "missing.json"))
    plain = client.get("/demos").json()
    assert not any(c["real"] for c in plain["companies"]) and "real_note" not in plain
    real = {"companies": [{"id": "real-x", "name": "Example Real Co", "real": True, "fiscal_year": 2013, "description": "d", "tags": ["real filing"],
                           "financial_features": PAYLOAD["financial_features"], "mda_text": PAYLOAD["mda_text"]}]}
    path = tmp_path / "real.json"
    path.write_text(json.dumps(real), encoding="utf-8")
    monkeypatch.setenv("VERITAS_REAL_DEMOS", str(path))
    both = client.get("/demos").json()
    assert both["companies"][0]["id"] == "real-x" and both["companies"][0]["real"] is True
    assert len(both["companies"]) == len(plain["companies"]) + 1 and "not an accusation" in both["real_note"]


def test_trace_and_timing_describe_what_the_request_did(client):
    r = post(client).json()
    t = r["trace"]
    assert t["financial_features_total"] == len(ff.FEATURES) and t["previous_year_supplied"] is True
    assert 0 <= t["vocabulary_terms_matched"] <= t["vocabulary_size"] and t["text_characters"] == len(PAYLOAD["mda_text"].strip())
    assert r["timing_ms"] > 0


def test_system_endpoint_reports_the_pipeline_and_counts_requests(client):
    before = client.get("/system").json()["api"]["requests_served"]
    post(client)
    s = client.get("/system").json()
    assert s["api"]["requests_served"] == before + 1 and s["api"]["last_predict_ms"] is not None
    assert s["model"]["version"] == "synthetic-test" and len(s["pipeline"]) >= 5
    assert any("is stored" in n for n in s["notes"])


def test_evidence_endpoint_serves_the_saved_analysis_and_404s_when_missing(client, tmp_path, monkeypatch):
    r = client.get("/evidence")
    assert r.status_code == 200
    d = r.json()
    assert d["scored_anything"] is False and {"test", "late"} <= set(d["periods"]) and "reliability" in d["periods"]["test"]["models"]["fusion"]
    monkeypatch.setattr(api, "RESULTS_DIR", tmp_path)
    assert client.get("/evidence").status_code == 404


def test_unavailable_model_is_reported_not_hidden(tmp_path, monkeypatch):
    monkeypatch.setenv("VERITAS_MODEL_PATH", str(tmp_path / "missing.joblib"))
    with TestClient(api.app) as c:
        h = c.get("/health").json()
        assert h["status"] == "model_unavailable" and h["error"]
        assert post(c).status_code == 503


def test_api_never_touches_the_research_ledger(client):
    before = LEDGER.read_bytes() if LEDGER.exists() else None
    post(client)
    post(client, mda_text=RISKY)
    assert (LEDGER.read_bytes() if LEDGER.exists() else None) == before
    src = (HERE / "api.py").read_text(encoding="utf-8") + (HERE / "serving_model.py").read_text(encoding="utf-8")
    assert "score_once" not in src and "EvaluationLedger" not in src


# ------------------------------------------------------------------ real persisted artifact
real = pytest.mark.skipif(not REAL.exists(), reason="run build_artifact.py to create the real artifact")


@pytest.fixture(scope="module")
def real_client():
    os.environ.pop("VERITAS_MODEL_PATH", None)
    with TestClient(api.app) as c:
        yield c


@real
def test_real_model_demo_runs_and_is_deterministic(real_client):
    assert real_client.get("/health").json()["model_loaded"]
    a, b = post(real_client), post(real_client)
    assert a.status_code == 200 and same(a, b)
    r = a.json()
    assert r["model_version"] == "veritas-fusion-v1" and r["top_text_signals"] and r["top_financial_factors"]


@real
def test_real_model_scores_the_high_band_examples_high_and_the_ordinary_ones_lower(real_client):
    companies = real_client.get("/demos").json()["companies"]
    companies = [c for c in companies if not c["real"]]
    assert len(companies) >= 15
    levels = {}
    for co in companies:
        body = {k: co[k] for k in ("financial_features", "previous_year_features", "mda_text", "supplied_ratios") if k in co}
        levels[co["id"]] = real_client.post("/predict", json=body).json()["risk_level"]
    high_band = [i for i in levels if i.startswith("high-")]
    assert len(high_band) >= 5 and sum(levels[i] == "High" for i in high_band) >= 4
    assert {levels[i] for i in levels if not i.startswith(("high-", "real-"))} <= {"Low", "Medium"}


@real
@pytest.mark.skipif(not api.Path(api.HERE.parent / "data" / "processed" / "demo" / "real_companies.json").exists(), reason="run make_real_companies.py")
def test_real_company_filings_score_through_the_real_models_without_labels(real_client):
    companies = [c for c in real_client.get("/demos").json()["companies"] if c["real"]]
    assert len(companies) >= 10
    for co in companies:
        assert co["fiscal_year"] in (2012, 2013, 2014) and "label" not in co and "misstate" not in co
        body = {k: co[k] for k in ("financial_features", "previous_year_features", "mda_text", "supplied_ratios") if k in co}
        r = real_client.post("/predict", json=body)
        assert r.status_code == 200 and r.json()["trace"]["financial_features_imputed"] <= 6


@real
def test_real_model_responds_to_inputs(real_client):
    base = post(real_client).json()
    risky = post(real_client, mda_text=PAYLOAD["mda_text"] + " " + RISKY).json()  # RISKY alone has too few known terms
    assert risky["nlp_score"] != base["nlp_score"] and risky["fusion_score"] != base["fusion_score"]
    fin = copy.deepcopy(PAYLOAD["financial_features"])
    fin["at"] = fin["at"] * 0.01
    small = post(real_client, financial_features=fin).json()
    assert small["financial_score"] != base["financial_score"]


@real
def test_real_model_refuses_near_empty_input_with_its_default_minimums(real_client):
    model = api.app.state.model
    assert (model.min_financial_features, model.min_text_terms) == (25, 100)
    r = post(real_client, financial_features={"at": 100.0}, previous_year_features=None,
             mda_text="revenue increased during the year " * 10)
    assert refused_fields(r) == {"financial_features", "mda_text"}


@real
def test_real_artifact_records_equivalence_with_the_research_pipeline():
    meta = json.loads(REAL.with_suffix(".json").read_text())
    assert meta["equivalence_with_research_pipeline"]["max_abs_diff"] < 1e-6
    assert meta["ledger_touched"] is False and meta["fit_set"]["stage"] == "final"
