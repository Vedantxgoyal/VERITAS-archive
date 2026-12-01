# VERITAS: repository audit and interface plan

Audit date 2026-12-01, branch `expansion/phase0-baseline` at `1ffb8b7`. No source code, data, model or frozen file
was changed. This file is the only addition. **Nothing below is built until approved.**

The brief mentions reference images. None arrived, so the design follows the written description only.

## 1. Current architecture

| Part | What it is | Used by the app? |
|---|---|---|
| `frontend/` | React 18, TypeScript, Vite, Tailwind. About 2,300 lines. Pages switched by a `view` variable | Yes |
| `ml/serving/` | FastAPI on port 8000. Loads one persisted model; SQLite file for cases | Yes. This is the real backend |
| `ml/dataset`, `ml/modeling`, `ml/evaluation` | Frozen research pipeline, splits, saved results, 12-entry test ledger | Read-only inputs |
| `backend/` | Separate FastAPI: login, refresh tokens, Postgres, Redis, worker, metrics. `services/` folders are empty | **No** |
| `infra/`, `docker-compose*.yml`, CI | Container stack for `backend/` only | No |

Start command: `python run_frontend.py`. Vite proxies `/api` to the serving API.

Endpoints: `GET /health /system /evidence /demos /demo /profiles /profiles/{id} /cases /cases/{id}`,
`POST /predict /investigate /casefile /cases`, `PATCH` and `DELETE /cases/{id}`.

Data on this machine: model artifact (1.6 MB), 16 real and 18 fictional example companies, 276 real firm-years in
profiles (66 in-sample, 47 unused, 111 withheld test years, 52 without a usable score), a 125,818-row peer table,
and no saved cases.

## 2. What was checked

| Check | Result |
|---|---|
| Frontend lint, type check, build | Pass. JavaScript 228 kB (70 kB gzipped) |
| Frontend tests | 21 passed |
| Backend tests, ruff, format, mypy | 93 passed; all clean |
| ML and serving tests | 173 passed, 2 skipped. Test ledger, splits and protocol hashes match the Phase 0 baseline afterwards |
| App start, health, profiles, system, cases | Work |
| In the browser | Analyze (Apple), evidence view and Companies work; no console errors on first load |
| Phone width (375 px) | No page overflow; the top navigation scrolls sideways and hides the logo |
| Not checked | Docker (daemon off), real Postgres, `pip-audit`, `npm audit`, remote CI, every screen visually |

## 3. What already works (keep it)

- Financial, text and fusion scores, percentiles and risk level; refusal when input is too thin.
- Exact feature contributions, reason groups, estimated and clipped flags.
- Passage attribution with character positions and highlights, labelled as an approximation.
- Peer percentiles (same year, 0.5 to 2 times assets, at least 30 firms).
- Printable HTML case file, escaped, no scripts.
- Cases: save, title, notes, three statuses, close, reopen, delete with confirmation.
- Company year-by-year table that withholds research test years.
- Calibration and error-analysis page; system page with live counters.
- Reduced-motion support.

## 4. Problems

### Interface
1. No URLs. Refresh or back loses the page; nothing can be linked.
2. Leaving Analyze discards the loaded evidence and the "saved as case" state, so the same case can be saved twice.
3. Picking another case discards unsaved notes without warning.
4. One very long page: Apple with evidence is about 12,000 px tall.
5. Wording works against the product statement: "Fraud Risk Intelligence", "Does this filing look risky",
   "ANALYZE FRAUD RISK".
6. Colour has two meanings: red and green mean both risk level and direction of a contribution.
7. No search, sorting or filtering of companies or cases. No toasts, dialogs or tabs.
8. Compare only ranks all 34 examples, with 34 requests one after another.
9. Company profiles have no chart and do not link to evidence.

### Gaps between the brief and the data

| Brief asks for | Reality | What the interface will do |
|---|---|---|
| Ticker, industry | Not in dataset v1 | Show "not available". SIC codes exist only in the stopped v2 files and are not used |
| Filing date, filing type | Only fiscal year, filename, CIK, "Item 7" | Show those; no date |
| Whole filing viewer | Only MD&A text | Viewer is labelled "MD&A (Item 7)"; link out to the company's SEC page by CIK |
| Click a financial ratio to see its passage | No link exists between ratios and text | Ratio opens value, contribution, flags and peers. A text search is offered and labelled as search, not evidence |
| Scores for every year | FY2004-2011 are withheld | Shown as "withheld", never zero, never joined by a line |
| Risk distribution, companies analyzed | No analysis history is stored | Counts cover the examples and saved cases only, and say so. All 16 real companies rank Medium or High, mainly because of size |
| Browse thousands of companies | Would mean scoring research years | Not offered |
| Training metrics | Only validation, test and late are saved | Training shows "not reported" |
| Cited AI answers | Local LLM takes about 235 s per excerpt | Retrieval-only answers: ranked exact passages or "not enough evidence" |
| Upload a filing | Paste only | Add `.txt` upload read in the browser; PDF and HTML marked not implemented |
| Relationship graph | No data | "Not implemented" |
| Login, Postgres, jobs | Exist only in the unused `backend/` | System page reports them as not connected |

### Technical risks
- **Research integrity:** any new list or chart that scores dataset rows could score test years. All new scoring goes
  through the existing profile rules, with a test.
- **No authentication** on the serving API. Acceptable only while it listens on this computer. Case routes check the
  host name; other routes do not.
- **Two backends.** Merging them is a separate project (Postgres, ML packages in the container, ownership of cases).
- **Cases** are one unencrypted SQLite file with no backup and no schema version.
- **CI** has no ML or serving test job.
- `react-router-dom`, `recharts`, `react-query`, `axios`, `clsx` and `tailwind-merge` are installed and unused.
- README lists `docs/EVALUATION.md` and `docs/RESEARCH_METHODOLOGY.md`, which are not in the repository.
- `docs/EXPANSION_PLAN.md` Phases 1 and 2 still await acceptance, and its Phase 6 (command center) integrates only
  accepted work. Approving this plan should be read as accepting them, or they need review first.
- `ml/dataset/v2/` is untracked, and two document files have uncommitted edits. All are left alone.

## 5. Design

### Sitemap

| Group | Page | Route | Source |
|---|---|---|---|
| Intelligence | Overview | `/` | new `/overview` |
| | Company search | `/companies` | `/demos`, `/profiles` |
| | Company workspace | `/companies/:id` (Summary, Drivers, History, Peers) | `/investigate`, `/profiles/{id}` |
| | Investigations | `/cases`, `/cases/:id` | `/cases` |
| Analysis | Analyze filing | `/analyze` | existing form |
| | Compare | `/compare` | `/investigate`, profiles |
| | Evidence explorer | `/companies/:id/evidence` | `/investigate` plus passage index |
| | Ask the filing | `/companies/:id/ask` | new `/ask` |
| Research | Model intelligence | `/models` | `/evidence`, new `/models` |
| | Dataset and evaluation | `/models/data` | saved manifests and results |
| System | Status, About, Settings | `/system`, `/about`, `/settings` | `/system` |

"Saved cases" and "Case history" in the brief become filters of Investigations, not separate pages. Settings holds
only real options (reduce motion, density). Today's "Evidence" page (calibration) moves under Model intelligence.

### Visual system
- Tokens in `tailwind.config.js` using the brief's palette. Blue and cyan are identity; green, amber, red and gray are
  used only for risk level and status.
- Contribution direction: cyan for raising, violet-gray for lowering, always with a sign and a word.
- Contrast: `#697386` is below 4.5:1 on the dark backgrounds, so small text uses `#A7B0C0`. White on `#1677FF` is
  about 4.1:1, so filled buttons use a slightly darker blue.
- Type: Manrope or Inter, self-hosted; tabular figures for data. Large editorial headings on Overview only.
- Atmosphere: one `AmbientBackground` with two strengths (hero, workspace), CSS gradients, optional orbit SVG, slow
  drift on Overview only, none with reduced motion. Solid surfaces behind tables and filing text.
- Motion: CSS only.

### Components
`shell/` AppShell, Sidebar (collapsible), TopBar, mobile drawer. `ui/` Button, Panel, Tabs, Modal, Drawer, Tooltip,
Toast, Skeleton, EmptyState, ErrorState, RiskBadge, ScoreBar, PercentileIndicator. `features/` company, evidence,
compare, cases, ask, models, system. Shared data loading in one small hook with loading, error and retry states.

### Interaction rules
- Evidence explorer: signals left, MD&A text centre, metadata right; on small screens these become tabs. Clicking a
  term jumps to its occurrences. Search, filter by direction, copy citation (company, FY, filename, character range,
  text hash), add to case.
- Every unfinished control says "Not implemented" and is disabled.
- The risk statement "Risk signals identify filings worth reviewing. They do not establish fraud, wrongdoing, or
  intent." is always reachable in the shell and printed on every report.

## 6. API and database changes

All in `ml/serving`, additive. Existing responses keep their fields.

| Addition | Purpose |
|---|---|
| `GET /overview` | Counts, recent cases, example distribution |
| `GET /models` | Saved metrics by split with intervals. Never reads the ledger or scores anything |
| Passage index in the investigation | All passage positions, so the viewer can jump and search |
| `POST/DELETE /cases/{id}/evidence` | Bookmarked passages; the server checks the quote against the stored text |
| `GET /cases/{id}/events` | Timeline, written by the server |
| `GET /cases/{id}/report` | Report with notes, evidence, timeline, scores, peers, limitations |
| `POST /ask` | Keyword (BM25-style) passage retrieval with a refusal threshold |
| `/system` fields | Case database check, which data files exist, request latency |

SQLite: new tables `case_evidence` and `case_events`, versioned with `PRAGMA user_version`; existing rows untouched.
Closed cases refuse new evidence. No Postgres migration.

## 7. Implementation phases

Each phase ends with lint, type check, tests, build, a browser check at desktop and phone width, and a short report.

| # | Phase | Done when |
|---|---|---|
| 1 | Design system, shell, routing; existing pages moved in unchanged in behaviour | Every current feature works at its own URL; problems 1-3 and 5 fixed |
| 2 | Overview, company search, company workspace | Every number traces to an endpoint; withheld years stay blank |
| 3 | Evidence explorer | Highlights match stored positions, including non-ASCII text |
| 4 | Compare | Chosen companies, ratios, peers; method and sample size visible |
| 5 | Cases, timeline, report | Every report statement traces to a number or quoted passage |
| 6 | Model intelligence, system status | Splits never mixed; unavailable parts shown as such |
| 7 | Ask the filing | 20-30 question set reported, including unanswerable ones. A person must verify the answers |
| 8 | Accessibility and responsive pass, README, CI job for serving tests | All checks pass |

Semantic retrieval is optional after phase 7: `bge-small-en-v1.5` is already cached locally. It would be kept only if
it beats keyword search on the question set.

## 8. Files

**Change:** `frontend/src/**`, `frontend/tailwind.config.js`, `frontend/index.html`, `frontend/package.json`;
`ml/serving/api.py`, `cases.py`, `casefile.py`, `evidence.py` (additions only); new `ml/serving` modules and tests;
`README.md`, `.github/workflows/ci.yml` (phase 8).

**Do not change:** `ml/dataset/**`, `ml/evaluation/**`, `ml/modeling/**`, `ml/serving/serving_model.py`,
`build_artifact.py`, `profiles.py` scoring rules, the model artifact, submitted documents in `docs/`, `backend/`,
`infra/`.

**Dependencies:** one font package (`@fontsource-variable/manrope`, needs a download). Routing and charting
libraries are already installed. No motion or component library.

## 9. Defaults assumed (say if any is wrong)

1. Test years FY2004-2011 stay unscored.
2. Single user on this computer: no login, no Postgres; `backend/` untouched.
3. Ask the filing is retrieval only, with no language model.
4. No new look at the test set, no dataset v2, no change to models.
5. Commits only when asked.
