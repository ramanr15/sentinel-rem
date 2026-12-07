"""End-to-end false-alarm check of the certified controller exactly as deployed:
the policy object `sentinel_certified` from default_policies, fed SentinelStats with
per-circuit counts (four sentinel circuits, each qubit prepared in each state by two of
them, rates differing between circuits by a crosstalk factor 1 +- d), no drift.

    python scripts/certified_policy_check.py --reps 1000 --out results/detector_guarantee/certified_policy.csv
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.model import SentinelStats  # noqa: E402
from sentinel_rem.policies import default_policies  # noqa: E402

N, NS, T, H = 6, 4, 12, 200
PREP = np.array([[0, 1, 0, 1, 0, 1], [1, 0, 1, 0, 1, 0], [0, 0, 0, 0, 0, 0], [1, 1, 1, 1, 1, 1]])


def stats(e0, e1, d, rng, m=H):
    circ = np.zeros((NS, N, 2, 2))
    for r in range(NS):
        f = 1 - d if r % 2 == 0 else 1 + d
        for q in range(N):
            b = PREP[r, q]
            p = np.minimum((e1[q] if b else e0[q]) * f, 0.5)
            k = rng.binomial(m, p)
            circ[r, q, b, 1 - b] = k
            circ[r, q, b, b] = m - k
    return SentinelStats(circ.sum(0), np.zeros((0, 4, 4)), circ)


ap = argparse.ArgumentParser()
ap.add_argument("--reps", type=int, default=1000)
ap.add_argument("--out", default="results/detector_guarantee/certified_policy.csv")
a = ap.parse_args()
rng = np.random.default_rng(17)
rows = []
for ar in (0.024, 0.3):
    for d in (0.0, 0.5, 0.9):
        fa = 0
        for _ in range(a.reps):
            e0, e1 = rng.uniform(0.005, 0.03, N), rng.uniform(0.015, 0.06, N)
            pol = [p for p in default_policies(N, [], {"policy": {"alpha_run": ar}}) if p.name == "sentinel_certified"][0]
            t0 = stats(e0, e1, d, rng, m=2 * H)
            pol.start(t0, t0)
            fa += any((pol.step(t, stats(e0, e1, d, rng)), pol.info()["alarm"])[1] for t in range(1, T + 1))
        thr = pol.det.log_threshold
        rows.append({"alpha_run": ar, "crosstalk_d": d, "false_alarm": fa / a.reps, "runs": a.reps,
                     "log_threshold": thr, "channels": int(round(np.exp(thr) * ar))})
        print(rows[-1], flush=True)
Path(a.out).parent.mkdir(parents=True, exist_ok=True)
pd.DataFrame(rows).to_csv(a.out, index=False)
