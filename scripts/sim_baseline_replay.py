"""Replay stored simulation sessions with extra baselines (window + alarm, window lengths).

Only point estimates are needed, so few posterior draws are used. Error is the
post-change product-probe error for step scenarios and the whole-session error
otherwise, as in run_sim_study.py.

    python scripts/sim_baseline_replay.py --study results/sim_full --config configs/sim_study.json --out results/sim_full/baseline_replay.csv
"""
from __future__ import annotations

import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.evaluate import evaluate_session  # noqa: E402

POLS = ["sentinel", "sentinel_noreset", "static", "window1", "window2", "window3", "window6",
        "window2_alarm", "window3_alarm", "window6_alarm", "forget0.8"]


def one(args):
    run, cfg, cps = args
    name = run.name
    n, scen, sd = name.split("_")[0], "_".join(name.split("_")[1:-1]), int(name.split("_")[-1][1:])
    nq = int(n[:-1])
    design, recs = load_records(run)
    df, _ = evaluate_session(design, recs, cfg=cfg, R=10, seed=sd)
    cp = cps.get((nq, scen, sd))
    g = df[df.kind == "product"]
    step = cp is not None and scen.startswith("step")
    sel = g[g.t >= cp] if step else g
    e = sel.groupby("policy").abs_err.mean()
    return [{"n": nq, "scenario": scen, "seed": sd, "policy": p, "err": v} for p, v in e.items()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--study", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--procs", type=int, default=2)
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    cfg["policy"]["extra_baselines"] = {"windows": [1, 2, 3, 6], "window_alarm": [2, 3, 6]}
    cfg["policy"]["only_policies"] = POLS
    cfg["policy"].pop("exact_arm", None)
    cps = {(e["n"], e["scenario"], e["seed"]): (e["change_points"][0] if e["change_points"] else None)
           for e in json.loads((Path(a.study) / "detections.json").read_text())}
    runs = sorted((Path(a.study) / "runs").iterdir())
    with Pool(a.procs) as pool:
        res = pool.map(one, [(r, cfg, cps) for r in runs], chunksize=4)
    d = pd.DataFrame([x for r in res for x in r])
    d.to_csv(a.out, index=False)
    piv = d.groupby(["scenario", "policy"]).err.mean().unstack(0)
    with pd.option_context("display.width", 250):
        print(piv.round(4))


if __name__ == "__main__":
    main()
