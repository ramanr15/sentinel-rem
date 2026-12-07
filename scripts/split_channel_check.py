"""Cost and validity of per-circuit channels (A2 under crosstalk).

Each qubit is prepared in each state by two sentinel circuits of 200 shots; with crosstalk
the two circuits see rates p(1 - d) and p(1 + d). The plug-in-free detector is run on pooled
channels (2n; A2 fails when d > 0) and on per-circuit channels (4n; A2 holds). Drift-free
false alarms at alpha_run = 0.3 (where the bound can bind) and 0.024, and detection rate and
delay for a step in e1 at batch 6 of 12.

    python scripts/split_channel_check.py --reps 1000 --out results/detector_guarantee/split.csv
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.monitor import ExactChangeDetector  # noqa: E402

N, T, H = 6, 12, 200


def batch(e0, e1, d, rng, m=H):
    """Per-circuit counts, shape (2 circuits, N, 2, 2)."""
    out = np.zeros((2, N, 2, 2))
    for c, f in enumerate((1 - d, 1 + d)):
        f0, f1 = rng.binomial(m, np.minimum(e0 * f, 0.5)), rng.binomial(m, np.minimum(e1 * f, 0.5))
        out[c, :, 0, 1], out[c, :, 0, 0], out[c, :, 1, 0], out[c, :, 1, 1] = f0, m - f0, f1, m - f1
    return out


def run(split, ar, d, s, rng):
    e0, e1 = rng.uniform(0.005, 0.03, N), rng.uniform(0.015, 0.06, N)
    det = ExactChangeDetector(2 * N if split else N, alpha_run=ar, channels=4 * N if split else 2 * N)
    seed = batch(e0, e1, d, rng, m=2 * H)
    det.seed(seed.reshape(-1, 2, 2) if split else seed.sum(0))
    first = None
    for t in range(1, T + 1):
        b = batch(e0, e1 * (s if t >= 6 else 1.0), d, rng)
        if det.update(b.reshape(-1, 2, 2) if split else b.sum(0))["alarm"] and first is None:
            first = t
    return first


ap = argparse.ArgumentParser()
ap.add_argument("--reps", type=int, default=1000)
ap.add_argument("--out", default="results/detector_guarantee/split.csv")
a = ap.parse_args()
rng = np.random.default_rng(11)
rows = []
for d in (0.0, 0.5, 0.9):
    for split in (False, True):
        for ar in (0.024, 0.3):
            fa = sum(run(split, ar, d, 1.0, rng) is not None for _ in range(a.reps))
            rows.append(dict(d=d, channels="per circuit" if split else "pooled", alpha_run=ar, change="none",
                             false_alarm=fa / a.reps))
            print(rows[-1], flush=True)
        for s in (2.0, 3.0):
            res = [run(split, 0.024, d, s, rng) for _ in range(a.reps)]
            det = [r for r in res if r is not None and r >= 6]
            rows.append(dict(d=d, channels="per circuit" if split else "pooled", alpha_run=0.024,
                             change=f"e1 x{s:g}", detected=len(det) / a.reps,
                             delay=float(np.mean(np.array(det) - 6)) if det else np.nan,
                             false_alarm=sum(r is not None and r < 6 for r in res) / a.reps))
            print(rows[-1], flush=True)
Path(a.out).parent.mkdir(parents=True, exist_ok=True)
pd.DataFrame(rows).to_csv(a.out, index=False)
