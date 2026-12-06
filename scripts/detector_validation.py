"""Numerical checks of Propositions 1 and 2 and of the reference-size sensitivity.

    python scripts/detector_validation.py --reps 2000 --out results/detector_validation
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.monitor import ExactChangeDetector, SRDetector  # noqa: E402

T, M = 12, 400


def local(e0, e1, m, rng):
    n = len(e0)
    L = np.zeros((n, 2, 2))
    f0, f1 = rng.binomial(m, e0), rng.binomial(m, e1)
    L[:, 0, 1], L[:, 0, 0], L[:, 1, 0], L[:, 1, 1] = f0, m - f0, f1, m - f1
    return L


def run(det, e0, e1, m0, rng, known=False):
    seed = local(e0, e1, m0, rng)
    if known:  # an enormous reference block makes the plug-in rate exact
        seed = np.zeros_like(seed)
        big = 10**9
        seed[:, 0, 1], seed[:, 0, 0] = e0 * big, (1 - e0) * big
        seed[:, 1, 0], seed[:, 1, 1] = e1 * big, (1 - e1) * big
    det.seed(seed)
    return any(det.update(local(e0, e1, M, rng))["alarm"] for _ in range(T))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=2000)
    ap.add_argument("--out", default="results/detector_validation")
    a = ap.parse_args()
    rng = np.random.default_rng(20261206)
    rows = []
    for n in (6, 16):
        for alpha in (0.002, 0.01, 0.04):
            for known in (True, False):
                fa = 0
                for _ in range(a.reps):
                    e0, e1 = rng.uniform(0.005, 0.03, n), rng.uniform(0.015, 0.06, n)
                    fa += run(SRDetector(n, alpha=alpha, warmup=2), e0, e1, 800, rng, known)
                rows.append({"detector": "SR", "n": n, "alpha": alpha, "reference": "known" if known else "800 shots",
                             "bound": T * alpha, "false_alarm": fa / a.reps})
        for ar in (0.024, 0.1, 0.3):
            fa = 0
            for _ in range(a.reps):
                e0, e1 = rng.uniform(0.005, 0.03, n), rng.uniform(0.015, 0.06, n)
                fa += run(ExactChangeDetector(n, alpha_run=ar), e0, e1, 800, rng)
            rows.append({"detector": "exact", "n": n, "alpha": ar, "reference": "800 shots", "bound": ar,
                         "false_alarm": fa / a.reps})
        for m0 in (400, 1600, 3200, 6400):
            fa = 0
            for _ in range(a.reps):
                e0, e1 = rng.uniform(0.005, 0.03, n), rng.uniform(0.015, 0.06, n)
                fa += run(SRDetector(n, alpha=0.002, warmup=2), e0, e1, m0, rng)
            rows.append({"detector": "SR", "n": n, "alpha": 0.002, "reference": f"{m0} shots", "bound": T * 0.002,
                         "false_alarm": fa / a.reps})
    df = pd.DataFrame(rows)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "summary.csv", index=False)
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
