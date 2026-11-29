# VERITAS Phase 0 baseline

Run on 2026-11-29 on Windows 11. No source code, frozen file, model artifact or presentation was changed.

## Code state

- Commit: `6a806cff115825a0735e8a67a11c885611880aea` (2026-10-22), branch `master`, only local branch.
- Uncommitted before this run: `docs/VERITAS_MidSem_Presentation.pptx` (left as found; owner to decide).
- Added by this run (untracked): this report and `docs/EXPANSION_PLAN.md`.

## Environment

| Item | Version |
|---|---|
| Python (ML and serving, global install) | 3.12.3 |
| numpy / pandas / scipy | 2.2.6 / 2.2.2 / 1.14.1 |
| scikit-learn / lightgbm / joblib | 1.5.2 / 4.7.0 / 1.4.2 |
| fastapi / uvicorn / pydantic | 0.136.1 / 0.46.0 / 2.12.5 |
| pytest / httpx / sentence-transformers | 9.1.1 / 0.28.1 / 5.6.0 |
| Node / npm | 22.16.0 / 11.4.2 |
| React / Vite / TypeScript / Vitest | 18.3.1 / 5.4.21 / 5.9.3 / 2.1.9 |
| Backend | separate environment `backend/.venv` (Python 3.12.3), locked by `backend/requirements*.lock` |
| Docker | client 29.8.1, daemon not running |

## SHA-256 (same before and after the run where checked twice)

| File | SHA-256 |
|---|---|
| `ml/evaluation/results/test_ledger.jsonl` (12 entries) | `26396707c652c282e7e345e95524a6dbd842f55ecce5c6ec660b9b96db8a95f4` |
| `ml/dataset/splits_v1.csv.gz` | `22b3f252a92823601d3c091f22ae6d986b68e8561a45bc8d645b9072af96d9c1` |
| `ml/dataset/EXPERIMENT_PROTOCOL.md` | `f539b27593142169fc706db1905e36cee7284b760a3dd90e4a67133cf4687a89` |
| `ml/dataset/manifests/dataset_v1.json` | `e58baaaeb7e7aa2fb3cde3094560dbb41a35c87d4812ed75e52a13c13f504e19` |
| `ml/dataset/manifests/splits_v1.json` | `b07ee399ec6a82624e88c1394ce43a4f31954150cfed744666d333931aed3e70` |
| `ml/dataset/split_assignment.py` | `916d4a2058633bb76bc4a4243b2573274ea6311a816365b8d57e81f147a56104` |
| `ml/data/processed/models/veritas_fusion_v1.joblib` | `2fc047f3ae623fb9b81f0f2c0481ba01ec076d3d9cc3ca7056d42a659d28b5aa` |

The artifact hash and the four contract hashes match those recorded in `veritas_fusion_v1.json`.

## Test results

| Check | Command (from) | Result |
|---|---|---|
| ML tests | `python -m pytest -q -p no:cacheprovider dataset modeling serving` (`ml/`) | 137 passed, 2 skipped, 359 s |
| Backend tests | `.venv/Scripts/python -m pytest -q` (`backend/`) | 93 passed |
| Backend ruff, format, mypy, pip check | (`backend/`) | all passed |
| Frontend tests | `vitest run` (`frontend/`) | 18 passed |
| Frontend type check and build | `tsc -b`, `vite build` to a temporary folder | passed |
| Frontend lint | `eslint .` | **failed**: no `eslint.config.js` |

The 2 skips are deliberate placeholders in `ml/dataset/test_split_assignment.py` (LLM/embedding control and
rank-budget operating point not testable yet).

## Startup and serving behaviour

Started with the `run_frontend.py` launcher (no browser), probed over HTTP, then stopped. Both ports were free afterwards.

- API ready in 7.9 s, frontend in 1.4 s. No error or traceback lines in either log.
- `/health`, `/system`, `/evidence`, `/demo`, `/docs` and the web root returned 200.
- All 34 example companies (16 real, 18 fictional) scored. Repeating a request gave the same fusion score.
- Prediction time: median 64 ms, maximum 164 ms.
- Invalid input (short text, unknown field, missing total assets) was rejected with 422.
- The sum of all contributions plus the intercept reproduced the fusion score on all 34 (gap 0.0).

## Findings

| # | Finding | Why it matters | Severity |
|---|---|---|---|
| F1 | A request with only total assets (48 of 49 features imputed) still returns a risk level ("Low"). Meaningless words matching 0 vocabulary terms also return "Low". Warnings appear, but there is no refusal. | "Low" reads as reassurance when there is almost no evidence. | High |
| F2 | The top text terms are often size or generic words. Across 34 examples: "billion" 19, "exposures" 18, "the company" 13, "and billion" 12. For Apple the top terms include "billion", "mini" and "asia pacific". | Ranking passages by these terms would surface text that is not meaningful evidence. | High for Phase 1 |
| F3 | All 16 real companies are rated High (9) or Medium (7). Firm size is among the listed top factors for all 16. | The level mostly reflects size for large firms and must be explained that way. | High (known research limit) |
| F4 | Fictional examples have 10-15 imputed features; real ones 0-1. | Fictional and real scores are not directly comparable. | Medium |
| F5 | `eslint .` fails, and the CI workflow runs it. | The frontend CI job would fail. | Medium |
| F6 | ML and serving packages are not locked (protocol item U11); they come from the global Python install. | The baseline is recorded above but not reproducible by lock file. | Medium |

## Not checked

- Docker build, compose stack and `infra/ci/smoke.sh` (daemon not running).
- Backend against a real PostgreSQL server, and database migrations.
- Dependency vulnerability audits (`pip-audit`, `npm audit`).
- CI itself: the repository has no remote.
- The interface was not inspected visually; it was covered by tests and an HTTP check.
- Rebuilding the model artifact from scratch.
- A fresh install on a clean machine.

## Phase 0.5 follow-up (2026-11-29)

The sections above describe the code before these fixes.

| Finding | Change | Status |
|---|---|---|
| F1 | `/predict` returns 422 `insufficient_input`, with no score, when fewer than 25 of 49 features can be computed or the text matches fewer than 100 distinct vocabulary terms | Fixed |
| F5 | Added `frontend/eslint.config.js` (recommended TypeScript rules, existing dependencies only); 29 files lint clean | Fixed |
| F6 | Added `ml/requirements.in` and `ml/requirements.lock` (35 pinned versions, no hashes) | Pinned; fresh install not tried; `pyreadr` and `rdata` not pinned |
| F2, F3 | Unchanged; they shape Phase 1 | Open |

**How the minimums were chosen:** from input coverage counts on the 34 example companies, without reading any
score or label. Examples compute 34-49 features and match at least 734 terms. Entering every current-year item
gives 30 features. These are judgement thresholds for refusing near-empty input; passing them does not make a
score reliable. A user entering only a handful of items, or a very short excerpt, is now refused.

**Re-run results:** ML tests: full run 140 passed, 1 failed, 2 skipped. The failure was a test that sent a very
short text, now correctly refused; after updating it, the serving tests passed (45). The dataset and modeling
tests passed in the full run. Frontend lint, 18 tests, type check and build passed. All 34 examples scored with
the same risk-level counts as before. In the running app, near-empty input showed the refusal message and no
results, and an example company still scored (checked through the page's DOM, not visually). Backend code was not
changed and its tests were not re-run.

## Older notes now out of date

- Backend tests run here (earlier note: missing packages).
- `docs/MODEL_CARD.md` says 49 financial features, matching the artifact (earlier note: 44).

## Recommendation

The core pipeline is a sound starting point. Before Phase 1: fix F1 (return "insufficient input" instead of a
level), fix F5, and lock the ML packages (F6). F2 and F3 shape the Phase 1 design and are not quick bugs.
