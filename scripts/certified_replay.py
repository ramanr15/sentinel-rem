"""Replay recorded sessions with the certified configuration (plug-in-free detector, fresh
restarts) next to the pre-registered SENTINEL and static calibration. Per session:
post-change error (product, Bell), coverage, alarm batches of both detectors.

    python scripts/certified_replay.py --runs runs/garnet_e1_s01 ... --config configs/e1_s01.json --out results/certified
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.evaluate import evaluate_session  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--runs", nargs="+", required=True)
ap.add_argument("--config", required=True)
ap.add_argument("--R", type=int, default=400)
ap.add_argument("--out", required=True)
a = ap.parse_args()
cfg = json.loads(Path(a.config).read_text())
cfg["policy"]["only_policies"] = ["static", "sentinel", "sentinel_certified"]
rows, al = [], []
for r in a.runs:
    run = Path(r)
    design, recs = load_records(run)
    tau = json.loads((run / "injection_sealed.json").read_text()).get("change_batch")
    df, det = evaluate_session(design, recs, cfg=cfg, R=a.R, seed=0)
    post = df[df.t >= tau]
    for (kind, pol), g in post.groupby(["kind", "policy"]):
        pb = g.groupby("t").abs_err.mean()
        rows.append({"run": run.name, "tau": tau, "kind": kind, "policy": pol, "err": pb.mean(),
                     "coverage": g.covered.mean(), "n_intervals": len(g)})
    for pol, g in det.groupby("policy"):
        al.append({"run": run.name, "tau": tau, "policy": pol, "alarms": g[g.alarm == True].t.tolist()})  # noqa: E712
    print(run.name, flush=True)
o = Path(a.out)
o.mkdir(parents=True, exist_ok=True)
pd.DataFrame(rows).to_csv(o / "errors.csv", index=False)
pd.DataFrame(al).to_csv(o / "alarms.csv", index=False)
