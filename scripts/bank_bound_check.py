"""Corollary 4.1 (forgetting bank with fresh restarts): numerical check (review request).

One channel, m sentinel shots per batch, an initial block of m0, rate p before batch tau and
p + delta from tau on, T batches, the certified detector (24-channel threshold, fresh restart).
Estimators:
  memory lambda   exponentially forgetting pooled rate of the current segment (no prior),
                  sum_j lambda^j k_{t-j} / sum_j lambda^j m_{t-j}; restart clears it and the next
                  segment begins at the batch after the alarm (the alarm batch stays with the old one)
  bank            the fixed-share mixture of the memories Lambda = {1, 0.9, 0.7, 0.4}, weights
                  updated by each memory's Beta-binomial predictive probability of the new counts
                  (Jeffreys pseudo-counts in the predictive only), fixed share 0.05; reset to
                  uniform weights at a restart
The corollary bounds the bank's accumulated squared rate error by the sum over memories of

    2 s^2 G(lambda, T) / m * E[S]  +  2 delta^2 E[ sum_{k < B} rho_k(lambda)^2 ],
    G(lambda, T) = sum_{n=1}^{T} (1 - lambda) / (1 - lambda^n)     (= sum 1/n at lambda = 1),
    rho_k(lambda) = lambda^{k+1} W / (lambda^{k+1} W + m (1 - lambda^{k+1}) / (1 - lambda)),
    W = m0 + m (tau - 1)  (all pre-change shots; an upper bound on the pre-change weight),

with S the number of segments and B the batches from tau to the first alarm at or after tau
(inclusive), both estimated from the same runs.

    python scripts/bank_bound_check.py
Output: results/bank_bound_check.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import betaln

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.monitor import ExactChangeDetector  # noqa: E402

P, T, TAU, M0, SIMS, ETA = 0.03, 12, 6, 400, 1500, 0.05
LAMS = np.array([1.0, 0.9, 0.7, 0.4])


def loc(k, m):
    x = np.zeros((1, 2, 2))
    x[0, 1, 0], x[0, 1, 1], x[0, 0, 0] = k, m - k, 1
    return x


def run(delta, m, rng):
    d = ExactChangeDetector(n=1, alpha_run=0.024, reset_mode="fresh", channels=24)
    k0 = rng.binomial(M0, P)
    d.seed(loc(k0, M0))
    K = np.full(4, float(k0))
    N = np.full(4, float(M0))
    w = np.full(4, 0.25)
    loss_mem, loss_bank, S, first = np.zeros(4), 0.0, 1, None
    for t in range(1, T + 1):
        p = P + (delta if t >= TAU else 0.0)
        k = rng.binomial(m, p)
        # predictive weights (before absorbing batch t)
        a, b = K + 0.5, N - K + 0.5
        lp = betaln(a + k, b + m - k) - betaln(a, b)
        w = w * np.exp(lp - lp.max())
        w = (1 - ETA) * w / w.sum() + ETA / 4
        K = LAMS * K + k
        N = LAMS * N + m
        est = K / N
        loss_mem += (est - p) ** 2
        loss_bank += (w @ est - p) ** 2
        if d.update(loc(k, m))["alarm"]:
            if first is None and t >= TAU:
                first = t
            if t < T:
                K[:], N[:], w[:] = 0.0, 0.0, 0.25
                S += 1
    B = (first - TAU + 1) if first is not None else T - TAU + 1
    return loss_bank, loss_mem, S, B


def G(lam, T):
    n = np.arange(1, T + 1)
    return float(np.sum(1.0 / n)) if lam == 1 else float(np.sum((1 - lam) / (1 - lam ** n)))


def bias_sum(lam, B, m, delta):
    W = M0 + m * (TAU - 1)
    s = 0.0
    for k in range(B):
        post = m * (k + 1) if lam == 1 else m * (1 - lam ** (k + 1)) / (1 - lam)
        rho = lam ** (k + 1) * W / (lam ** (k + 1) * W + post)
        s += rho ** 2
    return s


rows = []
rng = np.random.default_rng(21)
for delta in (0.0, 0.04, 0.08):
    for m in (200, 400):
        res = [run(delta, m, rng) for _ in range(SIMS)]
        Lb = np.array([r[0] for r in res])
        Lm = np.array([r[1] for r in res])
        S = np.array([r[2] for r in res])
        Bs = [r[3] for r in res]
        s2 = (P + delta) * (1 - P - delta)
        bound = sum(2 * s2 * G(l, T) / m * S.mean() + (2 * delta ** 2 * np.mean([bias_sum(l, b, m, delta) for b in Bs]) if delta else 0.0)
                    for l in LAMS)
        rows.append({"delta": delta, "m": m, "bank_loss": Lb.mean(), "memory_losses": np.round(Lm.mean(0), 5).tolist(),
                     "bound_sum_over_memories": bound, "ratio": bound / Lb.mean(), "holds": bool(Lb.mean() <= bound)})
        print(rows[-1], flush=True)
pd.DataFrame(rows).to_csv(ROOT / "results" / "bank_bound_check.csv", index=False)
