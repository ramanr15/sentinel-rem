"""Operational cost of the sixteen prospective certified sessions (post hoc, review request).

For each session, from jobs.json and records.jsonl: job submissions, circuits, calibration shots
(initial calibration plus interleaved sentinels), target shots, and the wall-clock time from the
first submission to the last result (queue plus execution plus transfer; the provider does not
report device execution time separately to this client). Classical controller time per batch is
measured by scripts/overhead.py and is not repeated here.

    python scripts/operational_cost.py
Output: results/operational_cost.json
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RUNS = [f"garnet_e1_s{i:02d}" for i in range(9, 17)] + [f"emerald_em_s{i:02d}" for i in range(1, 9)]

rows = []
for r in RUNS:
    d = ROOT / "runs" / r
    jobs = json.loads((d / "jobs.json").read_text())
    recs = [json.loads(x) for x in (d / "records.jsonl").read_text().splitlines() if x.strip()]
    cal = tgt = circ = 0
    for j in jobs:
        for lab in j["labels"]:
            circ += 1
            name = lab.split("|")[-1]
            if name.startswith("sent"):
                cal += j["shots"]
            else:
                tgt += j["shots"]
    t0 = min(j["submitted"] for j in jobs)
    t1 = max(x["time_end"] for x in recs)
    rows.append({"run": r, "device": r.split("_")[0], "jobs": len(jobs), "circuits": circ,
                 "calibration_shots": cal, "target_shots": tgt, "wall_clock_s": round(t1 - t0, 1),
                 "batches": sum(1 for x in recs if x.get("t", -1) >= 0)})

out = {"sessions": rows}
for dev in ("garnet", "emerald"):
    s = [x for x in rows if x["device"] == dev]
    out[dev] = {k: (int(np.median([x[k] for x in s])) if k != "wall_clock_s" else
                    [round(float(np.median([x[k] for x in s])), 1), round(float(min(x[k] for x in s)), 1), round(float(max(x[k] for x in s)), 1)])
                for k in ("jobs", "circuits", "calibration_shots", "target_shots", "batches", "wall_clock_s")}
(ROOT / "results" / "operational_cost.json").write_text(json.dumps(out, indent=1) + "\n")
print(json.dumps({k: out[k] for k in ("garnet", "emerald")}, indent=1))
