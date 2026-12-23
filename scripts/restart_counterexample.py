"""Example 3.3: the fresh-restart condition of Proposition 3 / Corollary 3.1 cannot be dropped.

Monitor (valid per fresh segment at level a, by construction): a segment's first batch is its
reference X_0; the monitor alarms at its second batch if |X_1 - X_0| > c, with c set so that
P(|X_1 - X_0| > c) = a when both batches come from the same rate, and never tests again in that
segment. Under fresh restarts (R-F) the batch after an alarm is the next reference, and
Corollary 3.1 gives at most a/(1-a) expected false alarms in a change-free session. Under
alarm-batch restarts (R-A) the alarm batch, selected because it was extreme, is the next
reference, the next test fails with probability q > a, and the expected count is a/(1-q) in a
long session.

Batches are binomial counts (m shots at rate 0.03), as on the sentinel channels; c is the
(1-a) quantile of |X_1 - X_0| from 10^6 simulated pairs. Sessions of T = 200 batches.

    python scripts/restart_counterexample.py
Output: results/restart_counterexample.csv
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
P0, T, N = 0.03, 200, 20000


def session(rng, m, c, mode):
    X = rng.binomial(m, P0, size=T)
    fa, i = 0, 0
    ref = X[0]; i = 1
    tested = False
    while i < T:
        x = X[i]
        if not tested:
            tested = True
            if abs(x - ref) > c:
                fa += 1
                if mode == "R-A":
                    ref, tested = x, False; i += 1; continue
                if i + 1 < T:                       # R-F: the next batch is the new reference
                    ref, tested = X[i + 1], False; i += 2; continue
                break
        i += 1
    return fa


rows = []
rng = np.random.default_rng(11)
for m in (50, 200):
    pair = np.abs(rng.binomial(m, P0, 10 ** 6) - rng.binomial(m, P0, 10 ** 6))
    for a in (0.05, 0.1, 0.2):
        c = np.quantile(pair, 1 - a)                # alarm if |diff| > c
        a_exact = float((pair > c).mean())
        x0 = rng.binomial(m, P0, 10 ** 6); x1 = rng.binomial(m, P0, 10 ** 6); x2 = rng.binomial(m, P0, 10 ** 6)
        sel = np.abs(x1 - x0) > c
        q = float((np.abs(x2[sel] - x1[sel]) > c).mean())
        for mode in ("R-F", "R-A"):
            f = np.array([session(rng, m, c, mode) for _ in range(N)])
            rows.append({"m": m, "alpha_exact": a_exact, "q_after_selected": q, "restart": mode,
                         "mean_false_alarms": float(f.mean()), "se": float(f.std() / np.sqrt(N)),
                         "bound_RF": a_exact / (1 - a_exact), "long_session_RA": a_exact / (1 - q)})
            print(rows[-1], flush=True)
pd.DataFrame(rows).to_csv(ROOT / "results" / "restart_counterexample.csv", index=False)
