"""Proposition 7 (a sufficient condition for an alarm, and the delay it predicts): checks.

For a channel whose current segment began at row s, a candidate change at row j > s (i = j - s),
pre-change counts (k_0, M_0) and post-change counts (k_1, M_1) up to batch t, the certified
statistic satisfies, pathwise,

  log R_t >= G_t(j) - log(i(i+1)) - (1/2) log(M_0 M_1) - 2 log 2,
  G_t(j)  = log Lhat(k_0, M_0) + log Lhat(k_1, M_1) - log Lhat(k_0 + k_1, M_0 + M_1)   (two-sample GLR),

because the Jeffreys mixture loses at most (1/2) log M + log 2 to the maximised likelihood
(checked numerically for M up to 51 200). Hence an alarm is certain as soon as
G_t(j) >= log(C/alpha) + log(i(i+1)) + (1/2) log(M_0 M_1) + 2 log 2.
Replacing G by its value at expected counts, M_0 KL(p || pbar) + M_1 KL(q || pbar), gives a
predicted delay k*: the first k at which the condition holds.

Checks:
  1. sufficiency: in simulated sessions, every batch at which the condition holds (for the true
     change row) has an alarm by then;
  2. prediction: k* against the simulated mean delay and detection rate of
     results/certified_scaling/power.csv (one changed qubit, change at batch 7, seed 2m, n qubits).

    python scripts/delay_bound_check.py
Output: results/delay_bound_check.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.monitor import ExactChangeDetector, _log_mle  # noqa: E402

P0, CH, T, ALPHA = 0.03, 7, 13, 0.024


def kl(a, b):
    return a * np.log(a / b) + (1 - a) * np.log((1 - a) / (1 - b))


def predicted_k(n, delta, m):
    C = 4 * n
    M0 = 2 * m + (CH - 1) * m
    q = P0 + delta
    for k in range(1, 50):
        M1 = k * m
        pb = (M0 * P0 + M1 * q) / (M0 + M1)
        G = M0 * kl(P0, pb) + M1 * kl(q, pb)
        thr = np.log(C / ALPHA) + np.log(CH * (CH + 1)) + 0.5 * np.log(M0 * M1) + 2 * np.log(2)
        if G >= thr:
            return k
    return np.inf


def loc(k, m):
    x = np.zeros((1, 2, 2)); x[0, 1, 0], x[0, 1, 1], x[0, 0, 0] = k, m - k, 1
    return x


def sufficiency(n, delta, m, sims, rng):
    """Count batches where the condition holds but no alarm has occurred by then (must be 0)."""
    C = 4 * n
    viol = held = 0
    for _ in range(sims):
        d = ExactChangeDetector(n=1, alpha_run=ALPHA, reset_mode="fresh", channels=C)
        k0 = rng.binomial(2 * m, P0); d.seed(loc(k0, 2 * m))
        K0, M0 = k0, 2 * m
        K1 = M1 = 0
        alarmed = False
        for t in range(1, T + 1):
            p = P0 + (delta if t >= CH else 0.0)
            k = rng.binomial(m, p)
            rec = d.update(loc(k, m))
            if t < CH:
                K0 += k; M0 += m
            else:
                K1 += k; M1 += m
            alarmed = alarmed or rec["alarm"]
            if M1 > 0:
                G = float(_log_mle(K0, M0) + _log_mle(K1, M1) - _log_mle(K0 + K1, M0 + M1))
                thr = np.log(C / ALPHA) + np.log(CH * (CH + 1)) + 0.5 * np.log(M0 * M1) + 2 * np.log(2)
                if G >= thr:
                    held += 1
                    viol += not alarmed
            if rec["alarm"]:
                break
    return held, viol


power = pd.read_csv(ROOT / "results/certified_scaling/power.csv")
rows = []
rng = np.random.default_rng(3)
for n in (6, 20, 54, 100, 150, 200):
    for delta in (0.04, 0.08):
        for m in (200, 400, 800, 1600):
            g = power[(power.n == n) & (power.delta == delta) & (power.shots == m) & (power.qubits_changed == 1)]
            if g.empty:
                continue
            kstar = predicted_k(n, delta, m)
            r = {"n": n, "delta": delta, "m": m, "predicted_delay": (kstar - 1) if np.isfinite(kstar) else np.nan,
                 "sim_mean_delay": float(g.mean_delay.iloc[0]), "sim_detect_within_7": float(g.detect_within_7.iloc[0])}
            if n in (6, 54) and m in (200, 400):
                h, v = sufficiency(n, delta, m, 300, rng)
                r.update({"condition_held": h, "condition_held_without_alarm": v})
            rows.append(r)
            print(r, flush=True)
pd.DataFrame(rows).to_csv(ROOT / "results" / "delay_bound_check.csv", index=False)
