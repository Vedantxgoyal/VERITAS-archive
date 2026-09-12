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

## Model Selection — status: PENDING PILOT

Per Section 6, the following is a *procedure*, not a decision made in advance:

```
Hardware inspection (done above)
        ↓
Candidate local models: llama3.2:3b, qwen2.5:3b, phi3:mini (2-4B class, CPU-feasible on 4 threads / 16GB RAM)
        ↓
20-example structured-extraction pilot   ← NOT YET RUN
        ↓
Validity + consistency + latency check   ← NOT YET RUN
        ↓
Select model                              ← NOT YET DECIDED
        ↓
Freeze model version + prompt version for the full run
```

Given the CPU-only, 2-core constraint, expect to lean toward the smallest viable candidate
(likely `phi3:mini` or `qwen2.5:3b`) unless the pilot shows a larger model is still fast
enough for overnight batch extraction. **Do not write LLM extraction code before this pilot
runs and this section is updated with the actual selection, prompt version, and measured
latency/consistency numbers.**

### Embedding model (candidate, per Section 6)

`all-MiniLM-L6-v2` — fast, CPU-friendly, well-proven for retrieval. No larger alternative is
justified given the hardware above; confirm during Phase 2 (feature pipeline) rather than
re-litigating here.

### Reranker model (candidate, per Section 6)

`cross-encoder/ms-marco-MiniLM-L-6-v2`.

## Fusion model family — status: TBD (Section 8 / Section 15 research gate)

GBM (XGBoost/LightGBM) vs. logistic regression fusion will be decided empirically once the
dataset is built and temporal-split sample sizes are known (expected ~1,000 firm-year events
total, so train-split size after splitting may be too small for GBM to avoid overfitting).
Not decided yet — do not hardcode this choice into scaffolding.

## Change log

- 2026-09-13: Initial hardware check run and documented. No models selected yet.
