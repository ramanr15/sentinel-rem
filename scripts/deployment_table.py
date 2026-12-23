"""Deployment table: choose the false-alarm budget and the shots per channel before a job (review request).

Six-qubit block, 24 split channels, production ExactChangeDetector with fresh restarts, a change of
P(0|1) by delta on one qubit (two channels) at batch 7 of 13, base rate 0.03. For each alpha_run in
{0.01, 0.024, 0.1} and m in {200, 400, 800, 1600}: probability of detection within seven batches,
E[B] (batches from the change to the first alarm, inclusive; 7 if none) and the Proposition 4 bound
on the accumulated squared rate error, with E[S] <= 2 + 2 alpha / (1 - alpha).

    python scripts/deployment_table.py
Output: results/deployment_table.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.monitor import ExactChangeDetector  # noqa: E402

P0, CHANGE, T, SIMS = 0.03, 7, 13, 300


def loc(k, m):
    x = np.zeros((1, 2, 2))
    x[0, 1, 0], x[0, 1, 1], x[0, 0, 0] = k, m - k, 1
    return x


def first_alarm(rng, delta, m, alpha):
    d = ExactChangeDetector(n=1, alpha_run=alpha, reset_mode="fresh", channels=24)
    d.seed(loc(rng.binomial(2 * m, P0), 2 * m))
    for t in range(1, T + 1):
        if d.update(loc(rng.binomial(m, P0 + (delta if t >= CHANGE else 0.0)), m))["alarm"]:
            return t
    return np.inf


rows = []
for alpha in (0.01, 0.024, 0.1):
    for delta in (0.02, 0.04, 0.08):
        for m in (200, 400, 800, 1600):
            rng = np.random.default_rng(int(1e4 * alpha) + int(1e3 * delta) + m)
            f = np.array([[first_alarm(rng, delta, m, alpha) for _ in range(2)] for _ in range(SIMS)]).min(axis=1)
            hit = (f >= CHANGE) & (f <= T)
            B = np.where(hit, f - CHANGE + 1, T - CHANGE + 1)
            s2 = (P0 + delta) * (1 - P0 - delta)
            ES = 2 + 2 * alpha / (1 - alpha)
            bound = 2 * s2 * (1 + np.log(T)) / m * ES + 2 * delta ** 2 * B.mean()
            rows.append({"alpha_run": alpha, "delta": delta, "shots": m, "sentinel_shots_per_batch": 4 * m,
                         "detect_within_7": hit.mean(), "E_B": B.mean(), "bound": bound})
        print(alpha, delta, flush=True)
df = pd.DataFrame(rows)
df.to_csv(ROOT / "results" / "deployment_table.csv", index=False)
print(df.round(4).to_string(index=False))
