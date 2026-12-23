"""Adaptive allocation of sentinel shots (review request 4.3): power at a fixed total budget.

Every split channel carries its own plug-in-free e-process; the certified alarm fires when any
channel's log-statistic reaches log(C / alpha_run). Corollary 2.1: the per-segment bound still
holds when the shots m_{c,t} given to channel c in batch t are chosen from the data before batch t
(each likelihood ratio in the mixture stays a martingale under predictable sample sizes), so shots
can be moved to the channels whose evidence is highest without touching the guarantee.

Rule tested (budget per batch C*m, as in the uniform design):
  uniform     every channel gets m
  adaptive    a fraction f of the budget goes in equal parts to the q channels with the largest
              current log-statistic (ties broken at random), the rest is spread equally over all
              channels; f = 0.5, q = 2

n-qubit block, C = 4n split channels, base rate 0.03, one qubit's P(0|1) changes by delta at batch 7
(its two |1>-prepared split channels change), 13 batches, initial block 2m per channel, fresh restarts.
Reported: detection within seven batches of the change, mean delay, and alarms before the change
(false alarms); plus 2000 change-free sessions per setting under the adaptive rule.

    python scripts/adaptive_allocation.py
Output: results/adaptive_allocation.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.monitor import ExactChangeDetector  # noqa: E402

P0, CHANGE, T = 0.03, 7, 13
F, Q = 0.5, 2


def counts(k, m):
    """(C,) flips and shots -> local array (C/2, 2, 2) whose _split returns them."""
    C = k.size
    x = np.zeros((C // 2, 2, 2))
    k2, m2 = k.reshape(-1, 2), m.reshape(-1, 2)
    x[:, 0, 1], x[:, 0, 0] = k2[:, 0], m2[:, 0] - k2[:, 0]
    x[:, 1, 0], x[:, 1, 1] = k2[:, 1], m2[:, 1] - k2[:, 1]
    return x


def session(rng, n, m, delta, rule):
    C = 4 * n
    d = ExactChangeDetector(n=C // 2, alpha_run=0.024, reset_mode="fresh", channels=C)
    m0 = np.full(C, 2 * m)
    d.seed(counts(rng.binomial(m0, P0), m0))
    stat = np.zeros(C)
    changed = np.array([0, 1])                       # the changed qubit's two |1>-prepared channels
    for t in range(1, T + 1):
        if rule == "adaptive":
            base = np.full(C, (1 - F) * C * m / C)
            top = np.lexsort((rng.random(C), -stat))[:Q]
            base[top] += F * C * m / Q
            mt = np.floor(base).astype(int)
        else:
            mt = np.full(C, m)
        p = np.full(C, P0)
        if t >= CHANGE:
            p[changed] += delta
        rec = d.update(counts(rng.binomial(mt, p), mt))
        if rec["alarm"]:
            return t
        s = d.log_stat().reshape(-1)
        stat = np.where(np.isfinite(s), s, 0.0)
    return np.inf


def main():
    rng = np.random.default_rng(42)
    rows = []
    for n in (6, 54):
        for m in (200, 400):
            for delta in (0.0, 0.02, 0.04):
                for rule in ("uniform", "adaptive"):
                    sims = 2000 if delta == 0 else 400
                    if delta == 0 and rule == "uniform":
                        continue
                    if n == 54:
                        sims //= 4
                    fa = np.array([session(rng, n, m, delta, rule) for _ in range(sims)])
                    hit = (fa >= CHANGE) & (fa <= CHANGE + 6)
                    rows.append({"n": n, "shots_per_channel": m, "delta": delta, "rule": rule, "sessions": sims,
                                 "detect_within_7": hit.mean() if delta else np.nan,
                                 "mean_delay": float((fa[hit] - CHANGE).mean()) if hit.any() else np.nan,
                                 "alarms_before_change": float((fa < CHANGE).mean()) if delta else float(np.isfinite(fa).mean())})
                    print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv(ROOT / "results" / "adaptive_allocation.csv", index=False)


if __name__ == "__main__":
    main()
