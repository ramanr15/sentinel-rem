"""Assumption-robustness matrix for the certified detector (review request 4.1).

One split channel with the production threshold for a 24-channel block (log(24/0.024)), fresh
restarts, base rate 0.03, m = 200 shots per batch, initial block 2m, T = 24 batches, 2000
sessions per scenario. For each departure from A1-A3 we report the fraction of sessions with an
alarm (a false alarm when the mean rate is constant; a detection when the departure is itself a
change of the channel) and classify it:

  covered by proof      the departure satisfies A1-A3 or A2' (bound holds by Proposition 2 or 2')
  outside, measured     the departure violates an assumption; the measured rate is reported
  a change, not a fault the departure changes the channel; an alarm is the correct response

Scenarios
  iid                    constant rate (reference)
  het_within             each shot has its own rate, Beta with mean 0.03 (within-batch
                         heterogeneity of independent shots: Poisson-binomial, A2')
  overdisp_k             batch rate drawn Beta with mean 0.03 and dispersion factor k (shots in a
                         batch share a fluctuation: violates A2)
  ar1_phi_sd             batch rate follows AR(1) around 0.03 with coefficient phi and stationary
                         SD sd (temporal autocorrelation of the rate: violates A1/A2's constancy)
  leak_const             a fraction 0.01 of |1> shots leak and read as 1 (constant: a constant rate)
  leak_growing           the leaked fraction grows from 0 to 0.03 over the session (a change)
  recal_step             provider recalibration at batch 12 lowers the rate by 0.015 (a change)
  cross_channel_corr     two channels share each batch's fluctuation (correlated outcomes across
                         channels); per-channel marginals iid (union bound needs no independence)

    python scripts/robustness_matrix.py
Output: results/robustness_matrix.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.monitor import ExactChangeDetector  # noqa: E402

P, M, T, N, C = 0.03, 200, 24, 2000, 24


def loc(k, m):
    x = np.zeros((1, 2, 2)); x[0, 1, 0], x[0, 1, 1], x[0, 0, 0] = k, m - k, 1
    return x


def beta_ab(mean, k):
    # Beta(a, b) with mean `mean` whose binomial counts have variance inflated by factor k at m shots
    rho = (k - 1) / (M - 1)
    s = (1 - rho) / rho
    return mean * s, (1 - mean) * s


def counts(scn, t, rng, state):
    if scn == "iid":
        return rng.binomial(M, P)
    if scn == "het_within":
        p = rng.beta(0.3, 0.3 * (1 - P) / P, size=M)
        return int((rng.random(M) < p).sum())
    if scn.startswith("overdisp"):
        a, b = beta_ab(P, float(scn.split("_")[1]))
        return rng.binomial(M, rng.beta(a, b))
    if scn.startswith("ar1"):
        _, phi, sd = scn.split("_"); phi, sd = float(phi), float(sd)
        e = state.get("e", rng.normal(0, sd))
        e = phi * e + rng.normal(0, sd * np.sqrt(1 - phi ** 2))
        state["e"] = e
        return rng.binomial(M, float(np.clip(P + e, 1e-4, 0.5)))
    if scn == "leak_const":
        return rng.binomial(M, P - 0.01 * P)   # leaked |1> read as 1 lowers P(0|1) slightly, constant
    if scn == "leak_growing":
        return rng.binomial(M, max(1e-4, P - 0.03 * t / T))
    if scn == "recal_step":
        return rng.binomial(M, P - (0.015 if t >= 12 else 0.0))
    raise ValueError(scn)


def session(scn, rng):
    d = ExactChangeDetector(n=1, alpha_run=0.024, reset_mode="fresh", channels=C)
    d.seed(loc(rng.binomial(2 * M, P), 2 * M))
    state, first = {}, None
    for t in range(1, T + 1):
        if d.update(loc(counts(scn, t, rng, state), M))["alarm"]:
            first = t
            break
    return first


def cross_corr(rng):
    """Two channels whose batch rates share one fluctuation; marginals are iid binomial-mixtures
    with mean P. Returns whether any channel alarmed (the union bound needs no independence)."""
    d = ExactChangeDetector(n=2, alpha_run=0.024, reset_mode="fresh", channels=C)
    x = np.zeros((2, 2, 2))
    for q in range(2):
        k = rng.binomial(2 * M, P); x[q, 1, 0], x[q, 1, 1], x[q, 0, 0] = k, 2 * M - k, 1
    d.seed(x)
    for t in range(1, T + 1):
        u = rng.random(M) < P          # the same shots flip on both channels
        k = int(u.sum())
        y = np.zeros((2, 2, 2))
        for q in range(2):
            y[q, 1, 0], y[q, 1, 1], y[q, 0, 0] = k, M - k, 1
        if d.update(y)["alarm"]:
            return t
    return None


CLASS = {"iid": "covered by proof", "het_within": "covered by proof (A2')", "leak_const": "covered by proof",
         "cross_channel_corr": "covered by proof (union bound)", "leak_growing": "a change, not a fault",
         "recal_step": "a change, not a fault"}
rows = []
rng = np.random.default_rng(17)
scen = ["iid", "het_within", "overdisp_1.3", "overdisp_1.8", "overdisp_3.0", "ar1_0.5_0.005", "ar1_0.9_0.005",
        "ar1_0.9_0.01", "ar1_0.9_0.02", "leak_const", "leak_growing", "recal_step"]
for s in scen:
    al = [session(s, rng) for _ in range(N)]
    frac = float(np.mean([a is not None for a in al]))
    rows.append({"scenario": s, "class": CLASS.get(s, "outside, measured"), "sessions": N, "alarm_fraction": frac})
    print(rows[-1], flush=True)
al = [cross_corr(rng) for _ in range(N)]
rows.append({"scenario": "cross_channel_corr", "class": CLASS["cross_channel_corr"], "sessions": N,
             "alarm_fraction": float(np.mean([a is not None for a in al]))})
print(rows[-1])
pd.DataFrame(rows).to_csv(ROOT / "results" / "robustness_matrix.csv", index=False)
