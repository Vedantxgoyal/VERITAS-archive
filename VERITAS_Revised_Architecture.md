# VERITAS — Revised Architecture & Roadmap (v2)

**Framing decision (locked):** VERITAS predicts and flags fraud risk. Every score is a *ranked, evidenced, versioned prediction against historical enforcement-linked outcomes* — never a legal or factual claim of fraud. This is the same standard commercial risk-scoring tools operate under. It is enforced structurally (Section 4, Section 9), not just in copy.

**Scope decision (locked):** Solo, 16 weeks, zero paid infrastructure. The original uploaded spec is a 6-person team's worth of platform work compressed into one person's timeline. This revision keeps every capability but sequences it so the parts that determine whether the core claim is *true* (evaluation, ground truth, model comparison) are built and locked before the parts that make it *usable* (UI, RAG chat, monitoring dashboards). If week 16 arrives and something has to be cut, cut from the back of this document, never the front.

---

## 1. Product Definition

**What it is:** A fraud-risk prediction and investigation platform. Given a company/filing, it returns a risk score, a risk tier, the model version and evidence behind that score, and lets an analyst drill into the underlying financial ratios, NLP signals, and LLM-extracted red flags with citations back to source filings.

**What it is not:** A legal fraud determination tool, a real-time market surveillance system, or a general-purpose document chatbot with fraud as a theme.

**Core hypothesis tested:** A fused model combining financial ratios, classical NLP, embedding-based NLP, and LLM-extracted signals will provide incremental predictive value over financial-only baselines, measured using PR-AUC, Precision@K, Recall@K, and Lift@K on an untouched temporal test set. The hypothesis may be rejected — the research gate in Section 15 exists precisely to force an honest answer either way before the product is built around it.

---

## 2. What Changed From the Original Spec

| Area | Original spec | Revised |
|---|---|---|
| Team assumption | Implicitly multi-role (12 engineering disciplines) | Solo-buildable; roles collapsed into sequential phases |
| RAG scope | Full hybrid retrieval platform with 30-query eval, refusal paths, multi-hop questions | Kept, but scoped to one focused investigation feature, evaluated on ~20-30 locked queries, not treated as a second product |
| Frontend | 12-page app (dashboard, experiments, models, methodology, system, failure-analysis, etc.) | 6 pages covering the same information, consolidated |
| MLOps | Full registry + approval workflow + experiment tracking platform | A versioned Postgres table + JSON run manifests — same guarantees (immutability, reproducibility), 1/10th the build cost |
| CI/CD | Full build→test→Docker→deploy→health-check pipeline | Lint + type-check + test + build on every push; deploy step manual until product is stable |
| Evaluation rigor (Sections 19-30 of original) | Excellent, kept almost verbatim | **Unchanged — this is the part that was already right** |
| Auth | Full registration/JWT/rate-limiting/logout-invalidation | JWT + hashing + protected routes only; registration can be a seeded single-user account, not a full flow |
| Framing | Ambiguous — "predicts fraud" in Section 1, "never claim proof" in Section 23, contradicted each other | Resolved: prediction/detection language allowed everywhere, always paired with evidence + version + confidence interval |

---

## 3. System Architecture

```
                              VERITAS
                                 │
        ┌────────────────────────┼────────────────────────┐
        │                        │                         │
   DATA LAYER              MODEL LAYER                 SERVING LAYER
        │                        │                         │
   EDGAR ingest          Financial (M-Score,          FastAPI
   AAER ingest           Z-Score, GBM)                  │
   Ground-truth              │                       Auth (JWT)
   dataset builder       Classical NLP                   │
        │               (TF-IDF, hedging,            Prediction API
   PostgreSQL           readability, tone)                │
   + pgvector                 │                      RAG Investigation API
        │               Local LLM signals                 │
   Raw filing store      (Ollama, structured             React + TS
   (provenance-tagged)    JSON extraction)                 │
                                │                        User
                          Fusion Model
                                │
                          Risk Score + Tier
                                │
                       ┌────────┴────────┐
                       │                 │
                 Evaluation Store   Model Registry
                 (locked, versioned)  (versioned table)
```

**Data flow for one prediction:**
`filing → parsed sections → financial features + classical NLP features + embedding NLP features + LLM signals → fusion model → calibrated score → risk tier → stored prediction (versioned) → API response with evidence bundle`

---

## 4. Prediction Contract (enforces the framing decision structurally)

Every prediction response — API and UI — must include all of these fields, non-optional:

```json
{
  "risk_score": 0.0,
  "risk_tier": "low | elevated | high",
  "model_version": "string",
  "feature_version": "string",
  "dataset_version": "string",
  "evaluation_basis": "Historical association with SEC AAER-confirmed misstatements. Not a determination of fraud.",
  "top_contributing_signals": [ {"signal": "string", "direction": "string", "weight": 0.0} ],
  "prediction_timestamp": "ISO8601",
  "data_cutoff": "ISO8601"
}
```

If `evaluation_basis` cannot be rendered (e.g., a stripped-down internal call), the prediction must not be returned. This is the mechanism that keeps "detect fraud" honest without watering down the product pitch.

---

## 5. Technology Stack (zero-cost, unchanged in spirit from your original doc)

**Backend:** Python, FastAPI, Pydantic, SQLAlchemy 2.x, Alembic, structlog
**Database:** PostgreSQL + pgvector (single instance — no separate vector DB)
**Jobs:** Redis + arq — only for ingestion and LLM-extraction batch jobs, not request-path
**ML:** scikit-learn, XGBoost/LightGBM, sentence-transformers; PyTorch/HF transformers only if a specific ablation needs them (don't add a transformer fine-tune step you can't justify with a hypothesis)
**LLM:** Ollama, model selected after hardware inspection (see Section 6) — run this check before writing any LLM code
**RAG:** pgvector + Postgres full-text search + local cross-encoder reranker + Ollama
**Frontend:** React, TypeScript, Vite, Tailwind, shadcn/ui, TanStack Query, Recharts
**Infra:** Docker Compose, GitHub Actions (free tier), Git

No change from your zero-cost constraint list — it was correct. The only thing being cut is *how much product* sits on top of it.

---

## 6. Hardware Check (do this before Phase 2 — 30 minutes, non-negotiable)

Run once, document the result in `MODEL_CARD.md`, and pick models from it:

- CPU cores, RAM, GPU presence, VRAM, free disk
- Selection procedure (don't pre-lock a specific model in this document):
  ```
  Hardware inspection
          ↓
  Candidate local models (e.g. llama3.2:3b, qwen2.5:3b, phi3:mini — whatever fits the hardware)
          ↓
  20-example structured-extraction pilot
          ↓
  Validity + consistency + latency check
          ↓
  Select model
          ↓
  Freeze model version + prompt version for the full run
  ```
  The named models are examples of the size class to consider, not a decision made in advance of the hardware check and pilot.
- Candidate embedding model: `all-MiniLM-L6-v2` (fast, CPU-friendly, well-proven for retrieval) unless hardware supports something larger
- Candidate reranker: `cross-encoder/ms-marco-MiniLM-L-6-v2` (matches your DocSage choice — reuse the code)

If your machine can't run even the smallest model at acceptable latency for a batch job (hours, not seconds, is fine for offline signal extraction), fall back to running LLM extraction as a slower background batch overnight rather than downgrading the model further — batch latency doesn't matter for this use case since predictions aren't real-time-critical.

---

## 7. Ground Truth & Data Layer (unchanged from original — this was correct)

```
AAER → Company → CIK → Enforcement Event → Misstatement Event → Firm-Year Label
```

- Positive class: AAER-confirmed misstatement firm-years
- Negative class: matched controls (same SIC code, size band, fiscal year, exchange) — matching happens using only information available as of the control period, no hindsight
- Mandatory validation before any modeling: duplicate firm-years, conflicting labels, temporal leakage, control contamination, missing CIK, impossible dates, overlapping events
- Dataset is versioned (e.g., `dataset_v1`, `dataset_v2`) the moment any of the above validations changes it — never edit in place

Expected scale: roughly 1,000 usable firm-year misstatement events across four decades (per the Dechow/Ge/Larson/Sloan AAER dataset). Size the evaluation design (Section 10) around this — it's a small-N problem, not a big-data problem.

---

## 8. Model Layer

**Fusion hierarchy (explicit):**

```
                    VERITAS
                       │
             ┌─────────┼─────────┐
             │         │         │
             ▼         ▼         ▼
        FINANCIAL     NLP       LLM
             │         │         │
             │     ┌───┴───┐     │
             │     │       │     │
             │   TF-IDF  Embeddings
             │     │       │
             │     └───┬───┘
             │         │
             └────┬────┴────┬────┘
                  ▼          ▼
              FEATURES   LLM SIGNALS
                  │          │
                  └────┬─────┘
                       ▼
                 FUSION MODEL
                       │
                       ▼
                  RISK SCORE
```

Embedding NLP was previously listed as a signal layer without a clear place in the final fusion input — it's now explicit as a second branch under NLP, alongside TF-IDF, both feeding the same feature block the LLM signals join at fusion.

**Baseline A — Classical formulas (no retraining):** Beneish M-Score, Altman Z-Score, applied as published.

**Baseline B — Modern numeric ML:** Gradient boosting (XGBoost/LightGBM) on the same/expanded ratio set, fit on your training split. Isolates "retraining benefit" from "text benefit."

**Signal Layer — Classical NLP:** TF-IDF/n-grams, hedging/uncertainty word ratios, readability scores (Fog index or similar), cross-year textual similarity (boilerplate drift), sentence-level negation/modality features.

**Signal Layer — Embedding NLP:** Document embeddings via sentence-transformers, used as dense features feeding the fusion model directly — a separate role from the same embeddings' use in RAG retrieval (Section 10). Don't conflate the two uses in code: prediction-time embeddings are a frozen feature at model-training time; RAG embeddings are queried live at investigation time.

**Signal Layer — Local LLM structured extraction:** Ollama produces a fixed-schema JSON per filing:
```json
{
  "revenue_recognition_signal": 0.0,
  "related_party_signal": 0.0,
  "disclosure_risk_signal": 0.0,
  "defensive_language_signal": 0.0,
  "cross_period_inconsistency_signal": 0.0
}
```
Track prompt version, schema version, and extraction failure/retry rate as first-class metrics (Section 10) — a silently-failing extraction step is the most common way this kind of pipeline quietly produces garbage.

**Fusion Model:** Gradient-boosted model (or logistic regression if the sample size after temporal splitting is too small for GBM to avoid overfitting — check this empirically, don't assume) trained on the concatenation of:
- financial features
- classical NLP features
- embedding NLP features
- LLM signal features

This is the model actually shipped as "VERITAS." No feature family is held out of fusion by default — the ablation study in Section 9 is what tests whether each one earns its place, not an a priori decision to exclude any of them from the input.

**Model comparison table (kept from original spec, this structure is correct):**

| Model | Information used |
|---|---|
| Beneish M-Score | Accounting |
| Altman Z-Score | Accounting |
| Numeric ML | Accounting |
| Classical NLP | Text |
| Embedding NLP | Text |
| LLM Signals | LLM |
| Numeric + NLP | Multimodal |
| Numeric + LLM | Multimodal |
| **Full VERITAS (Fusion)** | **Financial + NLP + LLM** |

---

## 9. Evaluation Architecture (kept, this is your strongest section — do not compress it)

- **Locked evaluation set:** versioned, immutable once locked, excluded from all training/tuning
- **Temporal split:** earlier years train, middle years validate, latest years are final test — never a random split as the primary result
- **Primary metric:** PR-AUC (not accuracy, not plain ROC-AUC — both mislead under this class imbalance)
- **Ranking metrics** (this is what makes "detection" defensible for a ranking/flagging product): Precision@1%, @5%, @10%; Recall@1%, @5%, @10%; Lift@1%, @5%, @10%
- **Calibration:** Brier score, ECE, calibration curve — if not demonstrated, the UI shows "Risk Score," never "probability"
- **Uncertainty:** bootstrap confidence intervals on every metric, paired comparison between models, never claim "better" from a point estimate alone
- **Incremental value:** Numeric → Numeric+NLP → Numeric+LLM → Full fusion, report ΔPR-AUC and ΔLift@K with CIs at each step — this is the actual answer to your research question
- **Ablation:** remove each feature family from the full model, measure the drop — mandatory groups: financial, classical NLP, LLM signals; optional if time permits: individual signal types (revenue, disclosure, related-party)
- **Failure analysis:** false positive/negative breakdown by year, industry, and fraud mechanism (revenue recognition, expense manipulation, asset valuation, related-party, disclosure) — small categories report sample size, don't hide it

**Operational threshold (corrected):** Risk-tier cutoffs (low/elevated/high) are selected using Precision@5% and Precision@10% on the **validation split**, then frozen before the final test evaluation runs. The locked test set is touched exactly once, for the final reported comparison — never for threshold selection, model selection, or prompt selection. Selecting thresholds on the test set is a form of tuning on the evaluation data and would invalidate the final numbers. Document the frozen threshold and its validation-set precision in `MODEL_CARD.md` — e.g., "high tier = top 5% of scores; validation-set precision at this cutoff = X%," then report the same cutoff's performance on the untouched test set as confirmation, not as the selection mechanism.

---

## 10. Two Separate Data Paths (do not let these merge)

```
        HISTORICAL PREDICTION                      INVESTIGATION
               │                                         │
   only point-in-time information                 current document
     (as of the filing's data_cutoff)                    │
               │                                         ▼
               ▼                                        RAG
    Financial + NLP + LLM signals                        │
               │                                          ▼
               ▼                                  Evidence / Q&A
          Prediction
```

The prediction pipeline and the RAG pipeline read the same underlying filings but serve different purposes and must stay isolated: RAG is for an analyst asking "why was this flagged" *after* a prediction exists, using whatever's in the corpus at investigation time. It must never feed back into feature generation, model training, or historical evaluation — doing so would let information that wasn't available as of a filing's `data_cutoff` leak into a prediction that's supposed to be evaluated as if made at that point in time. Keep this as two code paths with no shared feature-generation function, not just a documented convention.

## 11. RAG Investigation Feature (trimmed from "second product" to "one feature")

```
Filing → parser → section-aware chunking → metadata (CIK, accession, fiscal year, section) → embedding
→ pgvector + lexical search → RRF → cross-encoder rerank → Ollama → grounded answer + citations
```

- Hard refusal path: insufficient retrieval → "Insufficient evidence to answer this question," never a hallucinated answer
- Evaluation: 20-30 locked queries (direct, paraphrase, multi-hop, no-answer) — smaller than the original spec's ambition, sized to what one person can hand-annotate rigorously
- Metrics: Recall@K, MRR for retrieval; groundedness, citation correctness, unsupported-claim rate for generation
- This feature answers "why is this filing flagged" for an analyst — it is not a general chatbot, and the UI should not present it as one

---

## 12. API Surface (trimmed to what the product needs)

```
POST /auth/login
POST /predictions/filings/{filing_id}
GET  /predictions/{prediction_id}
GET  /companies/{company_id}/risk-history
POST /investigate/{filing_id}/ask        (RAG)
GET  /evaluation/runs                    (evaluation history, read-only)
GET  /system/health
```

Cut from original: separate experiment/model-registry CRUD endpoints — expose registry state through `/evaluation/runs` and a `model_version` field instead of a full admin API nobody but you will use.

---

## 13. Frontend (6 pages, same information density as the original 12)

```
/                     — login
/dashboard            — portfolio-level risk overview, recent predictions
/companies/:id        — company profile, filing history, risk history chart
/filings/:id          — prediction detail: score, tier, contributing signals, evidence, investigate panel (RAG)
/research             — model comparison table, incremental-value chart, ablation results, failure analysis (merges original's "experiments," "models," "failure-analysis," "methodology" into one research page)
/system                — health checks, ingestion status, evaluation run history
```

---

## 14. MLOps (right-sized)

```
dataset_version → feature_version → experiment_id → model_version → evaluation_run → registry_row
```

Implementation: a `model_registry` Postgres table (version, git commit, dataset_version, feature_version, metrics JSON, promoted boolean, created_at) plus a `evaluation/results/{run_id}.json` file per run. This gives you every guarantee the original spec's "model registry + approval workflow" gave you, without building a second internal admin tool.

---

## 15. Revised 16-Week Roadmap

| Weeks | Focus | Exit criterion |
|---|---|---|
| 1-2 | Docker Compose (postgres+pgvector, redis, backend skeleton), auth, hardware check + model selection documented | `docker compose up` works; login works; `MODEL_CARD.md` written |
| 2-4 | EDGAR + AAER ingestion, ground-truth dataset build + validation | Dataset versioned, validation suite (leakage, duplicates, contamination) passing |
| 4-6 | Financial features, Beneish/Altman baselines, Numeric ML baseline | Baseline A and B produce scores on locked eval set |
| 6-8 | Classical NLP + embedding features | Feature pipeline tested (missing values, zero denominators, etc.) |
| 8-10 | Local LLM structured extraction (Ollama) | Extraction success rate measured, schema validated on full corpus |
| 10-11 | Fusion model + evaluation framework (locked set, PR-AUC, Precision/Recall@K, Lift@K, CIs, ablation, incremental value) | **RESEARCH GATE — see below. Do not proceed until this passes with real results.** |
| 11-12 | Prediction API + minimal model registry | API returns full prediction contract (Section 4) |
| 12-13 | RAG investigation feature (retrieval + generation, 20-30 query locked eval) | Refusal path works, citations correct on eval set |
| 13-15 | Frontend (6 pages) | End-to-end: login → dashboard → filing → prediction → investigate |
| 15-16 | CI (lint/type/test/build), security pass, docs (README, MODEL_CARD, EVALUATION.md, RESEARCH_METHODOLOGY.md), final hardening | Reproducible from clean clone, no fabricated numbers anywhere in docs |

If you're behind at week 12, cut frontend pages to 4 (`/`, `/filings/:id`, `/research`, `/system`) before you cut anything in weeks 10-11. The evaluation results are the artifact that survives an interview; a five-page dashboard versus a four-page one does not matter.

**Research gate (hard stop, weeks 10-11):**

```
Fusion model + evaluation complete
             │
             ▼
Does the fusion model show a real,
CI-supported improvement over Baseline B?
             │
        ┌────┴────┐
       YES         NO
        │           │
        ▼           ▼
   Productize   Investigate / simplify
   (weeks 12+)  the claim, then productize
```

Do not begin Phase 12 (Prediction API) until this gate is resolved either way. This is what prevents the failure mode where the interface is finished and polished by week 15 and the model turns out to show no measurable incremental value — a negative result here is still a legitimate finding (see the Definition of Done item on archiving failed experiments), but it needs to be known and reported honestly, not discovered after the product is built around an unproven claim.

---

## 16. Risk Register (new/changed items only)

| Risk | Mitigation |
|---|---|
| LLM extraction silently degrades on edge-case filings (scanned PDFs, non-standard formats) | Track extraction failure/retry rate as a monitored metric from week 8, not discovered at week 15 |
| Fusion model overfits given ~1,000-event sample after temporal split shrinks train set further | Compare GBM vs. logistic regression fusion empirically; prefer the simpler model unless GBM shows a real, CI-supported gain |
| "Detect fraud" framing gets challenged in an interview | Prediction contract (Section 4) and MODEL_CARD threshold documentation (Section 9) give you a ready, honest answer: it's a ranking/flagging tool validated against historical enforcement outcomes, with stated precision at each risk tier |
| Scope creep back toward the original 12-page/full-MLOps-platform spec | This document is the scope; anything not in Sections 1-13 is explicitly out until Definition of Done is met |

---

## Definition of Done (trimmed to match this scope)

- [ ] Ground-truth dataset versioned, validated, leakage-tested
- [ ] Baselines A/B, NLP signals, LLM signals, fusion model all producing scores on the same locked eval set
- [ ] PR-AUC, Precision/Recall/Lift@K, calibration, bootstrap CIs, incremental-value, ablation, failure analysis all reported with real numbers
- [ ] Prediction API returns full contract (Section 4) with no missing evidence fields
- [ ] RAG investigation feature: refusal path works, evaluated on locked query set
- [ ] 6-page frontend, end-to-end flow working
- [ ] CI passing (lint, type-check, test, build)
- [ ] README, MODEL_CARD, EVALUATION.md, RESEARCH_METHODOLOGY.md all written with measured, not fabricated, results
- [ ] Final test set was never used for tuning, threshold selection, or model/prompt selection — validation set only until the single final comparison
- [ ] Risk thresholds selected on validation data, frozen before touching the test set
- [ ] Prediction cutoff (`data_cutoff`) enforced programmatically, not just documented — feature generation code physically cannot see post-cutoff data
- [ ] No future information enters feature generation (verified by the temporal-leakage tests in Section 7)
- [ ] LLM prompt version and model version frozen for the final reported experiment
- [ ] Every prediction is reproducible from its stored `model_version` + `feature_version` + `dataset_version`
- [ ] RAG corpus chunks carry provenance metadata (CIK, accession number, filing date, section)
- [ ] RAG pipeline cannot influence historical benchmark labels or features (Section 10 isolation holds in code, not just in the diagram)
- [ ] Failed or negative-result experiments remain archived, not deleted, and are reported honestly if the research gate (Section 15) fails
- [ ] Every reported metric can be regenerated from its run ID
