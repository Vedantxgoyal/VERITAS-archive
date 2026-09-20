import numpy as np

rng = np.random.default_rng(20260920)


def average_precision(scores, labels):
    order = np.argsort(-scores, kind="stable")
    hits = labels[order]
    cumulative_hits = np.cumsum(hits)
    ranks = np.arange(1, len(hits) + 1)
    return float((cumulative_hits[hits == 1] / ranks[hits == 1]).mean())


def draw(n_pos, n_neg, d_base, d_extra):
    labels = np.concatenate([np.ones(n_pos), np.zeros(n_neg)]).astype(int)
    shift_base = np.where(labels == 1, d_base, 0.0)
    shift_extra = np.where(labels == 1, d_extra, 0.0)
    base_signal = rng.normal(size=labels.size) + shift_base
    extra_signal = rng.normal(size=labels.size) + shift_extra
    base_score = base_signal
    fusion_score = d_base * base_signal + d_extra * extra_signal
    return labels, base_score, fusion_score


def true_delta(d_base, d_extra, n_pos=4000, n_neg=80000):
    labels, base, fusion = draw(n_pos, n_neg, d_base, d_extra)
    return average_precision(base, labels), average_precision(fusion, labels)


def bootstrap_delta_ci(labels, base, fusion, n_boot):
    idx_pos = np.flatnonzero(labels == 1)
    idx_neg = np.flatnonzero(labels == 0)
    deltas = np.empty(n_boot)
    for i in range(n_boot):
        sample = np.concatenate(
            [rng.choice(idx_pos, idx_pos.size), rng.choice(idx_neg, idx_neg.size)]
        )
        deltas[i] = average_precision(fusion[sample], labels[sample]) - average_precision(
            base[sample], labels[sample]
        )
    return np.percentile(deltas, [2.5, 97.5])


def ap_half_width(labels, score, n_boot):
    idx_pos = np.flatnonzero(labels == 1)
    idx_neg = np.flatnonzero(labels == 0)
    values = np.empty(n_boot)
    for i in range(n_boot):
        sample = np.concatenate(
            [rng.choice(idx_pos, idx_pos.size), rng.choice(idx_neg, idx_neg.size)]
        )
        values[i] = average_precision(score[sample], labels[sample])
    low, high = np.percentile(values, [2.5, 97.5])
    return (high - low) / 2


D_BASE = 1.0
RATIO = 20
SIMS = 120
BOOT = 250

print(f"baseline signal d={D_BASE}, control:positive ratio 1:{RATIO}, sims={SIMS}, bootstrap={BOOT}")
print("\nTrue population PR-AUC (large sample):")
for d_extra in (0.3, 0.5, 0.7, 0.9):
    base_ap, fusion_ap = true_delta(D_BASE, d_extra)
    print(f"  added signal d={d_extra}: baseline={base_ap:.3f} fusion={fusion_ap:.3f} delta={fusion_ap - base_ap:+.3f}")

print("\nCI half-width of one model's PR-AUC and power of paired bootstrap test (upper bound: no model-fitting noise):")
for n_pos in (60, 100, 150):
    n_neg = n_pos * RATIO
    labels, base, _ = draw(n_pos, n_neg, D_BASE, 0.5)
    half = np.mean([ap_half_width(*(lambda l, b, f: (l, b))(*draw(n_pos, n_neg, D_BASE, 0.5)), BOOT) for _ in range(20)])
    print(f"\ntest positives={n_pos} (controls={n_neg}): baseline PR-AUC 95% CI half-width ~ +/-{half:.3f}")
    for d_extra in (0.3, 0.5, 0.7, 0.9):
        base_ap, fusion_ap = true_delta(D_BASE, d_extra)
        rejections = 0
        for _ in range(SIMS):
            labels, base, fusion = draw(n_pos, n_neg, D_BASE, d_extra)
            low, _ = bootstrap_delta_ci(labels, base, fusion, BOOT)
            rejections += low > 0
        print(f"  true delta PR-AUC={fusion_ap - base_ap:+.3f} -> power={rejections / SIMS:.0%}")
