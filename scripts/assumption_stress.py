"""Stress test of the certified detector's false-alarm control when A1 or A2 fail (review request),
with the rigorous bound of Proposition 6 beside the measured rates.

A six-qubit block monitored as 24 split channels (production ExactChangeDetector, fresh restart,
alpha_run = 0.024), m = 200 shots per channel and batch, T = 12 batches, no change: every alarm is
false. Each channel has its own centre rate pbar drawn from [0.01, 0.05]. Scenarios:

  nominal       constant rates (A1-A3 hold)
  wander_e      rate follows a slow random walk clipped to pbar +- e (A1: rate not constant)
  feedback_e    rate in batch t is pbar + e * sign(x_{t-1}/m - pbar): the 'provider' moves the rate
                in the direction of the last measured deviation (A1: outcome-dependent rate path)
  jitter_e      rate drawn afresh each batch uniformly in pbar +- e (A1: batch-to-batch jitter)
  overdisp_phi  shots within a batch share a beta-distributed rate with dispersion phi (A2 fails)

For the band scenarios the production detector has no guarantee; a change of measure with Hoelder's
inequality (Supplementary Section S3, remark after Proposition 6) bounds its false-alarm probability by
    sum_c (alpha_run / C)^(1 - 1/q) * Phi_q(e, pbar_c)^(m T / q),   minimised over q > 1,
with Phi_q(e, p) = max_{|a - p| <= e} a^q p^(1-q) + (1 - a)^q (1 - p)^(1-q). The band-robust
detector of Proposition 6 (scripts/robust_detector.py) restores the alpha_run bound exactly.

    python scripts/assumption_stress.py [scenario ...]   (or --combine)
Output: results/assumption_stress/{sessions_*.csv, summary.csv}
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.monitor import ExactChangeDetector  # noqa: E402

C, M, T, M0, ALPHA, SIMS = 24, 200, 12, 400, 0.024, 1000
OUT = ROOT / "results" / "assumption_stress"
SCEN = ["nominal", "wander_0.005", "wander_0.01", "feedback_0.005", "feedback_0.01",
        "jitter_0.005", "jitter_0.01", "overdisp_1.3", "overdisp_1.8"]


def loc(k, m):
    x = np.zeros((1, 2, 2))
    x[0, 1, 0], x[0, 1, 1], x[0, 0, 0] = k, m - k, 1
    return x


def draw(rng, p, m, phi):
    if phi is None:
        return rng.binomial(m, p)
    rho = (phi - 1) / (m - 1)                       # beta-binomial with dispersion phi
    s = (1 - rho) / rho
    return rng.binomial(m, rng.beta(p * s, (1 - p) * s))


def channel(rng, scen, pbar):
    kind, _, par = scen.partition("_")
    e = float(par) if kind in ("wander", "feedback", "jitter") else 0.0
    phi = float(par) if kind == "overdisp" else None
    d = ExactChangeDetector(n=1, alpha_run=ALPHA, reset_mode="fresh", channels=C)
    d.seed(loc(rng.binomial(M0, pbar), M0))
    p, last = pbar, None
    for t in range(1, T + 1):
        if kind == "wander":
            p = float(np.clip(p + rng.normal(0, e / 3), pbar - e, pbar + e))
        elif kind == "feedback" and last is not None:
            p = pbar + e * np.sign(last / M - pbar)
        elif kind == "jitter":
            p = pbar + rng.uniform(-e, e)
        x = draw(rng, p, M, phi)
        last = x
        if d.update(loc(x, M))["alarm"]:
            return True
    return False


def phi_q(e, p, q):
    a = np.array([p - e, p + e])
    return float(np.max(a ** q * p ** (1 - q) + (1 - a) ** q * (1 - p) ** (1 - q)))


def holder_bound(e, pbars):
    best = 1.0
    for q in np.linspace(1.05, 60, 400):
        b = sum((ALPHA / C) ** (1 - 1 / q) * phi_q(e, p, q) ** (M * T / q) for p in pbars)
        best = min(best, b)
    return best


def run(scen):
    rng = np.random.default_rng(abs(hash(scen)) % 2**32)
    rows = []
    for _ in range(SIMS):
        pb = rng.uniform(0.01, 0.05, C)
        rows.append({"scenario": scen, "false_alarm": any(channel(rng, scen, p) for p in pb)})
    pd.DataFrame(rows).to_csv(OUT / f"sessions_{scen}.csv", index=False)
    print(scen, np.mean([r["false_alarm"] for r in rows]), flush=True)


def combine():
    rows = []
    rng = np.random.default_rng(0)
    pb = rng.uniform(0.01, 0.05, C)
    for scen in SCEN:
        f = OUT / f"sessions_{scen}.csv"
        if not f.exists():
            continue
        d = pd.read_csv(f)
        k, n = int(d.false_alarm.sum()), len(d)
        kind, _, par = scen.partition("_")
        b = holder_bound(float(par), pb) if kind in ("wander", "feedback", "jitter") else (ALPHA if kind == "nominal" else np.nan)
        rows.append({"scenario": scen, "sessions": n, "false_alarms": k, "rate": k / n,
                     "upper95": (1 - 0.05 ** (1 / n)) if k == 0 else None, "bound": round(float(b), 4),
                     "bound_type": "Prop. 2/3" if kind == "nominal" else ("change of measure (production detector)" if kind != "overdisp" else "none")})
    s = pd.DataFrame(rows)
    s.to_csv(OUT / "summary.csv", index=False)
    print(s.to_string(index=False))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] == ["--combine"]:
        combine()
    else:
        for sc in (sys.argv[1:] or SCEN):
            run(sc)
