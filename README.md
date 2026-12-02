# VERITAS

Evidence-backed financial intelligence from company filings: a research prototype that ranks an annual
report from its financial figures and its management discussion (MD&A) text, then shows what moved the
score so a person can check it.

**Risk signals identify filings worth reviewing. They do not establish fraud, wrongdoing, or intent.**
Scores are not probabilities, and VERITAS is not a fraud detector.

## Run the app

```bash
python run_frontend.py      # starts the API and the frontend, opens http://localhost:5173
```

Stop it with Ctrl+C. Use `--debug` for commands and raw logs, `--no-browser` to skip opening a browser, and
`VERITAS_API_PORT` / `VERITAS_WEB_PORT` to change the ports (8000 / 5173).

One-time setup on a new machine (Python 3.12 and Node 22; the files built in steps 3 to 6 are kept out of Git
and need the research data in `ml/data/`):

1. `pip install -r ml/requirements.lock` (preferably in a virtual environment)
2. `cd frontend && npm install`
3. `python ml/serving/build_artifact.py` (about 10 minutes; rebuilds the persisted models; the app needs this)
4. Optional, for the real-company examples: `python ml/serving/make_real_companies.py`
5. Optional, for peer comparison: `python ml/serving/make_peers.py`
6. Optional, for company histories (needs steps 3 and 4): `python ml/serving/make_profiles.py`

The System status page shows which of these files are present.

## Public demo (Render)

`render.yaml` and `Dockerfile` build a copy that anyone can open: the fictional examples only, no saved
investigations, and no real-company, peer or profile files (`ml/serving/public_app.py` enforces this).
It uses the model copy in `ml/serving/hosted/`; after rebuilding the model, copy both
`veritas_fusion_v1.*` files there again.

## What is in the app

| Page | What it does |
|---|---|
| Overview | Counts of examples and saved investigations, from the running API |
| Company search | The real and fictional examples; each opens with its summary, score drivers, history and peers |
| Investigations | Saved cases with status, notes, quoted evidence, a timeline and a printable report |
| Analyze filing | Enter or load figures and MD&A text and run the three models |
| Compare companies | Two to six companies side by side, with peer ratios, histories and the method behind them |
| Evidence explorer | The filing text with the wording that moved the text score, search, citations and bookmarks |
| Ask the filing | Word-match search over one filing that returns exact quotes, or says there is not enough evidence |
| Model intelligence | Saved research results by data split, other options tried, calibration and limitations |
| Dataset and evaluation | How the frozen dataset and its splits were built |
| System status | What is running and which data files exist |

All models are logistic regressions: one on financial features, one on TF-IDF text features, and a stacked one
combining both. The Altman Z formula is shown as a benchmark.

How to read the results:

- The app gives no risk level when the input is too thin: fewer than 25 of the 49 financial features can be
  computed, or the text matches fewer than 100 terms the model knows.
- Score drivers from the figures are exact. The passages holding the wording that moved the text score are an
  approximation, not proof of cause. Peers are of the same year and similar size, across all industries, and
  appear only for example filings with a known fiscal year.
- Years used to fit the models are marked in-sample and are not evidence of performance. Research test years
  (FY2004-2011) are deliberately not scored in company histories.
- Ask the filing uses no language model. On its 28-question set (two real filings) it returned all the expected
  evidence for 14 of 20 answerable questions, part of it for 2, none for 3 and wrongly declined 1; it declined
  all 7 unanswerable questions and the 1 asking for a judgement. No person has yet verified the expected
  answers, so these figures are provisional (`python ml/serving/ask_eval/evaluate.py` reruns them and writes a
  sheet to check).

The app never trains a model and never reads the evaluation ledger. Saved cases are kept in
`ml/data/processed/cases/cases.db` (change with `VERITAS_CASES`); the file is not encrypted or backed up.
Bookmarks stay in the browser. It is a single-user app with no login.

## Research status

| Phase | State |
|---|---|
| 1. Backend skeleton, auth, Docker, hardware check | Complete |
| 2. Ground-truth dataset (AAER labels, EDGAR-CORPUS MD&A, CIK matching), `dataset_v1` | Complete, frozen (`ml/dataset/manifests/dataset_v1.json`) |
| 3. Experiment protocol, leakage-controlled splits with event purge | Complete, frozen (`ml/dataset/EXPERIMENT_PROTOCOL.md`, `splits_v1`) |
| 4. Baselines: Altman Z, financial model, MD&A NLP model, size-only control, power analysis | Complete; test set scored once per model (`ml/evaluation/results/`) |
| 5. Financial + NLP fusion (out-of-fold stacking) | Complete; scored once on test and late (ledger: 12 entries) |
| 5b. LLM representation | Unresolved: `llama3.2:3b` on this CPU needs ~235 s per excerpt (about 176 days for the corpus), so it is not run; see `ml/evaluation/results/llm_feasibility.json` |
| 6a. Calibration and error analysis (Brier, reliability, gain, size/length/year bands, disagreement) | Complete, from saved predictions only (`ml/evaluation/results/calibration_error_analysis.json`, shown under Model intelligence) |
| 6b. Holm-adjusted statistics | Pending; only one formal comparison (fusion vs financial) has been made, so no adjustment has been needed yet |
| 7. Prediction API and interactive frontend | Complete: FastAPI on the persisted models (`ml/serving`) and the React app described above |
| 8. Final report and presentation | Pending |
| 9. Financial + LLM and Financial + NLP + LLM ablations | Not built (depends on the LLM decision in 5b) |

Dataset v2 was considered and stopped because it had too few cases; nothing was built from it.

### Results

Current test results (FY2004-2008, 145 positives, prevalence 0.91%; PR-AUC is the primary metric):

| Model | Test PR-AUC | Test ROC-AUC |
|---|---:|---:|
| Altman Z | 0.0066 | 0.378 |
| Financial | 0.0174 | 0.659 |
| MD&A NLP | 0.0180 | 0.653 |
| Financial + NLP | 0.0188 | 0.664 |

Financial + NLP minus Financial: +0.0014 PR-AUC, 95% CI [+0.00001, +0.0070] (unadjusted paired
firm-level bootstrap). The gain is tiny, does not hold in the late period (FY2009-2011: -0.0005),
and the test set has only about 13-46% power for a 10-30% relative improvement (about 80% power
needs roughly +60%; `ml/evaluation/results/power_analysis.md`). Firm size explains a substantial
part of the financial signal. No claim of multimodal superiority is made, and an inconclusive
result is not evidence of no effect.

Calibration (test years): the financial and fusion probabilities are right on average (about 0.9%
predicted against 0.91% observed) but over-confident at the top, and their Brier score is no better
than always predicting the base rate (skill 0.000). With the top 5% flagged, fusion finds 21 of 145
known cases (14%, random is 5%), and the largest quartile of companies holds 57% of the cases and
almost all of the flags. NLP probabilities are inflated by design (balanced class weights).

## Tests

```bash
cd ml && python -m pytest dataset modeling serving      # data pipeline, models and API
```

```bash
cd frontend && npm run lint && npm test && npm run build
```

CI runs the API tests (`ml/serving`) and the frontend lint, tests and build. A clean checkout has no research
data or trained model, so the API tests that need them are skipped there; run the full set locally. The data
pipeline and model tests are not run in CI.

Accessibility: pages are laid out for phone, tablet and desktop widths, work from the keyboard, and were
checked with a script for names, headings, contrast, target size and overflow. This is not a formal WCAG audit
and no screen reader was tried. The dots in the comparison scatter plot are smaller than the 24 px target; the
company picker does the same job.

## Repository layout

```
ml/         dataset/ (pipeline, protocol, split contract), modeling/ (baselines, fusion, evaluation), serving/ (prediction API), evaluation/results/ (run outputs)
frontend/   React + TypeScript + Tailwind app (talks to the prediction API)
backend/    Production-shaped FastAPI skeleton (auth, health, metrics, Postgres); not used by the app
infra/      Caddy, Prometheus, Alertmanager, backup scripts, CI smoke test
docs/       MODEL_CARD.md, UI_AUDIT_AND_PLAN.md, EXPANSION_PLAN.md, baseline/, submitted documents
```

See [`VERITAS_Revised_Architecture.md`](./VERITAS_Revised_Architecture.md) for the wider architecture, scope
and roadmap, which describe more than has been built.

## The backend stack (not used by the app)

Everything below concerns `backend/` and `infra/` only. It needs Docker with Compose v2, and Python 3.12 for
running tests and tooling outside containers.

### Run the stack

```bash
cp .env.example .env
docker compose up -d --build
docker compose exec backend python -m scripts.seed_admin
```

Migrations run automatically through the one-shot `migrate` service before the backend and worker
start. The stack is reached through Caddy at `https://localhost:8443` (self-signed local
certificate; use `curl -k`). `docker compose up` also applies `docker-compose.override.yml`, which
publishes Postgres, Redis and the backend on loopback and enables source reload. The
production-shaped stack, with nothing published except the proxy, is:

```bash
docker compose -f docker-compose.yml up -d --build
```

| Endpoint | Auth | Purpose |
|---|---|---|
| `POST /auth/login` | none, rate limited | Email and password for an access token and a refresh token |
| `POST /auth/refresh` | refresh token, rate limited | Rotate the token pair; replaying a used token revokes the session |
| `POST /auth/logout` | bearer | Revoke the access token immediately and, optionally, its refresh session |
| `GET /auth/me` | bearer | Current user |
| `GET /system/live` | none | Liveness |
| `GET /system/health` | none | Readiness: Postgres and Redis reachable, 503 otherwise |
| `GET /metrics` | internal only | Prometheus metrics, blocked at the proxy |

Access tokens last 15 minutes. Refresh tokens last 7 days, are stored hashed, and rotate on every use.

### Configuration

All settings are environment variables, documented in `.env.example`. With `APP_ENV=production`
the API, worker and seed script refuse to start if the JWT secret, admin password, database
password or Redis password are defaults or too weak.

### Security model

- Caddy terminates TLS, sets HSTS and other security headers, strips the `Server` header and
  overwrites client-supplied `X-Forwarded-For`, so rate limiting sees the real client address.
- Only Caddy publishes ports in the production-shaped stack. Postgres and Redis sit on an internal
  network with no route to the internet; Redis requires a password.
- Containers run as a non-root user with a read-only filesystem, no capabilities and
  `no-new-privileges`.
- Dependencies are locked with hashes (`backend/requirements*.lock`) and base images are pinned by
  digest. CI runs `pip-audit` and a Trivy image scan, and Dependabot proposes updates weekly.
- To change dependencies, edit `pyproject.toml` and regenerate both lockfiles on Linux:

```bash
docker run --rm -v "$PWD/backend:/w" -w /w python:3.12-slim sh -c '
  pip install -q pip-tools &&
  pip-compile -q --generate-hashes --strip-extras --allow-unsafe -o requirements.lock pyproject.toml &&
  pip-compile -q --generate-hashes --strip-extras --allow-unsafe --extra dev -o requirements-dev.lock pyproject.toml'
```

### Observability

The `monitoring` profile adds Prometheus (with alert rules), Alertmanager and Jaeger:

```bash
OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4318 docker compose --profile monitoring up -d
```

Prometheus is at `127.0.0.1:9090`, Alertmanager at `127.0.0.1:9093` and Jaeger at
`127.0.0.1:16686` in development. Alert rules cover backend and dependency outages, 5xx rate,
latency, login-failure spikes, rate limiting and refresh-token replay. Alertmanager ships with an
empty receiver: alerts are visible in its UI, but nothing is delivered until you add a Slack,
email or PagerDuty receiver to `infra/alertmanager/alertmanager.yml`.

Logs are structured JSON in production and carry `request_id` and, when tracing is on, `trace_id`.

### Backups

The `backup` service writes a compressed `pg_dump` every `BACKUP_INTERVAL_HOURS` and prunes
dumps older than `BACKUP_RETENTION_DAYS`. Restore into a scratch database to verify a backup, or
to recover:

```bash
docker compose exec backup sh /scripts/restore.sh /backups/<file>.dump veritas_recovered
```

The script refuses to restore over the live database. The CI smoke test performs a backup and a
restore on every run and compares row counts. Backups live in a Docker volume on the same host,
so copy them off-host for real disaster recovery.

### Development

```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install --require-hashes --no-deps -r requirements-dev.lock
pip install --no-deps -e .

ruff check . && ruff format --check .
mypy app
pytest
```

Integration tests run against in-memory SQLite by default. To run them against real Postgres:

```bash
TEST_DATABASE_URL=postgresql+psycopg://veritas:changeme@127.0.0.1:5432/veritas_test pytest
```

The ML libraries are an optional extra and are not installed by default: `pip install -e ".[ml]"`.

Adding a migration:

```bash
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
alembic check
```

Run the same end-to-end smoke test CI runs against the production-shaped stack:

```bash
docker compose -f docker-compose.yml up -d --build --wait && bash infra/ci/smoke.sh
```

## Hardware and model selection

See [`docs/MODEL_CARD.md`](./docs/MODEL_CARD.md) for the hardware check and the local LLM,
embedding and reranker choices.
