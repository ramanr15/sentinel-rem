"""Band-robust certified detector (Proposition 6) and its cost (review request).

The certified detector divides the change-mixture likelihood Q by the maximised likelihood of the
'rate never changed' null. The band-robust variant enlarges the null to every rate path that stays
within +-eps of some constant c, including paths chosen adaptively from past outcomes (a provider
whose control reacts to what was measured). Its denominator is

    sup_c  sum_t [ k_t log p_t + (m_t - k_t) log(1 - p_t) ],   p_t = clip(k_t / m_t, c - eps, c + eps),

so for any true path in that null the ratio is bounded by Q over the true likelihood, a test
martingale, and Ville's inequality gives the same alpha_run bound (Proposition 6). With eps = 0 it
is the production detector. This script

  1. checks the false-alarm rate on the stress scenarios that broke or strained the production
     detector (outcome-dependent feedback of +-0.01, wander, overdispersion),
  2. measures the power cost: detection within seven batches of a change of 0.04 or 0.08 on one
     qubit (two of 24 split channels) at m = 200 and 400, for eps in {0, 0.005, 0.01}.

    python scripts/robust_detector.py fa|power|--combine
Output: results/robust_detector/{fa.csv, power.csv}
"""
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sentinel_rem.monitor import ExactChangeDetector, _log_jeffreys  # noqa: E402
from scipy.special import logsumexp  # noqa: E402

GRID = np.linspace(1e-4, 0.5, 2001)
OUT = ROOT / "results" / "robust_detector"


def _band_loglik(k, m, eps):
    """sup over c of the banded null log-likelihood; k, m: (L, ...) per-batch counts.

    For each batch the banded likelihood sup_{|p - c| <= eps} is concave in c (a concave function
    clipped to a sliding window), so their sum is concave and a ternary search finds the maximum."""
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(m > 0, k / np.maximum(m, 1), 0.0)

    def f(c):
        p = np.clip(r, np.maximum(c - eps, 1e-9), np.minimum(c + eps, 1 - 1e-9))
        return (k * np.log(p) + (m - k) * np.log1p(-p)).sum(axis=0)

    shape = k.shape[1:]
    lo, hi = np.full(shape, 1e-4), np.full(shape, 0.5)
    for _ in range(80):
        a, b = lo + (hi - lo) / 3, hi - (hi - lo) / 3
        fa, fb = f(a), f(b)
        lo, hi = np.where(fa < fb, a, lo), np.where(fa < fb, hi, b)
    return f((lo + hi) / 2)


@dataclass
class BandRobustDetector(ExactChangeDetector):
    eps: float = 0.0

    def log_stat(self):
        kh, mh = np.stack(self.k_hist), np.stack(self.m_hist)
        K, M = np.cumsum(kh, axis=0), np.cumsum(mh, axis=0)
        L = K.shape[0]
        if L < 2:
            return np.full(K.shape[1:], -np.inf)
        Kt, Mt = K[-1], M[-1]
        terms = [-np.log(j * (j + 1.0)) + _log_jeffreys(K[j - 1], M[j - 1]) + _log_jeffreys(Kt - K[j - 1], Mt - M[j - 1])
                 for j in range(1, L)]
        return logsumexp(np.stack(terms), axis=0) - _band_loglik(kh, mh, self.eps)


def loc(k, m):
    x = np.zeros((1, 2, 2))
    x[0, 1, 0], x[0, 1, 1], x[0, 0, 0] = k, m - k, 1
    return x


C, T, M0, CHANGE = 24, 12, 400, 7


def session_fa(rng, scen, eps, m=200):
    from assumption_stress import draw
    kind, _, par = scen.partition("_")
    e = float(par) if kind in ("wander", "feedback") else 0.0
    phi = float(par) if kind == "overdisp" else None
    for pbar in rng.uniform(0.01, 0.05, C):
        d = BandRobustDetector(n=1, alpha_run=0.024, reset_mode="fresh", channels=C, eps=eps)
        d.seed(loc(rng.binomial(M0, pbar), M0))
        p, last = pbar, None
        for t in range(1, T + 1):
            if kind == "wander":
                p = float(np.clip(p + rng.normal(0, e / 3), pbar - e, pbar + e))
            elif kind == "feedback" and last is not None:
                p = pbar + e * np.sign(last / m - pbar)
            x = draw(rng, p, m, phi)
            last = x
            if d.update(loc(x, m))["alarm"]:
                return True
    return False


def first_alarm(rng, delta, m, eps, p0=0.03):
    d = BandRobustDetector(n=1, alpha_run=0.024, reset_mode="fresh", channels=C, eps=eps)
    d.seed(loc(rng.binomial(2 * m, p0), 2 * m))
    for t in range(1, T + 2):
        if d.update(loc(rng.binomial(m, p0 + (delta if t >= CHANGE else 0.0)), m))["alarm"]:
            return t
    return np.inf


def fa(scens=("feedback_0.01", "wander_0.01", "overdisp_1.8", "nominal"), eps=0.01, n=300):
    """False alarms of the band-robust detector (eps = 0.01). The production detector (eps = 0)
    on the same scenarios is in results/assumption_stress/summary.csv."""
    rows = []
    for scen in scens:
        rng = np.random.default_rng(7)
        k = sum(session_fa(rng, scen, eps) for _ in range(n))
        rows.append({"scenario": scen, "eps": eps, "sessions": n, "false_alarms": k, "rate": k / n})
        print(rows[-1], flush=True)
    tag = "_".join(scens)
    pd.DataFrame(rows).to_csv(OUT / f"fa_{tag}.csv", index=False)


def power():
    rows = []
    for eps in (0.0, 0.005, 0.01):
        for m in (200, 400):
            for delta in (0.04, 0.08):
                rng = np.random.default_rng(11)
                fa_ = np.array([[first_alarm(rng, delta, m, eps) for _ in range(2)] for _ in range(300)]).min(axis=1)
                hit = (fa_ >= CHANGE) & (fa_ <= CHANGE + 6)
                rows.append({"eps": eps, "shots": m, "delta": delta, "detect_within_7": hit.mean(),
                             "mean_delay": float((fa_[hit] - CHANGE).mean()) if hit.any() else np.nan})
                print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv(OUT / "power.csv", index=False)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1] == "fa":
        fa(tuple(sys.argv[2:]) or ("feedback_0.01", "wander_0.01", "overdisp_1.8", "nominal"))
    else:
        power()
