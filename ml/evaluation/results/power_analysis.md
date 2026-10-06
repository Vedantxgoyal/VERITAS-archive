# Power analysis: paired PR-AUC comparison on the frozen test set

Test composition: 145 positives, 15,756 negatives, 5,095 firms, prevalence 0.91%. Nothing was scored.

## Assumptions

- Baseline scorer calibrated to ROC-AUC 0.659 and mean PR-AUC 0.0174 (mu 0.552, positive sd 0.904).
- The alternative scorer has the same noise structure and a larger positive shift so that its mean PR-AUC equals the target.
- Within-class correlation between the two scorers: rho in [0.3, 0.58, 0.6, 0.85]. The saved Baseline 1 / Baseline 2 test scores have Spearman 0.62 (negatives) and 0.55 (positives).
- Decision rule: firm-level paired bootstrap (200 resamples), detected when the 95% interval lower bound is above 0. 300 simulated test sets per cell (power s.e. up to 0.029).

## Power by target PR-AUC

| Target PR-AUC | Relative gain | power (rho=0.3) | power (rho=0.58) | power (rho=0.6) | power (rho=0.85) |
|---:|---:|---:|---:|---:|---:|
| 0.0174 | +0% | 0.03 | 0.02 | 0.02 | 0.03 |
| 0.0191 | +10% | 0.09 | 0.11 | 0.13 | 0.15 |
| 0.0200 | +15% | 0.13 | 0.18 | 0.19 | 0.35 |
| 0.0209 | +20% | 0.20 | 0.23 | 0.24 | 0.48 |
| 0.0226 | +30% | 0.31 | 0.43 | 0.46 | 0.74 |
| 0.0250 | +44% | 0.53 | 0.65 | 0.65 | 0.89 |
| 0.0261 | +50% | 0.61 | 0.75 | 0.74 | 0.92 |
| 0.0300 | +72% | 0.76 | 0.84 | 0.85 | 0.97 |
| 0.0348 | +100% | 0.89 | 0.92 | 0.94 | 0.99 |
| 0.0350 | +101% | 0.89 | 0.91 | 0.94 | 0.99 |
| 0.0400 | +130% | 0.92 | 0.97 | 0.98 | 1.00 |
| 0.0500 | +187% | 1.00 | 1.00 | 1.00 | 1.00 |
| 0.0600 | +245% | 1.00 | 1.00 | 1.00 | 1.00 |

The first row (no improvement) is the false-positive rate of the decision rule; it should be about 0.025.

## Smallest improvement detected with 80% power

- rho 0.3: PR-AUC about 0.0316 (+82% relative)
- rho 0.58: PR-AUC about 0.0284 (+63% relative)
- rho 0.6: PR-AUC about 0.0283 (+63% relative)
- rho 0.85: PR-AUC about 0.0236 (+35% relative)
