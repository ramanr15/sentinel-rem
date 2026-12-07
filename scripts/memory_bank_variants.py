"""Sensitivity of SENTINEL to its own memory settings, in the calibration-level simulation
of memory_study.py: the bank of forgetting factors and the fixed-share rate.

    python scripts/memory_bank_variants.py --reps 300 --out results/memory_study/bank_variants.csv
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from memory_study import M, M0, N, SCEN, T, ZS, path, stats  # noqa: E402
from sentinel_rem.policies import Sentinel  # noqa: E402

VARIANTS = {"default {1,.9,.7,.4}, eta .05": {},
            "{1,.7}": {"lambdas": (1.0, 0.7)}, "{1,.9}": {"lambdas": (1.0, 0.9)},
            "{.9,.7,.4}": {"lambdas": (0.9, 0.7, 0.4)},
            "8 factors 1..0.2": {"lambdas": (1.0, 0.95, 0.9, 0.8, 0.7, 0.5, 0.4, 0.2)},
            "eta .01": {"share": 0.01}, "eta .2": {"share": 0.2}}

ap = argparse.ArgumentParser()
ap.add_argument("--reps", type=int, default=300)
ap.add_argument("--out", default="results/memory_study/bank_variants.csv")
a = ap.parse_args()
rng = np.random.default_rng(5)
rows = []
for scen in SCEN:
    for rep in range(a.reps):
        E0, E1 = path(scen, rng)
        t0 = stats(E0[0], E1[0], M0, rng)
        pols = {}
        for name, kw in VARIANTS.items():
            p = Sentinel(N, [], **kw)
            p.start(t0, t0)
            pols[name] = p
        acc = {k: [] for k in pols}
        for t in range(1, T + 1):
            st = stats(E0[t], E1[t], M, rng)
            for name, p in pols.items():
                L, _ = p.step(t, st).mean()
                e0h, e1h = L[:, 0, 1], L[:, 1, 0]
                zobs = (1 - E0[t] - E1[t])[:, None] * ZS[None, :] + (E1[t] - E0[t])[:, None]
                zhat = (zobs - (e1h - e0h)[:, None]) / (1 - e0h - e1h)[:, None]
                acc[name].append(np.abs(zhat - ZS[None, :]).mean())
        for name, v in acc.items():
            rows.append({"scenario": scen, "rep": rep, "variant": name, "z_err": float(np.mean(v))})
    print(scen, flush=True)
d = pd.DataFrame(rows)
Path(a.out).parent.mkdir(parents=True, exist_ok=True)
d.to_csv(a.out, index=False)
print((d.groupby(["variant", "scenario"]).z_err.mean().unstack() * 1000).round(2))
