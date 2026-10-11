# MODEL_CARD.md

## Hardware Check (Section 6 — run 2026-09-13)

| Component | Result |
|---|---|
| CPU | Intel Core i3-10110U, 2 physical cores / 4 logical processors |
| RAM | 15.85 GB total |
| GPU | Intel UHD Graphics (integrated) — 1 GB shared, no CUDA / no dedicated VRAM |
| Disk (C:) | ~14.7 GB free — **tight**, see note below |
| Disk (D:) | ~287 GB free (project + data live here) |
| Ollama | Installed, client v0.17.1, daemon not yet running |
| Docker | 29.6.2 |
| Python | 3.12.3 |
| Node | v22.16.0 |

**Conclusion: CPU-only inference, no discrete GPU.** Per Section 6's fallback rule, LLM
structured extraction (Section 8) will run as an offline/overnight batch job rather than a
real-time path — this is acceptable because prediction generation is not latency-critical.

**Disk-space risk:** system drive (C:) has only ~14.7 GB free. Docker images, Postgres
volumes, and Ollama model weights (several GB each) will strain this if they default to C:.
Action items before pulling model weights or bringing containers up for real:
- Point Docker Desktop's WSL2 virtual disk / data-root at a location on D: if not already.
- Set `OLLAMA_MODELS` environment variable to a D:\ path before pulling any model.
- Keep `ml/data/raw` (EDGAR/AAER corpora) on D: — already the case since the whole repo lives
  on D:\Projects\VERITAS.

## Models (research checkpoint, 2026-10-07)

Population: 64,749 text-eligible firm-years, 599 positives (AAER-based labels). Split: train FY1994-2001,
validation 2002-2003, test 2004-2008, late 2009-2011 (frozen; see `ml/dataset/EXPERIMENT_PROTOCOL.md`).

| Model | Learner | Val PR-AUC | Test PR-AUC | Test ROC-AUC |
|---|---|---:|---:|---:|
| Financial | logistic regression, C=0.1, 49-feature set (14 ratios, 27 items over assets, log assets, 3 Altman and 4 Beneish components; 58 model inputs with missing-value indicators) | 0.0487 | 0.0174 | 0.659 |
| MD&A NLP | word 1-2-gram TF-IDF + logistic regression, C=0.1, balanced | 0.0405 | 0.0180 | 0.653 |
| Financial + NLP | logistic regression on financial features + out-of-fold NLP score, C=0.1 | 0.0500 | 0.0188 | 0.664 |

Fusion is out-of-fold stacking: the NLP score of every training row comes from an NLP model that never saw
that row (5 folds grouped by firm, IDF and preprocessing refit per fold). Scores are logits of logistic
regressions, not calibrated probabilities. Financial + NLP minus Financial on test: +0.0014 PR-AUC, 95% CI
[+0.00001, +0.0070]; late period -0.0005. The effect is small, not robust across periods, and the test set
is underpowered for modest gains. Firm size explains a substantial part of the signal (size-only validation
PR-AUC 0.0369).

Intended use: research prototype for historical fraud-risk classification. Not a determination of fraud;
not for investment, legal or regulatory decisions.

## LLM component - status: UNRESOLVED

Pilot on 2026-10-06, `llama3.2:3b` via Ollama, CPU only: about 235 s per 6,000-character excerpt, 3.7 generated
tokens/s, 2.5 GB RAM, valid JSON 6/6, deterministic at temperature 0. Projected corpus time is about 176 days,
so the full-corpus LLM experiment is not run. A lightweight embedding model would be a separate, documented
experiment. Results: `ml/evaluation/results/llm_feasibility.json`.

## Change log

- 2026-09-13: Initial hardware check run and documented.
- 2026-10-07: Baselines, fusion and power analysis completed; LLM pilot recorded; section on the stale
  "model selection pending" plan replaced with measured results.
