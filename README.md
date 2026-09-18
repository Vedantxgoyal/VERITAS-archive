# VERITAS

Fraud-risk prediction and investigation platform. Given a company or filing, VERITAS returns a
risk score, a risk tier, the model version and the evidence behind the score. It never makes a
legal or factual claim of fraud. See [`VERITAS_Revised_Architecture.md`](./VERITAS_Revised_Architecture.md)
for the architecture, scope and 16-week roadmap.

## Status

| Phase | State |
|---|---|
| 1. Backend skeleton, auth, Docker, hardware check | Complete |
| 2. EDGAR and AAER ingestion, ground-truth dataset | Not started |

## Repository layout

```
backend/    FastAPI service: auth, health, ingestion, features, fusion model, prediction API, RAG
ml/         Dataset builds, experiments, locked evaluation sets, run results
frontend/   React + TypeScript app (dependency manifests only so far)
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
docker compose exec backend alembic upgrade head
docker compose exec backend python -m scripts.seed_admin
```

`docker compose up` applies `docker-compose.override.yml`, which mounts the source and enables
reload for development. To run the production-shaped stack, use only the base file:

```bash
docker compose -f docker-compose.yml up -d --build
```

The API listens on `127.0.0.1:8000`. Interactive docs are served at `/docs` outside production.

| Endpoint | Auth | Purpose |
|---|---|---|
| `POST /auth/login` | none, rate limited | Exchange email and password for a JWT |
| `GET /auth/me` | bearer | Current user |
| `GET /system/live` | none | Liveness: process is up |
| `GET /system/health` | none | Readiness: Postgres and Redis reachable, 503 otherwise |

## Configuration

All settings are environment variables, documented in `.env.example`. With `APP_ENV=production`
the app and worker refuse to start if the JWT secret, admin password or database password are
still defaults or too short.

## Development

```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"

ruff check . && ruff format --check .
mypy app
pytest
```

Integration tests run against in-memory SQLite by default. To run them against real Postgres:

```bash
TEST_DATABASE_URL=postgresql+psycopg://veritas:changeme@localhost:5432/veritas_test pytest
```

The ML libraries are an optional extra and are not installed by default: `pip install -e ".[ml]"`.

Adding a migration:

```bash
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
alembic check
```

## Hardware and model selection

See [`docs/MODEL_CARD.md`](./docs/MODEL_CARD.md) for the hardware check and the local LLM,
embedding and reranker choices.
