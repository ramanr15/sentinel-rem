"""Numerical checks of Propositions 1-3 against the implementation in sentinel_rem.monitor.

Sections (each row reports a rate with a 95% Wilson interval and the proven bound, if any):

  A  Prop. 1, SR detector with a known reference rate: P(any alarm in T batches) <= T*alpha.
  B  SR detector with an estimated reference rate (no proof): reference sizes x qubit counts.
  C  Prop. 2, plug-in-free detector, drift-free: P(any alarm, ever) <= alpha_run, checked at
     large alpha_run (where the bound can bind) and at long horizons (anytime validity).
  D  Prop. 3, restarts: sessions with c = 0..3 changes; mean number of false alarms against
     (c+1) * alpha_run / (1 - alpha_run) for the plug-in-free detector with fresh restarts,
     and the same count for the other detector/restart combinations (no proof).
  E  Assumption A3 broken on purpose: each channel's sentinel shots come from two circuits
     whose rates differ by a factor (1 +- d); plug-in-free detector, drift-free.

A false alarm is an alarm whose segment (from its first reference batch to the alarm batch)
contains no change point.

    python scripts/detector_guarantee_check.py --reps 2000 --out results/detector_guarantee
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.monitor import ExactChangeDetector, SRDetector  # noqa: E402

M = 400


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def counts(e0, e1, m, rng, split=0.0):
    n = len(e0)
    L = np.zeros((n, 2, 2))
    if split:
        h = m // 2
        f0 = rng.binomial(h, np.minimum(e0 * (1 + split), 0.5)) + rng.binomial(m - h, e0 * (1 - split))
        f1 = rng.binomial(h, np.minimum(e1 * (1 + split), 0.5)) + rng.binomial(m - h, e1 * (1 - split))
    else:
        f0, f1 = rng.binomial(m, e0), rng.binomial(m, e1)
    L[:, 0, 1], L[:, 0, 0], L[:, 1, 0], L[:, 1, 1] = f0, m - f0, f1, m - f1
    return L


def rates(n, rng):
    return rng.uniform(0.005, 0.03, n), rng.uniform(0.015, 0.06, n)


def known_seed(e0, e1):
    big = 10**9
    s = np.zeros((len(e0), 2, 2))
    s[:, 0, 1], s[:, 0, 0] = e0 * big, (1 - e0) * big
    s[:, 1, 0], s[:, 1, 1] = e1 * big, (1 - e1) * big
    return s


def any_alarm(det, e0, e1, T, rng, seed_m=800, known=False, split=0.0):
    det.seed(known_seed(e0, e1) if known else counts(e0, e1, seed_m, rng, split))
    for _ in range(T):
        if det.update(counts(e0, e1, M, rng, split))["alarm"]:
            return True
    return False


def row(section, label, k, n, bound, **kw):
    lo, hi = wilson(k, n)
    r = dict(section=section, setting=label, rate=k / n, lo=lo, hi=hi, bound=bound, runs=n, **kw)
    print(r, flush=True)
    return r


def session_false_alarms(make, n, T, change_at, rng, scope):
    """Run one session with changes at the given batches; return (false alarms, alarms)."""
    e0, e1 = rates(n, rng)
    seg = []                                   # constant-rate intervals: index of interval per batch
    cur = 0
    rate_path = {}
    for t in range(0, T + 1):
        if t in change_at:
            cur += 1
            idx = np.arange(n) if scope == "all" else np.array([rng.integers(n)])
            e1 = e1.copy()
            e1[idx] = np.where(e1[idx] < 0.12, e1[idx] * 3.0, e1[idx] / 3.0)
        rate_path[t] = (e0, e1)
        seg.append(cur)
    det, mode = make()
    det.seed(counts(*rate_path[0], 800, rng))
    start = 0                                  # first reference batch of the current segment
    fa = al = 0
    pending_fresh = False
    for t in range(1, T + 1):
        if pending_fresh:
            start, pending_fresh = t, False
        if det.update(counts(*rate_path[t], M, rng))["alarm"]:
            al += 1
            if seg[start] == seg[t]:
                fa += 1
            if mode == "fresh":
                pending_fresh = True
            else:
                start = t
    return fa, al


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=2000)
    ap.add_argument("--out", default="results/detector_guarantee")
    a = ap.parse_args()
    R = a.reps
    rng = np.random.default_rng(20261207)
    out = []

    # A: Prop 1
    for n in (6, 16, 54):
        for T in (12, 48):
            alpha = 0.024 / T
            k = sum(any_alarm(SRDetector(n, alpha=alpha, warmup=0), *rates(n, rng), T, rng, known=True)
                    for _ in range(R))
            out.append(row("A", f"SR known p0, n={n}, T={T}", k, R, T * alpha))
    # B: SR with estimated reference
    for n in (6, 16, 54):
        for m0 in (400, 800, 1600, 6400):
            k = sum(any_alarm(SRDetector(n, alpha=0.002, warmup=2), *rates(n, rng), 12, rng, seed_m=m0)
                    for _ in range(R))
            out.append(row("B", f"SR plug-in, n={n}, reference {m0}", k, R, None))
    # C: Prop 2, drift-free, large alpha_run and long horizons
    for n in (6, 16, 54):
        for T in (12, 100):
            for ar in (0.024, 0.3, 0.6):
                reps = R if T == 12 else max(R // 4, 50)
                k = sum(any_alarm(ExactChangeDetector(n, alpha_run=ar), *rates(n, rng), T, rng)
                        for _ in range(reps))
                out.append(row("C", f"exact, n={n}, T={T}, alpha_run={ar}", k, reps, ar))
    # D: restarts
    combos = {
        "exact fresh": lambda n, ar: (ExactChangeDetector(n, alpha_run=ar, reset_mode="fresh"), "fresh"),
        "exact alarm-batch": lambda n, ar: (ExactChangeDetector(n, alpha_run=ar, reset_mode="alarm_batch"),
                                            "alarm_batch"),
        "SR fresh": lambda n, ar: (SRDetector(n, alpha=ar / 24, warmup=2, reset_mode="fresh"), "fresh"),
        "SR alarm-batch": lambda n, ar: (SRDetector(n, alpha=ar / 24, warmup=2, reset_mode="alarm_batch"),
                                         "alarm_batch"),
    }
    T = 24
    for c, ch in ((0, ()), (1, (8,)), (2, (6, 14)), (3, (5, 11, 17))):
        for scope in ("all", "one"):
            if c == 0 and scope == "one":
                continue
            for name, mk in combos.items():
                for ar in (0.024, 0.3):
                    n = 6
                    tot_fa = tot_al = 0
                    for _ in range(R):
                        f, al = session_false_alarms(lambda: mk(n, ar), n, T, set(ch), rng, scope)
                        tot_fa += f
                        tot_al += al
                    mean_fa = tot_fa / R
                    bound = (c + 1) * ar / (1 - ar) if name == "exact fresh" else None
                    r = dict(section="D", setting=f"{name}, c={c}, {scope}, alpha={ar}", rate=mean_fa,
                             lo=np.nan, hi=np.nan, bound=bound, runs=R, alarms_per_session=tot_al / R)
                    print(r, flush=True)
                    out.append(r)
    # E: A3 broken (pooled shots from two circuits with different rates)
    for d in (0.0, 0.3, 0.6):
        k = sum(any_alarm(ExactChangeDetector(6, alpha_run=0.3), *rates(6, rng), 12, rng, split=d)
                for _ in range(R))
        out.append(row("E", f"exact, pooled circuits, rate split +-{d}", k, R, 0.3))

    df = pd.DataFrame(out)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    df.to_csv(Path(a.out) / "summary.csv", index=False)


if __name__ == "__main__":
    main()
