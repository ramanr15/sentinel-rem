"""Detection delay and false alarms of the complete reset procedure, by simulation.

Each run has T=12 batches of M=400 sentinel shots per qubit and prepared state, after an
800-shot reference. Readout rates are drawn per qubit (e0 in [0.005, 0.03], e1 in
[0.015, 0.06]). At batch tau=6 one or all qubits change: e1 multiplied by s, or e0
multiplied by s, or both. Nothing changes after tau. For each detector and reset rule we
count, with Wilson 95% intervals:

  * false alarm before the change,
  * detection (first alarm at or after tau) and its delay,
  * a second alarm after the true one (a false alarm of the restarted detector).

Reset rules: "alarm_batch" (the new reference starts with the alarm batch, as in the
pre-registered SENTINEL) and "fresh" (the alarm batch is dropped).

    python scripts/detector_reset_validation.py --reps 2000 --out results/detector_reset
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.monitor import ExactChangeDetector, SRDetector  # noqa: E402

T, M, M0, TAU, N = 12, 400, 800, 6, 6


def local(e0, e1, m, rng):
    L = np.zeros((len(e0), 2, 2))
    f0, f1 = rng.binomial(m, e0), rng.binomial(m, e1)
    L[:, 0, 1], L[:, 0, 0], L[:, 1, 0], L[:, 1, 1] = f0, m - f0, f1, m - f1
    return L


def wilson(k, n, z=1.96):
    if n == 0:
        return np.nan, np.nan
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def make(det, mode):
    if det == "sr":
        return SRDetector(N, alpha=0.002, warmup=2, reset_mode=mode)
    return ExactChangeDetector(N, alpha_run=0.024, reset_mode=mode)


def one(det, mode, rows, s, scope, rng):
    e0, e1 = rng.uniform(0.005, 0.03, N), rng.uniform(0.015, 0.06, N)
    f0, f1 = e0.copy(), e1.copy()
    idx = np.arange(N) if scope == "all" else np.array([rng.integers(N)])
    if rows in ("e1", "both"):
        f1[idx] = np.minimum(e1[idx] * s, 0.45)
    if rows in ("e0", "both"):
        f0[idx] = np.minimum(e0[idx] * s, 0.45)
    d = make(det, mode)
    d.seed(local(e0, e1, M0, rng))
    alarms = []
    for t in range(1, T + 1):
        a, b = (e0, e1) if t < TAU else (f0, f1)
        if d.update(local(a, b, M, rng))["alarm"]:
            alarms.append(t)
    pre = any(t < TAU for t in alarms)
    post = [t for t in alarms if t >= TAU]
    return pre, (post[0] - TAU if post else None), len(post) >= 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=2000)
    ap.add_argument("--out", default="results/detector_reset")
    a = ap.parse_args()
    rng = np.random.default_rng(20261207)
    out = []
    scen = [("none", 1.0, "all")] + [(r, s, sc) for r in ("e1", "e0", "both") for s in (2.0, 3.0, 5.0)
                                       for sc in ("all", "one")]
    for rows, s, scope in scen:
        for det in ("sr", "exact"):
            for mode in ("alarm_batch", "fresh"):
                pre = det_n = second = 0
                delays = []
                for _ in range(a.reps):
                    p, dl, sec = one(det, mode, rows, s, scope, rng)
                    pre += p
                    if dl is not None:
                        det_n += 1
                        delays.append(dl)
                        second += sec
                lo, hi = wilson(pre, a.reps)
                slo, shi = wilson(second, det_n)
                out.append(dict(change=rows, factor=s, scope=scope, detector=det, reset=mode,
                                false_alarm=pre / a.reps, fa_lo=lo, fa_hi=hi,
                                detected=det_n / a.reps,
                                delay_mean=np.mean(delays) if delays else np.nan,
                                delay0=np.mean(np.array(delays) == 0) if delays else np.nan,
                                second_alarm=second / det_n if det_n else np.nan, sa_lo=slo, sa_hi=shi))
                print(out[-1], flush=True)
    df = pd.DataFrame(out)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    df.to_csv(Path(a.out) / "summary.csv", index=False)


if __name__ == "__main__":
    main()
