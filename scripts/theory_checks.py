"""Numerical checks for the revision's theory additions.

(a) Proposition 2 under the weaker assumption A2': each batch's count on a channel is a sum
    of independent Bernoulli shots whose rates may differ (e.g. pooled sentinel circuits
    with readout crosstalk), with the same multiset of rates in every batch. Sessions with
    no change; certified detector on POOLED channels (C = 2n), circuit rates differing by up
    to 0.08. Reported: sessions with any alarm (bound: alpha_run = 0.024).
(b) Sequential against non-sequential monitoring of one channel at equal false-alarm rate:
    the plug-in-free sequential detector, and a per-batch test of each new batch against all
    earlier ones (exact binomial tail), Bonferroni over batches and channels.
(c) The design rule of Proposition 4 against simulation: predicted shots per batch for
    median detection within L batches.

    python scripts/theory_checks.py --out results/theory_checks
"""
import argparse, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.monitor import ExactChangeDetector  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--sims", type=int, default=2000)
a = ap.parse_args(); rng = np.random.default_rng(11); out = Path(a.out); out.mkdir(parents=True, exist_ok=True)

def loc(k, m):
    x = np.zeros((len(k), 2, 2)); x[:, 1, 0] = k; x[:, 1, 1] = m - k; x[:, 0, 0] = 1; return x

# (a) pooled channels with heterogeneous circuit rates
n, C = 6, 12
rows = []
for spread in (0.0, 0.04, 0.08):
    for T in (12, 24):
        alarms = 0
        for _ in range(a.sims):
            base = rng.uniform(0.01, 0.05, n)
            r1, r2 = base, base + spread                      # the two circuits that prepare the bit
            d = ExactChangeDetector(n=n, alpha_run=0.024, reset_mode="fresh", channels=C)
            k0 = rng.binomial(400, r1) + rng.binomial(400, r2); d.seed(loc(k0, 800))
            hit = False
            for t in range(T):
                k = rng.binomial(200, r1) + rng.binomial(200, r2)
                hit |= d.update(loc(k, 400))["alarm"]
            alarms += hit
        rows.append({"spread": spread, "T": T, "alarm_rate": alarms / a.sims})
pa = pd.DataFrame(rows); pa.to_csv(out / "pooled_validity.csv", index=False); print(pa.to_string(index=False))

# (b) sequential vs per-batch test, one channel among C = 24, alpha = 0.024, T = 12, change at 7
def seq_detect(p0, dlt, m, sims, C=24, alpha=0.024):
    h = 0
    for _ in range(sims):
        d = ExactChangeDetector(n=1, alpha_run=alpha, reset_mode="fresh", channels=C)
        d.seed(loc(np.array([rng.binomial(2 * m, p0)]), 2 * m))
        for t in range(1, 13):
            p = p0 + (dlt if t >= 7 else 0)
            if d.update(loc(np.array([rng.binomial(m, p)]), m))["alarm"]:
                h += (t >= 7); break
    return h / sims
def batch_detect(p0, dlt, m, sims, C=24, alpha=0.024, T=12):
    h = 0; thr = alpha / (C * T)
    for _ in range(sims):
        K, M = rng.binomial(2 * m, p0), 2 * m
        for t in range(1, 13):
            p = p0 + (dlt if t >= 7 else 0); k = rng.binomial(m, p)
            ph = (K + 0.5) / (M + 1)
            pv = min(stats.binom.sf(k - 1, m, ph), stats.binom.cdf(k, m, ph))
            if pv < thr:
                h += (t >= 7); break
            K += k; M += m
    return h / sims
rows = []
for dlt in (0.02, 0.04, 0.08):
    for m in (200, 400, 800):
        rows.append({"delta": dlt, "shots": m, "sequential": seq_detect(0.03, dlt, m, 600), "per_batch": batch_detect(0.03, dlt, m, 600)})
        print(rows[-1], flush=True)
pb = pd.DataFrame(rows); pb.to_csv(out / "sequential_vs_batch.csv", index=False)
null = {"sequential": seq_detect(0.03, 0.0, 200, 3000), "per_batch": batch_detect(0.03, 0.0, 200, 3000)}
print("null false alarm (one channel, 12 batches):", null)

# (c) design rule: log S ~ N0 KL(p0||pbar) + N1 KL(p1||pbar) + log w_j - 1/2 log(pi^2 N0 N1 / 4) >= log(C/alpha)
def kl(a_, b_): return a_ * np.log(a_ / b_) + (1 - a_) * np.log((1 - a_) / (1 - b_))
def predicted_m(p0, dlt, L, C, alpha, j=7, pre_batches=6, seed=2):
    for m in np.unique(np.logspace(1.5, 4.5, 400).astype(int)):
        N0 = (seed + pre_batches) * m; N1 = L * m; p1 = p0 + dlt; pbar = (N0 * p0 + N1 * p1) / (N0 + N1)
        lhs = N0 * kl(p0, pbar) + N1 * kl(p1, pbar) - np.log(j * (j + 1)) - 0.5 * np.log(np.pi ** 2 * N0 * N1 / 4)
        if lhs >= np.log(C / alpha): return int(m)
env = pd.read_csv("results/detection_envelope/envelope.csv")
rows = []
for nq in (6, 150):
    for dlt in (0.02, 0.04, 0.08):
        e = env[(env.n == nq) & (env.alpha_run == 0.024) & (env.delta == dlt)].sort_values("shots")
        sim50 = np.interp(0.5, e.detect.values, e.shots.values) if e.detect.max() >= 0.5 else np.nan
        rows.append({"n": nq, "delta": dlt, "predicted_m_L7": predicted_m(0.03, dlt, 7, 4 * nq, 0.024), "simulated_m_50pct": round(float(sim50))})
pc = pd.DataFrame(rows); pc.to_csv(out / "design_rule.csv", index=False); print(pc.to_string(index=False))
