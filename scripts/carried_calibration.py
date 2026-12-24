"""Natural drift on hardware, retrospectively: what does a calibration carried over from an earlier
session cost, and does the certified controller recover from it? (review request; post hoc)

For every session B with a sealed change batch tau, take the most recent earlier session A on the
same device, qubit block and sentinel design, under a different provider calibration set. Replace
B's own calibration block with A's and replay only B's batches before tau, which carry no induced
change: every difference between A's calibration and B's batches is natural drift (provider
recalibration, day-to-day change). Policies, on the same counts and inversion:
  stale static      static calibration from A's block (a calibration carried over)
  certified         the certified controller seeded with A's block, then B's interleaved sentinels
  fresh static      static calibration from B's own block (the reference a user would have
                    obtained by recalibrating at the start)
Endpoint: mean |error| of B's product-probe observables over its pre-change batches. Also reported:
whether and when the certified detector alarmed, which under natural drift is a true alarm when the
carried calibration differs from B's channel.

    python scripts/carried_calibration.py
Output: results/carried_calibration/{pairs.csv, summary.json}
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import sentinel_rem.evaluate as ev  # noqa: E402
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.stats import exact_signflip_p  # noqa: E402

CFG = {"policy": {"only_policies": ["static", "sentinel_certified"]}}

sess = []
for run in sorted((ROOT / "runs").iterdir()):
    if not (run / "injection_sealed.json").exists() or not (run / "records.jsonl").exists():
        continue
    d = json.loads((run / "design.json").read_text())
    first = json.loads((run / "records.jsonl").open().readline())
    if first.get("t") != 0 or "sent:0" not in first["counts"]:
        continue
    cal = [x for x in json.loads((run / "calibration_ids.json").read_text()).values() if x] if (run / "calibration_ids.json").exists() else []
    sess.append({"run": run.name, "device": run.name.split("_")[0], "layout": str(d["layout"]),
                 "sent": str(d["sentinels"]), "time": first.get("time_start"), "cal": cal[0][:8] if cal else "",
                 "tau": json.loads((run / "injection_sealed.json").read_text())["change_batch"]})
S = pd.DataFrame(sess).dropna(subset=["time"]).sort_values("time")
rows = []
for b in S.itertuples():
    if b.tau < 4:
        continue
    prev = S[(S.device == b.device) & (S.layout == b.layout) & (S.sent == b.sent) & (S.time < b.time) & (S.cal != b.cal)]
    if prev.empty:
        continue
    a = prev.iloc[-1]
    dB, rB = load_records(ROOT / "runs" / b.run); dA, rA = load_records(ROOT / "runs" / a.run)
    dB = dict(dB); dB["twirl"] = []
    pre = [r for r in rB[1:] if r["t"] < b.tau]
    res = {}
    for lab, rec0 in (("carried", rA[0]), ("fresh", rB[0])):
        df, det = ev.evaluate_session(dB, [rec0] + pre, cfg=CFG, R=100, seed=0)
        p = df[df.kind == "product"]
        e = p.groupby(["policy", "t"]).abs_err.mean().groupby("policy").mean()
        res[lab] = e
        if lab == "carried":
            al = det[(det.policy == "sentinel_certified") & (det.alarm == True)].t.tolist()  # noqa: E712
    rows.append({"B": b.run, "A": a.run, "hours": round((b.time - a.time) / 3600, 1), "pre_batches": len(pre),
                 "stale_static": res["carried"]["static"], "certified_from_carried": res["carried"]["sentinel_certified"],
                 "fresh_static": res["fresh"]["static"], "certified_alarms": str(al)})
    print(rows[-1], flush=True)
P = pd.DataFrame(rows)
out = ROOT / "results" / "carried_calibration"; out.mkdir(parents=True, exist_ok=True)
P.to_csv(out / "pairs.csv", index=False)
d1 = (P.stale_static - P.certified_from_carried).values
d2 = (P.certified_from_carried - P.fresh_static).values
summ = {"pairs": int(len(P)), "hours_median": float(P.hours.median()),
        "stale_static_mean": round(float(P.stale_static.mean()), 4),
        "certified_mean": round(float(P.certified_from_carried.mean()), 4),
        "fresh_static_mean": round(float(P.fresh_static.mean()), 4),
        "certified_better_than_stale": f"{int((d1 > 0).sum())} of {len(d1)}", "mean_gain": round(float(d1.mean()), 4),
        "signflip_p_one_sided": float(exact_signflip_p(d1)),
        "certified_minus_fresh_mean": round(float(d2.mean()), 4),
        "sessions_with_certified_alarm": int((P.certified_alarms != "[]").sum())}
(out / "summary.json").write_text(json.dumps(summ, indent=1) + "\n")
print(json.dumps(summ, indent=1))
