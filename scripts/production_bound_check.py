"""Theorem 4' (the production estimator, any number of changes): numerical check.

The production certified controller (src/sentinel_rem/policies.py, S-CERT): the plug-in-free
detector with fresh restarts; a bank of memories lambda in {1, 0.9, 0.7, 0.4}, each a Beta
posterior with Jeffreys pseudo-counts (1/2, 1/2), decayed towards the prior by lambda before each
batch is added (ReadoutPosterior.decay);
fixed-share predictive weights (share 0.05); at an alarm every memory is reset to the prior and
the alarm batch is added back at weight 1/2 ("shrink:0.5"), weights reset to uniform.

Theorem 4' bounds its accumulated squared rate error, for any number of changes, by

  sum_lambda [ 6 s^2 G(lambda,T)/m E[S] + 6 D^2 E sum_t rho'_{lambda,t}^2
               + 6 R(lambda) (T s^2/m + D^2 E[S-1]) + 3 T/(m+2)^2 ],

with rho'_{lambda,t} the share of memory lambda's weight at batch t that comes from before the
latest change within the current segment (computed by the controller itself, so this term can
be evaluated online), and R(lambda) bounding the summed squared share of the half-weight alarm
batch over a segment; the alarm batch's squared deviation is bounded in expectation by the sum
over all batches, T s^2/m. Closed forms:

  G(lambda,T) = sum_{n<=T} (1-lambda)/(1-lambda^n)   (harmonic sum at lambda=1)
  rho_k(lambda; W) = lambda^{k+1} W / (lambda^{k+1} W + m sum_{j<=k} lambda^j)
  R(lambda) = sum_{n>=1} ( lambda^n/2 / (lambda^n/2 + sum_{j<n} lambda^j) )^2
  W_i = m0 + m (tau_i - 1)    (all shots before change i: an upper bound on its pre-change weight)
  D = max |p_t - p_u| over the session; B_i = batches from change i to the first alarm at or
  after it, inclusive (to the end if none); S = number of segments.

Scenarios on one channel, base rate 0.03, T = 18, m0 = 2m, changes at batches 6 and 12:
  up-down  (+delta, then back)        up-up  (+delta, then +delta again; D = 2 delta)
and delta = 0 (no change).

    python scripts/production_bound_check.py
Output: results/production_bound_check.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import betaln

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.monitor import ExactChangeDetector  # noqa: E402

P, T, TAUS, ETA = 0.03, 18, (6, 12), 0.05
SIMS = int(__import__('os').environ.get('SIMS', 1500))
import os
LAMS = np.array([float(x) for x in os.environ.get("LAMS", "1.0,0.9,0.7,0.4").split(",")])


def loc(k, m):
    x = np.zeros((1, 2, 2)); x[0, 1, 0], x[0, 1, 1], x[0, 0, 0] = k, m - k, 1
    return x


def path(delta, kind):
    p = np.full(T + 1, P)
    p[TAUS[0]:] += delta
    p[TAUS[1]:] += (-delta if kind == "up-down" else delta)
    return p


def run(p, m, rng):
    """Returns the loss and the pathwise quantities of the theorem: S, the sum over batches of the
    squared share of segment weight from before the latest change (rho'), and of the squared
    share of the half-weight alarm batch (rho_old), per memory."""
    m0 = 2 * m
    d = ExactChangeDetector(n=1, alpha_run=0.024, reset_mode="fresh", channels=24)
    k0 = rng.binomial(m0, P); d.seed(loc(k0, m0))
    L = len(LAMS)
    a = np.full(L, 0.5 + k0, dtype=float); b = np.full(L, 0.5 + m0 - k0, dtype=float)
    pre = np.zeros(L); old = np.zeros(L)
    w = np.full(L, 1 / L); loss, S, alarms = 0.0, 1, []
    sp, so = np.zeros(L), np.zeros(L)
    for t in range(1, T + 1):
        if t in TAUS:                              # everything in the segment so far is pre-change
            pre = a + b
        k = rng.binomial(m, p[t])
        a = 0.5 + LAMS * (a - 0.5); b = 0.5 + LAMS * (b - 0.5); pre *= LAMS; old *= LAMS   # decay towards the prior, as ReadoutPosterior.decay
        lp = betaln(a + k, b + m - k) - betaln(a, b)
        w = w * np.exp(lp - lp.max()); w = (1 - ETA) * w / w.sum() + ETA / len(LAMS)
        a += k; b += m - k
        N = a + b
        sp += (pre / N) ** 2; so += (old / N) ** 2
        loss += (w @ (a / N) - p[t]) ** 2
        if d.update(loc(k, m))["alarm"]:
            alarms.append(t)
            if t < T:
                S += 1
            a[:] = 0.5 + 0.5 * k; b[:] = 0.5 + 0.5 * (m - k); w[:] = 1 / len(LAMS)
            pre[:] = 0.0; old[:] = 0.5 * m
    B = []
    for tau in TAUS:
        nxt = [x for x in alarms if x >= tau]
        B.append((nxt[0] - tau + 1) if nxt else T - tau + 1)
    return loss, S, B, sp, so


def G(lam):
    n = np.arange(1, T + 1)
    return float(np.sum(1 / n)) if lam == 1 else float(np.sum((1 - lam) / (1 - lam ** n)))


def rho2(lam, B, W, m):
    s = 0.0
    for k in range(B):
        post = m * (k + 1) if lam == 1 else m * (1 - lam ** (k + 1)) / (1 - lam)
        s += (lam ** (k + 1) * W / (lam ** (k + 1) * W + post)) ** 2
    return s


def R(lam):
    s, acc = 0.0, 0.0
    for n in range(1, T + 1):
        acc = sum(lam ** j for j in range(n))
        s += (lam ** n / 2 / (lam ** n / 2 + acc)) ** 2
    return s


rows = []
rng = np.random.default_rng(31)
for kind in ("up-down", "up-up"):
    for delta in (0.0, 0.04, 0.08):
        if delta == 0 and kind == "up-up":
            continue
        for m in (200, 400):
            p = path(delta, kind)
            res = [run(p, m, rng) for _ in range(SIMS)]
            L = np.array([r[0] for r in res]); S = np.array([r[1] for r in res])
            s2 = float(np.max(p * (1 - p))); D = float(p.max() - p.min())
            SP = np.mean([r[3] for r in res], axis=0); SO = np.mean([r[4] for r in res], axis=0)
            bound = 0.0; closed = 0.0
            for j, lam in enumerate(LAMS):
                bound += (6 * s2 * G(lam) / m * S.mean() + 6 * D ** 2 * SP[j]
                          + 6 * R(lam) * (T * s2 / m + D ** 2 * (S.mean() - 1)) + 3 * T / (m + 2) ** 2)
            rows.append({"scenario": kind if delta else "no change", "delta": delta, "m": m,
                         "loss": float(L.mean()), "bound": bound, "ratio": bound / L.mean(),
                         "holds": bool(L.mean() <= bound), "E_S": float(S.mean())})
            print(rows[-1], flush=True)
out = os.environ.get("OUT", "production_bound_check.csv")
pd.DataFrame(rows).to_csv(ROOT / "results" / out, index=False)
