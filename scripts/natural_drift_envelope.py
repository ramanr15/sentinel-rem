"""How large is natural readout drift on these devices, and how much of it could the certified
detector see? (review request: natural-drift validation; post hoc, from existing data)

Every hardware session begins with a calibration block taken before any perturbation. For each
pair of sessions on the same device and qubit block, the change of every qubit's P(0|1) and P(1|0)
between their calibration blocks is a sample of natural drift over the time between them, across
provider recalibrations. Each change is compared with the certified detector's envelope: the
smallest change it catches within seven batches with probability >= 0.9 at 200 and at 400 shots
per split channel (results/design_chart: 0.08 at 200 shots, 0.04 at 400 shots, base rate 0.03).

    python scripts/natural_drift_envelope.py
Output: results/natural_drift_envelope/{pairs.csv, summary.json}
"""
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.bits import counts_to_arrays  # noqa: E402

# sessions in the OUT-OF-RANGE state (results/operating_states.csv) are a device fault, not drift
_ops = ROOT / "results" / "operating_states.csv"
EXCLUDE = set()
if _ops.exists():
    _o = pd.read_csv(_ops); EXCLUDE = set(_o[_o.statistical_state == "OUT-OF-RANGE"].run)
rows = []
for run in sorted((ROOT / "runs").iterdir()):
    if run.name in EXCLUDE:
        continue
    f = run / "records.jsonl"; dj = run / "design.json"
    if not f.exists() or not dj.exists():
        continue
    d = json.loads(dj.read_text())
    first = json.loads(f.open().readline())
    if first.get("t") != 0 or "sent:0" not in first.get("counts", {}):
        continue
    n, S = d["n"], np.asarray(d["sentinels"])
    k = np.zeros((n, 2)); m = np.zeros((n, 2))
    for r, s in enumerate(S):
        b, w = counts_to_arrays(first["counts"][f"sent:{r}"], n)
        for q in range(n):
            st = int(s[q]); k[q, st] += float((w * (b[:, q] != st)).sum()); m[q, st] += float(w.sum())
    cal = {}
    cf = run / "calibration_ids.json"
    if cf.exists():
        v = [x for x in json.loads(cf.read_text()).values() if x]
        cal = v[0][:8] if v else ""
    rows.append({"run": run.name, "device": run.name.split("_")[0], "layout": str(sorted(d["layout"])),
                 "time": first.get("time_start"), "cal": cal,
                 "p10": (k[:, 0] / m[:, 0]).tolist(), "p01": (k[:, 1] / m[:, 1]).tolist(),
                 "m10": m[:, 0].tolist(), "m01": m[:, 1].tolist()})
S = pd.DataFrame(rows).dropna(subset=["time"])
pairs = []
for (dev, lay), g in S.groupby(["device", "layout"]):
    g = g.sort_values("time")
    for a, b in itertools.combinations(g.itertuples(), 2):
        hours = (b.time - a.time) / 3600
        for q in range(len(a.p01)):
            for lab, x, y, mx, my in (("P(0|1)", a.p01[q], b.p01[q], a.m01[q], b.m01[q]),
                                      ("P(1|0)", a.p10[q], b.p10[q], a.m10[q], b.m10[q])):
                se = np.sqrt(x * (1 - x) / mx + y * (1 - y) / my)
                pairs.append({"device": dev, "layout": lay, "a": a.run, "b": b.run, "hours": hours,
                              "same_cal": a.cal == b.cal and a.cal != "", "qubit": q, "rate": lab,
                              "change": y - x, "se": se})
P = pd.DataFrame(pairs)
out = ROOT / "results" / "natural_drift_envelope"; out.mkdir(parents=True, exist_ok=True)
P.to_csv(out / "pairs.csv", index=False)
res = {"sessions": int(len(S)), "session_pairs": int(P[["a", "b"]].drop_duplicates().shape[0])}
for lab in ("P(0|1)", "P(1|0)"):
    x = P[P.rate == lab]
    for scope, y in (("all", x), ("same_calibration_set", x[x.same_cal]), ("different_calibration_set", x[~x.same_cal]),
                     ("within_6h", x[x.hours <= 6]), ("over_24h", x[x.hours > 24])):
        if len(y) == 0:
            continue
        c = y.change.abs()
        res[f"{lab} {scope}"] = {"qubit_pairs": int(len(y)), "median_abs": round(float(c.median()), 4),
                                 "p90_abs": round(float(c.quantile(0.9)), 4), "max_abs": round(float(c.max()), 4),
                                 "frac_ge_0.02": round(float((c >= 0.02).mean()), 3),
                                 "frac_ge_0.04": round(float((c >= 0.04).mean()), 3),
                                 "frac_ge_0.08": round(float((c >= 0.08).mean()), 3),
                                 "frac_significant_z3": round(float((c / y.se >= 3).mean()), 3)}
(out / "summary.json").write_text(json.dumps(res, indent=1) + "\n")
print(json.dumps(res, indent=1))
