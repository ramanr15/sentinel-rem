"""Inference helpers fixed in the pre-registration.

* Simulation: the independent unit is the simulated session (seed). Paired
  differences (policy minus sentinel) per session; bootstrap CI, paired t,
  Wilcoxon, Holm across the pre-declared comparison family.
* Hardware: one or few sessions, so the unit is the batch, and batches are
  autocorrelated. We use a moving-block bootstrap over batches for the CI and a
  block sign-flip permutation test for the p-value.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


def holm(pvals):
    p = np.asarray(pvals, float)
    order = np.argsort(p)
    adj = np.empty_like(p)
    run = 0.0
    for r, i in enumerate(order):
        run = max(run, (len(p) - r) * p[i])
        adj[i] = min(1.0, run)
    return adj


def paired_summary(diff, rng, B=10000):
    diff = np.asarray(diff, float)
    boots = rng.choice(diff, size=(B, len(diff)), replace=True).mean(1)
    lo, hi = np.quantile(boots, [0.025, 0.975])
    t_p = stats.ttest_1samp(diff, 0.0).pvalue if len(diff) > 1 else np.nan
    try:
        w_p = stats.wilcoxon(diff).pvalue
    except ValueError:
        w_p = np.nan
    return {"mean": diff.mean(), "ci_lo": lo, "ci_hi": hi, "p_t": t_p, "p_w": w_p, "n_sessions": len(diff)}


def block_bootstrap_ci(diff, rng, block=3, B=10000):
    x = np.asarray(diff, float)
    T = len(x)
    nb = int(np.ceil(T / block))
    starts = rng.integers(0, T - block + 1, size=(B, nb))
    idx = (starts[:, :, None] + np.arange(block)).reshape(B, -1)[:, :T]
    m = x[idx].mean(1)
    return tuple(np.quantile(m, [0.025, 0.975]))


def block_signflip_p(diff, rng, block=3, B=20000):
    x = np.asarray(diff, float)
    T = len(x)
    blocks = np.arange(T) // block
    nb = blocks.max() + 1
    obs = abs(x.mean())
    signs = rng.choice([-1.0, 1.0], size=(B, nb))[:, blocks]
    null = np.abs((signs * x).mean(1))
    return (1 + np.sum(null >= obs - 1e-15)) / (B + 1)


def compare_hardware(per_batch: pd.DataFrame, ref="sentinel", rng=None, block=3):
    """per_batch: index t, columns = policies, values = mean abs error that batch."""
    rng = rng or np.random.default_rng(0)
    out = []
    for pol in per_batch.columns:
        if pol == ref:
            continue
        d = (per_batch[pol] - per_batch[ref]).dropna().values
        lo, hi = block_bootstrap_ci(d, rng, block)
        out.append({"baseline": pol, "mean_diff": d.mean(), "ci_lo": lo, "ci_hi": hi,
                    "p_perm": block_signflip_p(d, rng, block), "T": len(d)})
    res = pd.DataFrame(out)
    if len(res):
        res["p_holm"] = holm(res.p_perm.values)
    return res


def exact_signflip_p(diff, alternative="greater"):
    """Exact sign-flip (randomisation) test of mean(diff) = 0 over all 2^k sign patterns.

    Valid for small k (k <= 20). With k post-change batches the smallest attainable
    one-sided p-value is 2^-k, so k >= 5 is needed to reach p < 0.05.
    """
    x = np.asarray(diff, float)
    k = len(x)
    if k == 0:
        return np.nan
    if k <= 20:
        signs = 1 - 2 * ((np.arange(2 ** k)[:, None] >> np.arange(k)) & 1)
    else:  # Monte Carlo over 2^18 random sign patterns for long series
        signs = 1 - 2 * np.random.default_rng(0).integers(0, 2, size=(2 ** 18, k))
    null = (signs * np.abs(x)).mean(1)
    obs = x.mean()
    if alternative == "greater":
        return float(np.mean(null >= obs - 1e-15))
    return float(np.mean(np.abs(null) >= abs(obs) - 1e-15))


def pooled_signflip_p(diffs_by_session, rng=None, B=50000):
    """One-sided sign-flip test pooling sessions (each batch difference keeps its own sign flip)."""
    rng = rng or np.random.default_rng(0)
    x = np.concatenate([np.asarray(d, float) for d in diffs_by_session])
    if len(x) <= 20:
        return exact_signflip_p(x)
    signs = rng.choice([-1.0, 1.0], size=(B, len(x)))
    null = (signs * np.abs(x)).mean(1)
    return float((1 + np.sum(null >= x.mean() - 1e-15)) / (B + 1))
