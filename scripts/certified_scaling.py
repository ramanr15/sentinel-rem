"""Certified detector at device scale: power, delay, false alarms, shots and classical time (review request).

Same model as scripts/detection_power.py (production ExactChangeDetector, fresh restarts,
alpha_run = 0.024, base rate 0.03, change of P(0|1) by delta at batch 7 of 13), but the
union-bound threshold is that of an n-qubit device monitored with the four-circuit construction
and split channels: C = 4n channels, log-threshold log(4n / 0.024). A change on k qubits reaches
2k channels. Channels are independent given the rates, so detection is the first alarm among the
affected channels; the false-alarm probability per session is bounded by alpha_run at every n
(Prop. 3), which no simulation of this size can resolve, so it is not re-estimated here.

Also reported: sentinel shots per batch (4 m, independent of n), and the measured classical
time of one detector update for all 4n channels.

    python scripts/certified_scaling.py [n ...]   (or --combine to merge per-n files)
Output: results/certified_scaling/{power.csv, timing.csv, budget.csv}
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.monitor import ExactChangeDetector  # noqa: E402

P0, CHANGE, T, SIMS = 0.03, 7, 13, 400
DELTAS, SHOTS, QUBITS = (0.04, 0.08), (200, 400, 800, 1600), (1, 3, 10)
OUT = ROOT / "results" / "certified_scaling"


def loc(k, m):
    x = np.zeros((1, 2, 2))
    x[0, 1, 0], x[0, 1, 1], x[0, 0, 0] = k, m - k, 1
    return x


def first_alarm(rng, delta, m, channels):
    d = ExactChangeDetector(n=1, alpha_run=0.024, reset_mode="fresh", channels=channels)
    d.seed(loc(rng.binomial(2 * m, P0), 2 * m))
    for t in range(1, T + 1):
        p = P0 + (delta if t >= CHANGE else 0.0)
        if d.update(loc(rng.binomial(m, p), m))["alarm"]:
            return t
    return np.inf


def power(n):
    rng = np.random.default_rng(1000 + n)
    rows = []
    kmax = 2 * max(QUBITS)
    for delta in DELTAS:
        for m in SHOTS:
            fa = np.array([[first_alarm(rng, delta, m, 4 * n) for _ in range(kmax)] for _ in range(SIMS)])
            for q in [q for q in QUBITS if q <= n]:
                first = fa[:, :2 * q].min(axis=1)
                hit = (first >= CHANGE) & (first <= CHANGE + 6)
                delay = (first[hit] - CHANGE).mean() if hit.any() else np.nan
                rows.append({"n": n, "channels": 4 * n, "log_threshold": round(float(np.log(4 * n / 0.024)), 2),
                             "delta": delta, "shots": m, "qubits_changed": q, "detect_within_7": hit.mean(),
                             "mean_delay": round(float(delay), 2), "early": float((first < CHANGE).mean()),
                             "sentinel_shots_per_batch": 4 * m})
            print(n, delta, m, flush=True)
    return rows


def timing(n, reps=30):
    rng = np.random.default_rng(5)
    m = 200
    d = ExactChangeDetector(n=n, alpha_run=0.024, reset_mode="fresh", channels=4 * n)

    def counts():
        x = np.zeros((n, 2, 2))
        k0, k1 = rng.binomial(m, P0, n), rng.binomial(m, P0, n)
        x[:, 0, 1], x[:, 0, 0], x[:, 1, 0], x[:, 1, 1] = k0, m - k0, k1, m - k1
        return x
    d.seed(counts())
    for _ in range(11):
        d.update(counts())
    t = time.perf_counter()
    for _ in range(reps):
        d.update(counts())
    return {"n": n, "ms_per_batch_update": round(1000 * (time.perf_counter() - t) / reps, 2)}


def budget(df):
    rows = []
    for (n, delta, q), g in df.groupby(["n", "delta", "qubits_changed"]):
        r = {"n": n, "delta": delta, "qubits_changed": q}
        for target in (0.8, 0.9, 0.95):
            ok = g[g.detect_within_7 >= target].shots
            r[f"shots_for_{int(100 * target)}"] = int(ok.min()) if len(ok) else ">1600"
        rows.append(r)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    args = sys.argv[1:]
    if args != ["--combine"]:
        for n in ([int(x) for x in args] or [6, 54, 100, 150]):
            pd.DataFrame(power(n)).to_csv(OUT / f"power_n{n}.csv", index=False)
    parts = sorted(OUT.glob("power_n*.csv"))
    df = pd.concat([pd.read_csv(p) for p in parts], ignore_index=True)
    df = df[df.qubits_changed <= df.n]
    df.to_csv(OUT / "power.csv", index=False)
    pd.DataFrame([timing(n) for n in sorted(df.n.unique())]).to_csv(OUT / "timing.csv", index=False)
    b = budget(df)
    b.to_csv(OUT / "budget.csv", index=False)
    print(b.to_string(index=False))
    print(pd.read_csv(OUT / "timing.csv").to_string(index=False))
