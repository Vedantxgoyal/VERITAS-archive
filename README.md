# VERITAS

Fraud-risk prediction and investigation platform. Given a company/filing, VERITAS returns a
risk score, risk tier, model version, and the evidence behind that score — never a legal or
factual claim of fraud. See [`VERITAS_Revised_Architecture.md`](./VERITAS_Revised_Architecture.md)
for the full architecture, scope, and 16-week roadmap.

## Status

Pre-implementation scaffolding. No application code yet — see the roadmap (Section 15) for
the current phase.

## Repository layout

```
backend/    FastAPI service: ingestion, features, fusion model, prediction API, RAG, auth
ml/         Dataset builds, experiments, locked evaluation sets, run results
frontend/   React + TS app (6 pages: login, dashboard, companies, filings, research, system)
docs/       MODEL_CARD.md, EVALUATION.md, RESEARCH_METHODOLOGY.md
infra/      Supporting Docker/deploy config beyond the root docker-compose.yml
.github/    CI workflows
```

## Prerequisites

- Docker + Docker Compose
- Python 3.12+
- Node 22+
- [Ollama](https://ollama.com) for local LLM extraction and RAG generation

## Setup

```bash
cp .env.example .env    # fill in secrets
docker compose up -d postgres redis
```

Backend (once app code exists):

```bash
cd backend
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload
```

Frontend (once app code exists):

```bash
cd frontend
npm install
npm run dev
```

## Hardware / model selection

See [`docs/MODEL_CARD.md`](./docs/MODEL_CARD.md) for the mandatory hardware check (Section 6
of the architecture doc) and the resulting local-LLM/embedding/reranker model choices.
