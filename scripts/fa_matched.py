"""Certified against plug-in detector at matched false-alarm rate and equal shots (review
request). One channel, threshold set for C = 24 channels, P(0|1) = 0.03, 200 or 400 shots per
batch, 12 batches, change of +0.04 at batch 7. Each detector is run over a grid of nominal
alphas; we record its empirical per-session false-alarm rate (scaled to 24 channels by the
union bound) and its power, so the two can be compared at the same empirical false-alarm rate.

    python scripts/fa_matched.py --out results/fa_matched
"""
import argparse, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.monitor import ExactChangeDetector, SRDetector  # noqa: E402
ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); a = ap.parse_args()
rng = np.random.default_rng(8); C = 24
def loc(k, m):
    x = np.zeros((1, 2, 2)); x[0, 1, 0] = k; x[0, 1, 1] = m - k; x[0, 0, 0] = 1; return x
def run(kind, alpha, dlt, m, sims):
    h = 0
    for _ in range(sims):
        K = rng.binomial(2 * m, 0.03)
        d = ExactChangeDetector(n=1, alpha_run=alpha, reset_mode="fresh", channels=C) if kind == "certified" else SRDetector(n=1, alpha=2 * alpha / C)
        d.seed(loc(K, 2 * m))
        for t in range(1, 13):
            p = 0.03 + (dlt if t >= 7 else 0)
            if d.update(loc(rng.binomial(m, p), m))["alarm"]:
                h += (t >= 7) if dlt > 0 else 1; break
    return h / sims
rows = []
for kind, grid in [("certified", [0.024, 0.3, 3.0, 24.0]), ("plug-in", [0.0005, 0.002, 0.024, 0.1])]:
    for alpha in grid:
        for m in (200, 400):
            fa1 = run(kind, alpha, 0.0, m, 3000)
            rows.append({"detector": kind, "nominal_alpha": alpha, "shots": m, "fa_system": min(1, C * fa1), "power_0.04": run(kind, alpha, 0.04, m, 600)})
            print(rows[-1], flush=True)
r = pd.DataFrame(rows); Path(a.out).mkdir(parents=True, exist_ok=True); r.to_csv(Path(a.out) / "fa_matched.csv", index=False); print(r.to_string(index=False))
