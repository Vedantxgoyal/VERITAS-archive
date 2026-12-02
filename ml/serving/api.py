"""VERITAS prediction API (research demo).

    uvicorn api:app --port 8001          (from ml/serving)

Loads the persisted, already-fitted pipeline once at startup (built by `build_artifact.py`) and answers
`POST /predict`. It never fits a model, never scores the research test set and never touches the
evaluation ledger. It stores nothing unless the user saves a case (a local file; see cases.py). The model path can be set with VERITAS_MODEL_PATH.
"""

import hashlib
import json
import logging
import math
import os
import platform
import re
import sys
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

import joblib
import pandas as pd
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import serving_model  # noqa: E402,F401  (imported so joblib can unpickle ServingModel)
import ask  # noqa: E402
import casefile  # noqa: E402
import cases  # noqa: E402
import comparison  # noqa: E402
import evidence as evidence_mod  # noqa: E402  (`evidence` is also a route name below)
import monitor  # noqa: E402
import overview  # noqa: E402
import peers  # noqa: E402
import profiles  # noqa: E402
import research  # noqa: E402

log = logging.getLogger("veritas.api")
DEFAULT_MODEL = HERE.parent / "data" / "processed" / "models" / "veritas_fusion_v1.joblib"
DEMO_PATH = HERE / "demo_companies.json"
RESULTS_DIR = HERE.parent / "evaluation" / "results"
MANIFESTS_DIR = HERE.parent / "dataset" / "manifests"
V2_REPORT = HERE.parent / "dataset" / "v2" / "count_report.json"
ASK_RESULTS = HERE / "ask_eval" / "results.json"
MIN_TEXT_CHARS, MAX_TEXT_CHARS, MIN_WORDS = 200, 2_000_000, 30


def public_demo() -> bool:
    """True on a hosted copy that anyone can open (VERITAS_PUBLIC=1): fictional examples only, nothing saved,
    and nothing that points at a real company."""
    return os.environ.get("VERITAS_PUBLIC") == "1"

ITEM_DOC = {
    "at": "Total assets", "sale": "Net sales / revenue", "act": "Current assets", "ap": "Accounts payable",
    "ceq": "Common equity", "che": "Cash and equivalents", "cogs": "Cost of goods sold", "csho": "Shares outstanding (millions)",
    "dlc": "Debt in current liabilities", "dltis": "Long-term debt issuance", "dltt": "Long-term debt", "dp": "Depreciation",
    "ib": "Income before extraordinary items", "invt": "Inventories", "ivao": "Other investments and advances",
    "ivst": "Short-term investments", "lct": "Current liabilities", "lt": "Total liabilities", "ni": "Net income",
    "ppegt": "Gross PP&E", "pstk": "Preferred stock", "re": "Retained earnings", "rect": "Receivables", "sstk": "Stock sale",
    "txp": "Income taxes payable", "txt": "Income taxes", "xint": "Interest expense", "prcc_f": "Fiscal-year-end share price (US$)",
}
RATIO_NAMES = ["dch_wc", "ch_rsst", "dch_rec", "dch_inv", "soft_assets", "ch_cs", "ch_cm", "ch_roa", "issue", "bm", "dpi", "reoa", "EBIT", "ch_fcf"]


class Items(BaseModel):
    """Fundamentals in Compustat units (US$ millions; share price in US$). Unknown keys are rejected."""
    model_config = ConfigDict(extra="forbid")
    at: float | None = Field(None, gt=0, allow_inf_nan=False, description=ITEM_DOC["at"])
    sale: float | None = Field(None, allow_inf_nan=False, description=ITEM_DOC["sale"])
    revt: float | None = Field(None, allow_inf_nan=False, description="Alias for `sale` when `sale` is not given")
    act: float | None = Field(None, allow_inf_nan=False)
    ap: float | None = Field(None, allow_inf_nan=False)
    ceq: float | None = Field(None, allow_inf_nan=False)
    che: float | None = Field(None, allow_inf_nan=False)
    cogs: float | None = Field(None, allow_inf_nan=False)
    csho: float | None = Field(None, allow_inf_nan=False)
    dlc: float | None = Field(None, allow_inf_nan=False)
    dltis: float | None = Field(None, allow_inf_nan=False)
    dltt: float | None = Field(None, allow_inf_nan=False)
    dp: float | None = Field(None, allow_inf_nan=False)
    ib: float | None = Field(None, allow_inf_nan=False)
    invt: float | None = Field(None, allow_inf_nan=False)
    ivao: float | None = Field(None, allow_inf_nan=False)
    ivst: float | None = Field(None, allow_inf_nan=False)
    lct: float | None = Field(None, allow_inf_nan=False)
    lt: float | None = Field(None, allow_inf_nan=False)
    ni: float | None = Field(None, allow_inf_nan=False)
    ppegt: float | None = Field(None, allow_inf_nan=False)
    pstk: float | None = Field(None, allow_inf_nan=False)
    re: float | None = Field(None, allow_inf_nan=False)
    rect: float | None = Field(None, allow_inf_nan=False)
    sstk: float | None = Field(None, allow_inf_nan=False)
    txp: float | None = Field(None, allow_inf_nan=False)
    txt: float | None = Field(None, allow_inf_nan=False)
    xint: float | None = Field(None, allow_inf_nan=False)
    prcc_f: float | None = Field(None, allow_inf_nan=False)

    @model_validator(mode="after")
    def alias_revenue(self):
        if self.sale is None and self.revt is not None:
            self.sale = self.revt
        return self

    def items(self) -> dict:
        d = self.model_dump(exclude_none=True)
        d.pop("revt", None)
        return d


class PredictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    financial_features: Items
    previous_year_features: Items | None = Field(None, description="Same items for the previous fiscal year; enables the growth/index features")
    supplied_ratios: dict[str, float] | None = Field(None, description="Optional Bao et al. ratios; others are imputed")
    mda_text: str

    @field_validator("financial_features")
    @classmethod
    def need_assets(cls, v: Items):
        if v.at is None:
            raise ValueError("financial_features.at (total assets, US$ millions) is required")
        return v

    @field_validator("supplied_ratios")
    @classmethod
    def known_ratios(cls, v):
        if v is None:
            return v
        bad = [k for k in v if k not in RATIO_NAMES]
        if bad:
            raise ValueError(f"unknown ratio names: {bad}")
        if any(not math.isfinite(x) for x in v.values()):
            raise ValueError("ratios must be finite")
        return v

    @field_validator("mda_text")
    @classmethod
    def clean_text(cls, v: str):
        v = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", v).strip()
        if len(v) < MIN_TEXT_CHARS:
            raise ValueError(f"mda_text must have at least {MIN_TEXT_CHARS} characters")
        if len(v) > MAX_TEXT_CHARS:
            raise ValueError(f"mda_text is longer than {MAX_TEXT_CHARS:,} characters")
        if len(re.findall(r"[A-Za-z]{2,}", v)) < MIN_WORDS:
            raise ValueError(f"mda_text must contain at least {MIN_WORDS} words of ordinary text")
        return v


class Factor(BaseModel):
    feature: str
    label: str
    value: float | None
    standardised_value: float
    contribution: float
    direction: str


class Signal(BaseModel):
    term: str
    contribution: float
    direction: str


class Agreement(BaseModel):
    label: str
    percentile_gap: float
    note: str


class Trace(BaseModel):
    financial_features_total: int
    financial_features_imputed: int
    financial_features_clipped: int
    text_characters: int
    vocabulary_size: int
    vocabulary_terms_matched: int
    previous_year_supplied: bool
    ratios_supplied: int


class PredictResponse(BaseModel):
    financial_score: float
    nlp_score: float
    fusion_score: float
    financial_percentile: float
    nlp_percentile: float
    fusion_percentile: float
    score_type: str
    risk_level: str
    model_agreement: Agreement
    top_financial_factors: list[Factor]
    top_text_signals: list[Signal]
    text_contribution_to_fusion: float
    trace: Trace
    timing_ms: float = 0.0
    warnings: list[str]
    limitations: list[str]
    model_version: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    path = Path(os.environ.get("VERITAS_MODEL_PATH", DEFAULT_MODEL))
    app.state.model, app.state.error = None, None
    app.state.started, app.state.requests, app.state.last_ms, app.state.load_s = time.time(), 0, None, None
    app.state.timings = monitor.Requests()
    t0 = time.perf_counter()
    try:
        app.state.model = joblib.load(path)
        app.state.load_s = round(time.perf_counter() - t0, 2)
        app.state.path = path
        log.info("loaded %s", path)
    except Exception as exc:  # the service stays up and reports the problem
        app.state.error = f"{type(exc).__name__}: {exc}"
        log.error("model failed to load from %s: %s", path, app.state.error)
    yield


app = FastAPI(title="VERITAS prediction API", version="1.0.0", lifespan=lifespan,
              description="Research prototype: historical fraud-risk classification, not a determination of fraud.")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["*"])


@app.middleware("http")
async def time_requests(request: Request, call_next):
    """Keeps the timing and status of recent requests in memory for the status page."""
    t0, status = time.perf_counter(), 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        seen = getattr(app.state, "timings", None)
        if seen is not None:
            route = getattr(request.scope.get("route"), "path", "unknown address")
            seen.add(route, request.method, status, (time.perf_counter() - t0) * 1000)


@app.get("/health")
def health() -> dict:
    ok = app.state.model is not None
    out = {"status": "ok" if ok else "model_unavailable", "model_loaded": ok}
    if ok:
        out["model_version"] = app.state.model.version
    else:
        out["error"] = app.state.error
    return out


REAL_NOTE = ("Real companies are historical public filings (FY2012-2014) from the research dataset, never used to train, tune or test the models. "
             "The score is a statistical rank, not an accusation: it is driven mostly by company size, and the models discriminate only weakly.")


def _demos() -> dict:
    """Synthetic examples plus, when the local file exists, real public-company filings (listed first)."""
    data = json.loads(DEMO_PATH.read_text(encoding="utf-8"))
    for c in data["companies"]:
        c.setdefault("real", False)
    real_path = Path(os.environ.get("VERITAS_REAL_DEMOS", HERE.parent / "data" / "processed" / "demo" / "real_companies.json"))
    if real_path.exists() and not public_demo():
        data["companies"] = json.loads(real_path.read_text(encoding="utf-8"))["companies"] + data["companies"]
        data["real_note"] = REAL_NOTE
    return data


@app.get("/demos")
def demos() -> dict:
    """Fictional, synthetic example companies (inputs only; every result comes from /predict)."""
    return _demos()


@app.get("/demo")
def demo() -> dict:
    """The first synthetic example company (inputs only)."""
    first = _demos()["companies"][0]
    return {"label": first["name"] + ": synthetic demo, inputs only", **{k: first[k] for k in ("financial_features", "previous_year_features", "mda_text")}}


def _research_summary() -> dict | None:
    """Saved research results (read-only files; nothing is scored and the evaluation ledger is not read)."""
    try:
        a = json.loads((RESULTS_DIR / "fusion_text_analysis.json").read_text(encoding="utf-8"))
        out = {}
        for split in ("test", "late"):
            d = a["splits"][split]["pr_auc"]
            out[split] = {"pr_auc": {k: round(v["estimate"], 4) for k, v in d["models"].items()},
                          "fusion_minus_financial": {"delta": round(d["versus_baseline"]["fusion"]["delta"], 4),
                                                     "ci95": [round(x, 4) for x in d["versus_baseline"]["fusion"]["ci95"]]}}
        return out
    except Exception:
        return None


PIPELINE = [
    {"step": "Validate input", "detail": "Pydantic schema: numeric items in US$ millions, MD&A text 200+ characters"},
    {"step": "Financial features", "detail": "research feature code builds 49 features from the items (and previous year)"},
    {"step": "Input coverage", "detail": "no risk level unless enough features can be computed and enough text terms are known"},
    {"step": "Financial model", "detail": "winsorise, impute, standardise, then logistic regression (C=0.1)"},
    {"step": "Text model", "detail": "1-2-gram TF-IDF over a 50,000-term vocabulary, then logistic regression"},
    {"step": "Fusion", "detail": "logistic regression on financial features + out-of-fold-trained NLP score"},
    {"step": "Rank and explain", "detail": "percentile vs training-period scores; exact per-feature and per-term contributions"},
]


def _components() -> list[dict]:
    """Each part the app depends on, in its actual state, followed by what it does not include."""
    if public_demo():
        return _public_components()
    demo = HERE.parent / "data" / "processed" / "demo"
    place = lambda variable, default: Path(os.environ.get(variable, default))  # noqa: E731
    try:
        profile_part = _profiles()
        profile_state = (monitor.component("Company profiles", "ok", "Present, scored by the loaded model.") if profile_part["scores_current"]
                         else monitor.component("Company profiles", "unavailable", "Present, but scored by a different model, so scores are hidden."))
    except HTTPException:
        profile_state = monitor.component("Company profiles", "unavailable", "Not built on this computer. Run ml/serving/make_profiles.py.")
    loaded = app.state.model is not None
    return [
        monitor.component("Prediction API", "ok", "Answering this request."),
        monitor.component("Scoring models", "ok" if loaded else "unavailable",
                          f"Loaded: {app.state.model.version}." if loaded else "Not loaded; no filing can be scored."),
        monitor.case_storage(_cases_path()),
        monitor.data_file("Real example companies", place("VERITAS_REAL_DEMOS", demo / "real_companies.json"), "Run ml/serving/make_real_companies.py."),
        monitor.data_file("Peer table", place("VERITAS_PEERS", demo / "peers.csv.gz"), "Run ml/serving/make_peers.py."),
        profile_state,
        monitor.data_file("Calibration analysis", RESULTS_DIR / "calibration_error_analysis.json", "Run ml/modeling/calibration_analysis.py."),
        monitor.data_file("Saved research results", RESULTS_DIR / "fusion_text_results.json", "They are part of the repository."),
        monitor.data_file("Dataset manifest", MANIFESTS_DIR / "dataset_v1.json", "It is part of the repository."),
        *monitor.NOT_PART_OF_THIS_APP,
    ]


def _public_components() -> list[dict]:
    loaded = app.state.model is not None
    left_out = "Left out of the public demo."
    return [
        monitor.component("Prediction API", "ok", "Answering this request."),
        monitor.component("Scoring models", "ok" if loaded else "unavailable",
                          f"Loaded: {app.state.model.version}." if loaded else "Not loaded; no filing can be scored."),
        monitor.component("Saved investigations", "not_connected", "Nothing can be saved in the public demo."),
        *(monitor.component(name, "not_connected", left_out) for name in ("Real example companies", "Peer table", "Company profiles")),
        monitor.data_file("Calibration analysis", RESULTS_DIR / "calibration_error_analysis.json", "Run ml/modeling/calibration_analysis.py."),
        monitor.data_file("Saved research results", RESULTS_DIR / "fusion_text_results.json", "They are part of the repository."),
        monitor.data_file("Dataset manifest", MANIFESTS_DIR / "dataset_v1.json", "It is part of the repository."),
        *monitor.NOT_PART_OF_THIS_APP,
    ]


@app.get("/models")
def model_results() -> dict:
    """Saved research results by population and split. Nothing is scored and the test ledger is not read."""
    return research.models(RESULTS_DIR, MANIFESTS_DIR)


@app.get("/dataset")
def dataset_facts() -> dict:
    """Dataset, splits, leakage checks and open issues, from the saved manifests."""
    return research.dataset(MANIFESTS_DIR, V2_REPORT)


@app.get("/system")
def system() -> dict:
    """What is running: model artifact, pipeline, live counters and the saved research results."""
    m = app.state.model
    meta = {}
    if m is not None:
        side = Path(app.state.path).with_suffix(".json")
        if side.exists():
            meta = json.loads(side.read_text(encoding="utf-8"))
    return {
        "api": {"status": "ok" if m is not None else "model_unavailable", "python": platform.python_version(), "uptime_s": round(time.time() - app.state.started),
                "requests_served": app.state.requests, "last_predict_ms": app.state.last_ms, "model_load_s": app.state.load_s, "error": app.state.error},
        "model": None if m is None else {
            "version": m.version, "created_at": meta.get("created_at"), "artifact_bytes": meta.get("artifact_bytes"),
            "artifact_sha256": (meta.get("artifact_sha256") or "")[:16], "fit_set": meta.get("fit_set"), "sklearn": (meta.get("versions") or {}).get("sklearn"),
            "financial_features": len(serving_model.ff.FEATURES), "model_inputs": len(m.fin_pre.feature_names()), "vocabulary_terms": int(len(m.terms)),
            "fusion_form": m.form, "equivalence_check_max_abs_diff": (meta.get("equivalence_with_research_pipeline") or {}).get("max_abs_diff"),
            "oof": meta.get("oof")},
        "pipeline": PIPELINE,
        "research": _research_summary(),
        "components": _components(),
        "requests": app.state.timings.summary(),
        "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "notes": ["Inference only: no model is trained or updated by a request. "
                  + ("This public demo stores nothing you enter." if public_demo() else
                     "Nothing you enter is stored unless you save it as a case, which keeps it in a file on this computer."),
                  "Scores are logits, not probabilities. The research found weak discrimination; firm size explains a large part of it."],
    }


@app.get("/evidence")
def evidence() -> dict:
    """Calibration and error analysis of the frozen models (saved, read-only research results)."""
    path = RESULTS_DIR / "calibration_error_analysis.json"
    if not path.exists():
        raise HTTPException(404, detail="analysis not generated; run ml/modeling/calibration_analysis.py")
    saved = json.loads(path.read_text(encoding="utf-8"))
    return _without_company_rows(saved) if public_demo() else saved


def _without_company_rows(value):
    """The saved analysis without its lists of highest-ranked research companies (identified by gvkey)."""
    if isinstance(value, dict):
        return {k: _without_company_rows(v) for k, v in value.items() if k != "top_ranked"}
    if isinstance(value, list):
        return [_without_company_rows(v) for v in value]
    return value


def _matching_demo(req: PredictRequest) -> dict | None:
    """The example company whose inputs are exactly those sent. Names, years and filing references come only
    from this server-side match, never from the request."""
    def given(c: dict) -> PredictRequest | None:
        keys = ("financial_features", "previous_year_features", "supplied_ratios", "mda_text")
        try:
            return PredictRequest(**{k: c[k] for k in keys if c.get(k) is not None})
        except ValueError:
            return None

    def same(other: PredictRequest | None) -> bool:
        if other is None or other.mda_text != req.mda_text:
            return False
        prev = lambda r: r.previous_year_features.items() if r.previous_year_features else {}  # noqa: E731
        return (other.financial_features.items() == req.financial_features.items() and prev(other) == prev(req)
                and (other.supplied_ratios or {}) == (req.supplied_ratios or {}))

    return next((c for c in _demos()["companies"] if same(given(c))), None)


def _peer_table():
    path = Path(os.environ.get("VERITAS_PEERS", HERE.parent / "data" / "processed" / "demo" / "peers.csv.gz"))
    if public_demo() or not path.exists():
        return None
    key = (str(path), path.stat().st_mtime_ns)
    if getattr(app.state, "peer_key", None) != key:
        app.state.peer_table, app.state.peer_key = pd.read_csv(path), key
    return app.state.peer_table


def _insufficient(exc: serving_model.InsufficientInput) -> HTTPException:
    """Same shape as a validation error, with no score."""
    return HTTPException(422, detail=[{"type": "insufficient_input", "loc": ["body", field], "msg": message}
                                      for field, message in exc.problems])


def _source(req: PredictRequest, demo: dict | None) -> dict:
    """Where the inputs came from, taken only from a server-side match with an example."""
    if demo is None:
        company, description = "Unnamed company", "Entered or edited by the user; not verified against any filing."
    else:
        company = demo["name"]
        description = "Real historical filing from the research dataset." if demo.get("real") else "Fictional, synthetic example."
    return {"company": company, "description": description, "fiscal_year": (demo or {}).get("fiscal_year"),
            "filing": (demo or {}).get("filing"), "text_characters": len(req.mda_text),
            "text_sha256": hashlib.sha256(req.mda_text.encode()).hexdigest()}


def _investigate(req: PredictRequest) -> dict:
    result = predict(req)  # same validation, refusal and scores as /predict
    model = app.state.model
    previous = req.previous_year_features.items() if req.previous_year_features else None
    try:
        feats = model.features_from_items(req.financial_features.items(), previous, req.supplied_ratios)
        scored = model.score_features(feats, [req.mda_text])
        factors = evidence_mod.financial_detail(model, scored, feats)
        demo = _matching_demo(req)
        source = _source(req, demo)
        filing, year = source["filing"], source["fiscal_year"]
        side = Path(app.state.path).with_suffix(".json")
        meta = json.loads(side.read_text(encoding="utf-8")) if side.exists() else {}
        investigation = {
            "source": source,
            "reasons": evidence_mod.reason_groups(model, scored, factors),
            "factors": factors,
            "passages": evidence_mod.passage_attribution(model, scored, req.mda_text),
            "peers": peers.compare(_peer_table() if year is not None else None, factors, year, float(feats.iloc[0]["log_at"]),
                                   (filing or {}).get("gvkey")),
            "artifact_sha256": meta.get("artifact_sha256"),
            "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
    except Exception:
        log.exception("investigation failed")
        raise HTTPException(500, detail="investigation failed; see server log") from None
    return {"result": result, "investigation": investigation}


@app.post("/investigate")
def investigate(req: PredictRequest) -> dict:
    """The prediction plus its evidence: reason groups, factors, passages and peers. Nothing is stored."""
    return _investigate(req)


@app.post("/passages")
def passages(req: PredictRequest) -> dict:
    """The analysed filing text with every passage position and the places of its most influential terms.
    Positions refer to the returned text, which is the input after cleaning. Nothing is stored."""
    model = app.state.model
    if model is None:
        raise HTTPException(503, detail=f"model unavailable: {app.state.error}")
    previous = req.previous_year_features.items() if req.previous_year_features else None
    try:
        feats = model.features_from_items(req.financial_features.items(), previous, req.supplied_ratios)
        model.check_coverage(feats, req.mda_text)  # same refusal as /predict
        scored = model.score_features(feats, [req.mda_text])
        index = evidence_mod.passage_index(model, scored, req.mda_text)
    except serving_model.InsufficientInput as exc:
        raise _insufficient(exc) from None
    except Exception:
        log.exception("passage index failed")
        raise HTTPException(500, detail="passage index failed; see server log") from None
    return {"text": req.mda_text, "source": _source(req, _matching_demo(req)), **index}


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request: PredictRequest
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]


@app.post("/ask")
def ask_filing(q: Question) -> dict:
    """Passages of the filing that share the question's words, or why none are given. Uses no model, writes
    no answer and stores nothing."""
    try:
        found = ask.search(q.request.mda_text, q.question)
    except Exception:
        log.exception("search failed")
        raise HTTPException(500, detail="search failed; see server log") from None
    return {**found, "source": _source(q.request, _matching_demo(q.request))}


@app.get("/ask/evaluation")
def ask_evaluation() -> dict:
    """The saved results of the question set, and whether they still describe the current search."""
    try:
        saved = json.loads(ASK_RESULTS.read_text(encoding="utf-8"))
        current = hashlib.sha256((HERE / "ask.py").read_text(encoding="utf-8").encode()).hexdigest()
    except (OSError, ValueError):
        raise HTTPException(404, detail="the search has not been evaluated; run ml/serving/ask_eval/evaluate.py") from None
    return {**{k: saved[k] for k in ("run_at", "verified_by", "summary")}, "current": saved["search_sha256"] == current}


@app.post("/casefile", response_class=HTMLResponse)
def case_file(req: PredictRequest) -> HTMLResponse:
    """The same investigation as a printable, self-contained HTML page. Nothing is stored."""
    return HTMLResponse(casefile.render(_investigate(req)))


def _artifact_sha() -> str | None:
    if app.state.model is None:
        return None
    side = Path(app.state.path).with_suffix(".json")
    return json.loads(side.read_text(encoding="utf-8")).get("artifact_sha256") if side.exists() else None


def _profiles() -> dict:
    if public_demo():
        raise HTTPException(404, detail="company histories are not part of the public demo")
    path = Path(os.environ.get("VERITAS_PROFILES", HERE.parent / "data" / "processed" / "demo" / "profiles.json"))
    data = profiles.load(path, _artifact_sha())
    if data is None:
        raise HTTPException(404, detail="company profiles are not built; run ml/serving/make_profiles.py")
    return data


@app.get("/profiles")
def profile_list() -> dict:
    data = _profiles()
    return {"companies": [{"id": c["id"], "name": c["name"], "years": len(c["years"]),
                           "first_year": c["years"][0]["fiscal_year"], "last_year": c["years"][-1]["fiscal_year"]}
                          for c in data["companies"] if c["years"]]}


@app.get("/profiles/{company_id}")
def profile(company_id: str) -> dict:
    data = _profiles()
    company = next((c for c in data["companies"] if c["id"] == company_id), None)
    if company is None:
        raise HTTPException(404, detail="unknown company")
    years = [{**y, "period": overview.period_of(y["fiscal_year"])} for y in company["years"]]
    return {**company, "years": years, "scores_current": data["scores_current"]}


def _example_request(company: dict) -> PredictRequest:
    keys = ("financial_features", "previous_year_features", "supplied_ratios", "mda_text")
    return PredictRequest(**{k: company[k] for k in keys if company.get(k) is not None})


def _score_example(company: dict) -> dict:
    """The list entry for one example. Calls the model directly, so listing is not counted as a prediction served."""
    model, result, reason = app.state.model, None, None
    if model is None:
        reason = "The model is not loaded."
    else:
        try:
            req = _example_request(company)
            previous = req.previous_year_features.items() if req.previous_year_features else None
            result = model.predict(req.financial_features.items(), req.mda_text, previous, req.supplied_ratios)
        except serving_model.InsufficientInput:
            reason = "Too little input to give a score."
        except Exception:
            log.exception("could not score example %s", company.get("id"))
            reason = "This example could not be scored."
    return overview.company_row(company, result, reason)


def _company_rows() -> list[dict]:
    """All example companies with their rank, computed once per model and set of examples."""
    companies = _demos()["companies"]
    key = (id(app.state.model), hashlib.sha256(json.dumps(companies, sort_keys=True).encode()).hexdigest())
    if getattr(app.state, "rows_key", None) != key:
        app.state.rows, app.state.rows_key = [_score_example(c) for c in companies], key
    return app.state.rows


@app.get("/companies")
def company_list() -> dict:
    """The example companies for search. No research dataset row is scored."""
    return {"companies": _company_rows()}


@app.get("/companies/{company_id}/investigation")
def company_investigation(company_id: str) -> dict:
    """One example company with its inputs, result and evidence. Nothing is stored."""
    company = next((c for c in _demos()["companies"] if c["id"] == company_id), None)
    if company is None:
        raise HTTPException(404, detail="unknown company")
    req = _example_request(company)
    out = _investigate(req)
    row = overview.company_row(company, out["result"], None)
    return {"company": row, "request": req.model_dump(exclude_none=True), **out}


def local_only(request: Request) -> None:
    """Saved cases are private: answer only requests addressed to this computer (blocks DNS rebinding),
    and require JSON for writes so another web page cannot send one without a CORS preflight."""
    if public_demo():
        raise HTTPException(403, detail="saved cases are not available in the public demo")
    allowed = {"localhost", "127.0.0.1", "::1", "testserver", os.environ.get("VERITAS_HOST", "127.0.0.1")}
    if request.url.hostname not in allowed:
        raise HTTPException(403, detail="saved cases are available only on this computer")
    if request.method in ("POST", "PATCH") and not request.headers.get("content-type", "").startswith("application/json"):
        raise HTTPException(415, detail="send JSON")


Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Notes = Annotated[str, StringConstraints(max_length=20_000)]
EvidenceNote = Annotated[str, StringConstraints(max_length=2_000)]
MAX_QUOTE_CHARS = 5_000


class NewCase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request: PredictRequest
    title: Title | None = None
    notes: Notes = ""


class CaseChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Title | None = None
    notes: Notes | None = None
    status: Literal["open", "in_review", "closed"] | None = None


def _cases_path() -> Path:
    return Path(os.environ.get("VERITAS_CASES", HERE.parent / "data" / "processed" / "cases" / "cases.db"))


def _with_model_check(case: dict) -> dict:
    sha = _artifact_sha()
    return {**case, "model_changed": sha is not None and case["snapshot"].get("artifact_sha256") not in (None, sha)}


case_routes = APIRouter(prefix="/cases", dependencies=[Depends(local_only)])


@case_routes.get("")
def case_list(text_sha256: str | None = None) -> dict:
    return {"cases": cases.listing(_cases_path(), text_sha256)}


@case_routes.post("", status_code=201)
def case_create(new: NewCase) -> dict:
    """Save a case. The result stored is computed here, never taken from the caller."""
    result = predict(new.request)  # same validation, refusal and scores as /predict
    demo = _matching_demo(new.request)
    company = demo["name"] if demo else "Unnamed company"
    snapshot = {k: result[k] for k in ("risk_level", "fusion_score", "fusion_percentile", "financial_percentile",
                                       "nlp_percentile", "warnings", "model_version")}
    snapshot |= {"fiscal_year": (demo or {}).get("fiscal_year"), "real": bool((demo or {}).get("real")),
                 "matched_example": demo is not None, "artifact_sha256": _artifact_sha()}
    saved = cases.create(_cases_path(), new.title or company, company, new.notes,
                         new.request.model_dump(exclude_none=True), snapshot)
    return _with_model_check(saved)


@case_routes.get("/{case_id}")
def case_get(case_id: int) -> dict:
    case = cases.get(_cases_path(), case_id)
    if case is None:
        raise HTTPException(404, detail="no such case")
    return _with_model_check(case)


@case_routes.patch("/{case_id}")
def case_update(case_id: int, change: CaseChange) -> dict:
    try:
        case = cases.update(_cases_path(), case_id, change.model_dump(exclude_none=True))
    except cases.CaseClosed:
        raise HTTPException(409, detail="this case is closed; reopen it before editing") from None
    if case is None:
        raise HTTPException(404, detail="no such case")
    return _with_model_check(case)


@case_routes.delete("/{case_id}", status_code=204)
def case_delete(case_id: int) -> None:
    if not cases.delete(_cases_path(), case_id):
        raise HTTPException(404, detail="no such case")


class NewEvidence(BaseModel):
    """A passage by position. The quoted words are always cut by the server from the case's own text."""
    model_config = ConfigDict(extra="forbid")
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    text_sha256: str
    note: EvidenceNote = ""


class EvidenceChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: EvidenceNote


def _case_or_404(case_id: int) -> dict:
    case = cases.get(_cases_path(), case_id)
    if case is None:
        raise HTTPException(404, detail="no such case")
    return case


def _closed() -> HTTPException:
    return HTTPException(409, detail="this case is closed; reopen it before editing")


@case_routes.get("/{case_id}/evidence")
def evidence_list(case_id: int) -> dict:
    _case_or_404(case_id)
    return {"evidence": cases.evidence(_cases_path(), case_id)}


@case_routes.post("/{case_id}/evidence", status_code=201)
def evidence_add(case_id: int, new: NewEvidence) -> dict:
    text = _case_or_404(case_id)["request"]["mda_text"]
    sha = hashlib.sha256(text.encode()).hexdigest()
    if new.text_sha256 != sha:
        raise HTTPException(409, detail="this passage is from a different text than the one the case was saved with")
    if not new.start < new.end <= len(text) or new.end - new.start > MAX_QUOTE_CHARS or not text[new.start : new.end].strip():
        raise HTTPException(422, detail=[{"loc": ["body", "start"], "msg": f"choose up to {MAX_QUOTE_CHARS:,} characters inside the case's text"}])
    try:
        item = cases.add_evidence(_cases_path(), case_id, new.start, new.end, text[new.start : new.end], sha, new.note)
    except cases.CaseClosed:
        raise _closed() from None
    except cases.DuplicateEvidence:
        raise HTTPException(409, detail="this passage is already in the case") from None
    except cases.EvidenceLimit:
        raise HTTPException(409, detail=f"a case holds at most {cases.MAX_EVIDENCE} passages") from None
    if item is None:
        raise HTTPException(404, detail="no such case")
    return item


@case_routes.patch("/{case_id}/evidence/{evidence_id}")
def evidence_update(case_id: int, evidence_id: int, change: EvidenceChange) -> dict:
    try:
        item = cases.update_evidence(_cases_path(), case_id, evidence_id, change.note)
    except cases.CaseClosed:
        raise _closed() from None
    if item is None:
        raise HTTPException(404, detail="no such evidence in this case")
    return item


@case_routes.delete("/{case_id}/evidence/{evidence_id}", status_code=204)
def evidence_remove(case_id: int, evidence_id: int) -> None:
    try:
        removed = cases.remove_evidence(_cases_path(), case_id, evidence_id)
    except cases.CaseClosed:
        raise _closed() from None
    if not removed:
        raise HTTPException(404, detail="no such evidence in this case")


@case_routes.get("/{case_id}/events")
def event_list(case_id: int) -> dict:
    _case_or_404(case_id)
    return {"events": cases.events(_cases_path(), case_id)}


@case_routes.post("/{case_id}/report", response_class=HTMLResponse)
def case_report(case_id: int) -> HTMLResponse:
    """A printable report of the case, computed now from its saved inputs. Adds a timeline entry."""
    case = _with_model_check(_case_or_404(case_id))
    req = PredictRequest(**case["request"])
    investigation = _investigate(req)
    quoted = cases.evidence(_cases_path(), case_id)
    if quoted:
        model = app.state.model
        previous = req.previous_year_features.items() if req.previous_year_features else None
        feats = model.features_from_items(req.financial_features.items(), previous, req.supplied_ratios)
        index = evidence_mod.passage_index(model, model.score_features(feats, [req.mda_text]), req.mda_text)
        by_span = {(p["start"], p["end"]): p for p in index["passages"]}
        quoted = [{**item, "passage": by_span.get((item["start"], item["end"]))} for item in quoted]
    demo = _matching_demo(req)
    kind = "user" if demo is None else ("real" if demo.get("real") else "fictional")
    cases.record_report(_cases_path(), case_id)
    return HTMLResponse(casefile.render(investigation, case={
        **case, "evidence": quoted, "events": cases.events(_cases_path(), case_id), "source_kind": kind, "pipeline": PIPELINE}))


@app.post("/predict", response_model=PredictResponse)
def predict(req: PredictRequest) -> dict:
    model = app.state.model
    if model is None:
        raise HTTPException(503, detail=f"model unavailable: {app.state.error}")
    try:
        t0 = time.perf_counter()
        out = model.predict(req.financial_features.items(), req.mda_text,
                            req.previous_year_features.items() if req.previous_year_features else None, req.supplied_ratios)
        out["timing_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        app.state.requests += 1
        app.state.last_ms = out["timing_ms"]
        return out
    except serving_model.InsufficientInput as exc:
        raise _insufficient(exc) from None
    except Exception:
        log.exception("prediction failed")
        raise HTTPException(500, detail="prediction failed; see server log") from None


@app.get("/compare")
def compare_companies(ids: str) -> dict:
    """Two to six example companies side by side: ranks, every financial feature against each company's own
    peers, and multi-year profiles. Nothing is stored and no research dataset row is scored."""
    wanted = [i for i in dict.fromkeys(ids.split(",")) if i]
    if not comparison.MIN_COMPANIES <= len(wanted) <= comparison.MAX_COMPANIES:
        raise HTTPException(422, detail=[{"loc": ["query", "ids"],
                                          "msg": f"choose {comparison.MIN_COMPANIES} to {comparison.MAX_COMPANIES} different companies"}])
    examples = {c["id"]: c for c in _demos()["companies"]}
    if unknown := [i for i in wanted if i not in examples]:
        raise HTTPException(404, detail=f"unknown company: {unknown[0]}")
    model = app.state.model
    if model is None:
        raise HTTPException(503, detail=f"model unavailable: {app.state.error}")
    try:
        profile_data = _profiles()
    except HTTPException:
        profile_data = None
    rows = {r["id"]: r for r in _company_rows()}
    out, labels = [], {}
    for company_id in wanted:
        company = examples[company_id]
        req = _example_request(company)
        previous = req.previous_year_features.items() if req.previous_year_features else None
        try:
            feats = model.features_from_items(req.financial_features.items(), previous, req.supplied_ratios)
            model.check_coverage(feats, req.mda_text)
            factors = evidence_mod.financial_detail(model, model.score_features(feats, [req.mda_text]), feats)
            sides = comparison.compare_company(factors, _peer_table() if company.get("fiscal_year") else None,
                                               company.get("fiscal_year"), float(feats.iloc[0]["log_at"]),
                                               (company.get("filing") or {}).get("gvkey"))
        except serving_model.InsufficientInput as exc:
            raise _insufficient(exc) from None
        except Exception:
            log.exception("comparison failed for %s", company_id)
            raise HTTPException(500, detail="comparison failed; see server log") from None
        for f in factors:
            if f["feature"] in sides["values"]:
                labels[f["feature"]] = {"feature": f["feature"], "label": f["label"], "category": f["category"]}
        profile = next((p for p in (profile_data or {}).get("companies", []) if p["id"] == company_id), None)
        history = None if profile is None else [{**y, "period": overview.period_of(y["fiscal_year"])} for y in profile["years"]]
        out.append({**rows[company_id], **sides, "history": history})
    order = {name: i for i, name in enumerate(evidence_mod.CATEGORY_ORDER)}
    features = sorted(labels.values(), key=lambda f: (order[f["category"]], f["label"]))
    return {"companies": out, "features": features, "notes": comparison.NOTES}


def overview_access(request: Request) -> None:
    """The overview includes saved case titles, so it is as private as /cases; the public demo has none to show."""
    if not public_demo():
        local_only(request)


@app.get("/overview", dependencies=[Depends(overview_access)])
def overview_summary() -> dict:
    """Figures for the opening page: examples, profile years and saved cases. Every count states its source."""
    rows = _company_rows()
    try:
        profile_data = _profiles()
    except HTTPException:
        profile_data = None
    saved = [] if public_demo() else cases.listing(_cases_path())
    recent = []
    for summary in saved[:5]:
        case = cases.get(_cases_path(), summary["id"])
        if case is not None:
            recent.append({**summary, "fiscal_year": case["snapshot"].get("fiscal_year")})
    model = app.state.model
    return {
        "model": {"loaded": model is not None, "version": None if model is None else model.version},
        "companies": {"total": len(rows), "real": sum(r["real"] for r in rows), "fictional": sum(not r["real"] for r in rows)},
        "distribution": None if model is None else overview.distribution(rows),
        "profiles": overview.profile_counts(profile_data),
        "cases": {**overview.case_counts(saved), "recent": recent},
    }


app.include_router(case_routes)  # after `predict`, which saving a case calls
