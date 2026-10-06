# VERITAS

Fraud-risk prediction and investigation platform. Given a company or filing, VERITAS returns a
risk score, a risk tier, the model version and the evidence behind the score. It never makes a
legal or factual claim of fraud. See [`VERITAS_Revised_Architecture.md`](./VERITAS_Revised_Architecture.md)
for the architecture, scope and 16-week roadmap.

## Status

| Phase | State |
|---|---|
| 1. Backend skeleton, auth, Docker, hardware check | Complete |
| 2. Ground-truth dataset (AAER labels, EDGAR-CORPUS MD&A, CIK matching), `dataset_v1` | Complete, frozen (`ml/dataset/manifests/dataset_v1.json`) |
| 3. Experiment protocol, leakage-controlled splits with event purge | Complete, frozen (`ml/dataset/EXPERIMENT_PROTOCOL.md`, `splits_v1`) |
| 4. Baselines: Altman Z, financial model, MD&A NLP model, size-only control, power analysis | Complete; test set scored once per model (`ml/evaluation/results/`) |
| 5. Financial + NLP fusion (out-of-fold stacking) | Complete; scored once on test and late (ledger: 12 entries) |
| 5b. LLM representation | Unresolved: `llama3.2:3b` on this CPU needs ~235 s per excerpt (about 176 days for the corpus), so it is not run; see `ml/evaluation/results/llm_feasibility.json` |
| 6. Final calibration, error analysis, Holm-adjusted statistics | Pending |
| 7. Prediction API and interactive frontend | In progress |
| 8. Final report and presentation | Pending |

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

## Repository layout

```
backend/    FastAPI service: auth, health, metrics, ingestion, features, models, prediction API, RAG
ml/         dataset/ (pipeline, protocol, split contract), modeling/ (baselines, fusion, evaluation), serving/ (prediction API), evaluation/results/ (run outputs)
frontend/   React + TypeScript + Tailwind research demo (talks to the prediction API)
infra/      Caddy, Prometheus, Alertmanager, backup scripts, CI smoke test
docs/       MODEL_CARD.md, EVALUATION.md, RESEARCH_METHODOLOGY.md
```

## Requirements

- Docker with Compose v2
- Python 3.12 (only for running tests and tooling outside containers)
- Node 22 (frontend, later phases)

## Run the stack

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

## Configuration

All settings are environment variables, documented in `.env.example`. With `APP_ENV=production`
the API, worker and seed script refuse to start if the JWT secret, admin password, database
password or Redis password are defaults or too weak.

## Security model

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

## Observability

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

## Backups

The `backup` service writes a compressed `pg_dump` every `BACKUP_INTERVAL_HOURS` and prunes
dumps older than `BACKUP_RETENTION_DAYS`. Restore into a scratch database to verify a backup, or
to recover:

```bash
docker compose exec backup sh /scripts/restore.sh /backups/<file>.dump veritas_recovered
```

The script refuses to restore over the live database. The CI smoke test performs a backup and a
restore on every run and compares row counts. Backups live in a Docker volume on the same host,
so copy them off-host for real disaster recovery.

## Development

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
