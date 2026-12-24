"""Post hoc diagnostic for E16 (not part of the frozen analysis): which qubits did the
one-qubit delay actually change?

The frozen endpoint L1 asks whether the first channel-local alarm names only the sealed qubit.
This script measures, from the sentinels alone, each qubit's P(0|1) and P(1|0) before and after
the sealed change batch, with Wilson-free normal standard errors, so that the L1 result can be
read against what the perturbation did to each qubit.

    python scripts/e16_change_footprint.py
Output: results/e16/footprint.csv
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from analyze_hw3 import rates  # noqa: E402

RUNS = ["garnet_e16_g01", "garnet_e16_g02", "emerald_e16_m01", "emerald_e16_m02b", "emerald_e16_m03b"]
rows = []
for name in RUNS:
    run = ROOT / "runs" / name
    d, recs = load_records(run)
    sl = json.loads((run / "injection_sealed.json").read_text())
    tau = sl["change_batch"]
    sealed_q = [k for k in ("qubit", "target_qubit", "spectator") if k in sl]
    q_sealed = sl[sealed_q[0]] if sealed_q else None
    acc = {}
    for rec in recs:
        if rec["t"] < 1:
            continue
        k, m = rates(rec, d)
        key = "post" if rec["t"] >= tau else "pre"
        K, M = acc.get(key, (0, 0))
        acc[key] = (K + k, M + m)
    (kp, mp), (ka, ma) = acc["pre"], acc["post"]
    for q in range(d["n"]):
        for s, lab in ((1, "P(0|1)"), (0, "P(1|0)")):
            a, b = kp[q, s] / mp[q, s], ka[q, s] / ma[q, s]
            se = np.sqrt(a * (1 - a) / mp[q, s] + b * (1 - b) / ma[q, s])
            rows.append({"run": name, "tau": tau, "sealed_qubit": q_sealed, "qubit": q, "rate": lab,
                         "pre": round(a, 4), "post": round(b, 4), "change": round(b - a, 4), "z": round((b - a) / se, 1)})
df = pd.DataFrame(rows)
df.to_csv(ROOT / "results" / "e16" / "footprint.csv", index=False)
p = df[df.rate == "P(0|1)"].pivot(index="qubit", columns="run", values="change")
print(p.to_string())
print(df[df.rate == "P(0|1)"].groupby("run").apply(lambda g: pd.Series({"sealed": g.sealed_qubit.iloc[0], "changed_z>5": int((g.z > 5).sum()), "max_change_sealed": g[g.qubit == g.sealed_qubit].change.max(), "mean_change_others": g[g.qubit != g.sealed_qubit].change.mean()})).to_string())
