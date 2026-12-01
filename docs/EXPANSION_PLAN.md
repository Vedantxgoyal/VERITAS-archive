# VERITAS expansion plan

Revised 2026-11-29 after review. Each phase needs approval to start and has to pass its acceptance test
before the dashboard uses it.

## Rules

- Dataset v1, its splits, protocol and test ledger stay frozen.
- Say "risk" and "worth reviewing", never that a company committed fraud.
- Model explanations are shown separately from source evidence.
- Weak results are reported as weak. Downloads need approval; commits only on request.

## Phase 0: Baseline (done)

See `docs/baseline/PHASE0_BASELINE.md`.

## Phase 0.5: Fix baseline problems (done, see the follow-up in the baseline report)

- Return "insufficient input" instead of a risk level when too little is supplied. The thresholds are chosen
  from input coverage only, written down, and not tuned on outcomes.
- Add the missing ESLint configuration.
- Lock the ML and serving package versions.
- **Done when:** all checks pass and near-empty input gets no risk level.

## Phase 1: Evidence engine (built 2026-11-29, awaiting acceptance)

Code: `ml/serving/evidence.py`, `peers.py`, `casefile.py`; endpoints `/investigate` and `/casefile`.

Observed on the 16 real examples: company size is 50-78% of the movement in the fusion score and MD&A text
3-27%. The top attributed passages are mostly routine disclosures (segments, income taxes, hedging, credit
facilities). They show where the model's wording weight sits, not warning signs.

Open limits: no industry codes; peers and filing references only for inputs matching an example exactly;
the generic-term list is a judgement; the page layout has not been checked visually.

Original scope:

- Group ratios; show the size effect and imputed or clipped values.
- Passages: a documented attribution method over paragraphs, labelled as an approximation of what moved the
  text score, not proof of cause. Keep the original text, filing identifier and character positions.
- Handle generic and size-related terms openly (finding F2). Any filter changes the explanation only, never
  the score, and is disclosed.
- Peer groups: same fiscal year and similar size, plus industry only if reliable codes are available (not yet
  confirmed). Show group size and missing data; show nothing if the group is too small.
- Printable case file.
- **Done when:** every statement in a case file traces to a number or a passage.

## Phase 2: Company workspace (built 2026-11-30, awaiting acceptance)

Code: `ml/serving/profiles.py`, `make_profiles.py`, `cases.py`; endpoints `/profiles` and `/cases`.

Decisions: profiles cover only the real example companies. Research test and late years (FY2004-2011) are not
scored, to leave the frozen test results untouched, so each profile has a gap. Very short filing texts and
years outside the fit set get no score. Cases are a local file, unencrypted, for one user.

- Multi-year profiles. Training-period (in-sample) scores are prominently marked and not compared with
  held-out performance.
- Saved cases with status and notes.
- **Done when:** a case can be saved, closed and reopened.

## Phase 3: Dataset v2 (stopped 2026-11-30)

Draft label rules: `ml/dataset/v2/LABEL_RULES.md` (not frozen). First count (2026-11-30) **failed the stop
rule**: 96 test events against a minimum of 200, and 64 validation events against 75. Text not downloaded.
**Stopped** by decision on the same day. Phase 4 (models on v2) cannot start; it would need a new, dated
design that passes its own count. Phase 5 does not depend on v2.

- Before collecting data, write down: positive label, negative label, event date, public-availability date and
  exclusions. An 8-K Item 4.02 is a non-reliance disclosure, not proof of fraud, and negatives are "no known
  notice", not certified clean.
- Count matchable cases; stop if too few.
- No event may appear in more than one split. A company may recur across time periods; report results for
  previously seen and unseen companies separately.
- Use only information public on the prediction date.
- **Done when:** protocol and splits are frozen and leakage checks pass.

## Phase 4: Models on v2

- Before any test scoring, freeze the full candidate list, hyperparameters, metrics and comparisons.
- Choose on validation only. Score the frozen candidates once; no new candidate is tested on the same test set
  afterwards without being reported as exploratory.
- Keep a complete experiment ledger, including failed runs. Adjust for multiple comparisons.
- Order: size only, logistic regression, LightGBM, TF-IDF, small embeddings, fusion; anomaly detection as a
  separate signal.
- **Done when:** results with uncertainty ranges are reported, whatever they show.

## Phase 5: Ask the filing

- May start once Phase 1 has passage extraction and citations. It does not block Phases 2-4.
- Cited passages or "not enough evidence". Checked on 20-30 questions with known answers. Never feeds
  prediction features.

## Phase 6: Command center

- Integrates only capabilities that passed their own acceptance tests. Adds upload, login and background jobs.

## Phase 7: Relationship graph

- Starts only after data sources and value are shown. Connections are leads to check, never guilt.

## Phase 8: Release

- Tests, Docker, audits, model card, report and demo.
