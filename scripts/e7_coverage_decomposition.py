"""Why the readout-model intervals undercover on the deeper E7 workloads (post hoc).

The E7 intervals cover 0.93 on product probes and 0.18 on depth-4 mirror circuits. Two
causes are possible: gate error, which the readout-only model leaves out, and correlated
readout, which the local (tensored) model leaves out. This script separates them.

1. Correlated readout. evaluate_session always runs the controller with the other readout
   model too ("sentinel_pair": coupled pairs modelled jointly). If correlated readout drove
   the misses, the pair model would recover coverage.
2. Gate error. Depolarising gate noise shrinks every ideal value by a common factor f per
   circuit. We estimate f for each workload, session and batch from the other batches only
   (leave one batch out, least squares of the sentinel estimates on the ideal values), then
   ask how often the unchanged interval covers f times the ideal. If that recovers coverage,
   a uniform shrinkage of the kind gate error produces explains the misses.

Neither step changes the intervals; both only change what they are compared with.

    python scripts/e7_coverage_decomposition.py --runs runs/garnet_e7_s01 runs/garnet_e7_s02 runs/garnet_e7_s03 \
        --configs configs/e7_s01.json configs/e7_s02.json configs/e7_s03.json

Output: results/e7_coverage_decomposition/summary.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.evaluate import evaluate_session  # noqa: E402

ORDER = ["product", "bell", "ghz", "mirror2", "mirror4"]


def cls(row):
    return "mirror" + row.workload.split(":")[1] if row.kind == "mirror" else row.kind


def shrink_cover(sub):
    """Coverage of f * ideal, with f fitted on the other batches of the same workload."""
    out = []
    for (wl,), g in sub.groupby(["workload"]):
        for t in g.t.unique():
            fit = g[(g.t != t) & (g.ideal.abs() > 1e-9)]
            den = float((fit.ideal ** 2).sum())
            f = float((fit.est * fit.ideal).sum() / den) if den > 0 else 1.0
            h = g[g.t == t]
            tgt = f * h.ideal
            out.append(((h.lo <= tgt) & (tgt <= h.hi)).to_numpy())
    return float(np.concatenate(out).mean()) if out else float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--configs", nargs="+", required=True)
    ap.add_argument("--R", type=int, default=200)
    ap.add_argument("--out", default="results/e7_coverage_decomposition")
    a = ap.parse_args()
    frames = []
    for run, cp in zip(a.runs, a.configs):
        cfg = json.loads(Path(cp).read_text())
        design, recs = load_records(Path(run))
        df, _ = evaluate_session(design, recs, cfg, R=a.R, seed=0)
        df["session"] = Path(run).name
        df["cls"] = df.apply(cls, axis=1)
        frames.append(df)
    df = pd.concat(frames)
    res = {}
    for c in ORDER:
        loc = df[(df.cls == c) & (df.policy == "sentinel")]
        pair = df[(df.cls == c) & (df.policy == "sentinel_pair")]
        nz = loc[loc.ideal.abs() > 1e-9]
        res[c] = {
            "n_estimates": int(len(loc)),
            "coverage_local_model": round(float(loc.covered.mean()), 3),
            "coverage_pair_model": round(float(pair.covered.mean()), 3),
            "coverage_of_shrunk_ideal_local_model": round(shrink_cover(loc), 3),
            "mean_fitted_shrink_factor": round(float((nz.est * nz.ideal).sum() / (nz.ideal ** 2).sum()), 3)
            if len(nz) else None,
            "median_interval_width": round(float(loc.width.median()), 4),
        }
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
