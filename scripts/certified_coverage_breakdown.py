"""Where does the prospective replication's product-probe undercoverage come from? (post hoc)

Re-evaluates the sixteen sessions exactly as the frozen script does (same cfg, R=400, seed 0)
and splits the certified configuration's post-change coverage by: alarm batch versus later
batches, observable weight (single-qubit Z versus two-qubit ZZ), and device.

    python scripts/certified_coverage_breakdown.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.evaluate import evaluate_session  # noqa: E402

RUNS = [f"runs/garnet_e1_s{s:02d}" for s in range(9, 17)] + [f"runs/emerald_em_s{s:02d}" for s in range(1, 9)]
cfg = json.loads(Path("configs/e1_s09.json").read_text())
cfg["policy"]["only_policies"] = ["static", "sentinel", "sentinel_certified"]
rows = []
for r in RUNS:
    run = Path(r)
    design, recs = load_records(run)
    tau = json.loads((run / "injection_sealed.json").read_text())["change_batch"]
    df, det = evaluate_session(design, recs, cfg=cfg, R=400, seed=0)
    al = det[(det.policy == "sentinel_certified") & (det.alarm == True)].t.tolist()  # noqa: E712
    a0 = min([t for t in al if t >= tau], default=None)
    g = df[(df.kind == "product") & (df.t >= tau)].copy()
    g["run"], g["device"] = run.name, run.name.split("_")[0]
    g["phase"] = np.where(g.t < (a0 if a0 else 10**9), "before alarm",
                          np.where(g.t == a0, "alarm batch", "after alarm"))
    rows.append(g)
    print(run.name, flush=True)
d = pd.concat(rows)
d.to_csv("results/certified_prospective/coverage_rows.csv.gz", index=False)
c = d[d.policy == "sentinel_certified"]
wcol = "weight" if "weight" in c.columns else None
out = {"overall": round(float(c.covered.mean()), 3),
       "by_phase": c.groupby("phase").covered.agg(["mean", "count"]).round(3).to_dict("index"),
       "by_device": c.groupby("device").covered.mean().round(3).to_dict()}
if wcol:
    out["by_weight"] = c.groupby(wcol).covered.agg(["mean", "count"]).round(3).to_dict("index")
    out["by_device_weight"] = c.groupby(["device", wcol]).covered.mean().round(3).unstack().to_dict("index")
out["after_alarm_only"] = round(float(c[c.phase == "after alarm"].covered.mean()), 3)
Path("results/certified_prospective/coverage_breakdown.json").write_text(json.dumps(out, indent=1, default=str))
print(json.dumps(out, indent=1, default=str))
