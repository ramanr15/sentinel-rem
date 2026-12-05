"""How much sentinel overhead is needed? (simulation, answers the overhead objection)

Fixes the target workload (300 shots per probe) and varies the sentinel shots per
batch. Static always receives the same total calibration budget as the sentinel
policies, so each row is budget-matched within itself.

    python scripts/overhead_sweep.py --out results/overhead --seeds 12
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_sim_study as rs  # noqa: E402

SENT_SHOTS = (50, 100, 300)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results/overhead")
    ap.add_argument("--seeds", type=int, default=12)
    ap.add_argument("--procs", type=int, default=2)
    a = ap.parse_args()
    base = json.loads((Path(__file__).resolve().parents[1] / "configs/sim_pilot_8q.json").read_text())
    base["design"].update(twirl_masks=0, mirror_depths=[], ghz=False)
    tasks = []
    for ss in SENT_SHOTS:
        cfg = copy.deepcopy(base)
        cfg["design"]["sentinel_shots"] = ss
        for sc in ("static", "step_strong"):
            for s in range(a.seeds):
                tasks.append((cfg, (2, 4), sc, s, str(Path(a.out) / f"runs_{ss}")))
    with Pool(a.procs) as pool:
        res = pool.map(rs.one_session, tasks)
    rows = []
    for (cfg, _, sc, s, _), (r, d) in zip(tasks, res):
        ss = cfg["design"]["sentinel_shots"]
        n_sent, T, sh, npb = 4, cfg["design"]["T"], cfg["design"]["shots"], cfg["design"]["n_product"]
        frac = n_sent * ss / (n_sent * ss + npb * sh)
        for x in r:
            if "kind" in x and isinstance(x.get("kind"), str):
                continue
            rows.append({"sentinel_shots": ss, "overhead_fraction": round(frac, 3), "scenario": sc, "seed": s,
                         "policy": x["policy"], "err_post": x["err_post"], "coverage": x["coverage"],
                         "alarms": json.dumps(d["alarms"]), "cp": json.dumps(d["change_points"])})
    df = pd.DataFrame(rows)
    out = Path(a.out)
    df.to_csv(out / "overhead_sessions.csv", index=False)
    piv = df[df.policy.isin(["static", "sentinel", "window3", "oracle"])].groupby(
        ["scenario", "sentinel_shots", "overhead_fraction", "policy"]).err_post.mean().unstack().round(4)
    piv.to_csv(out / "overhead_summary.csv")
    print(piv.to_string())


if __name__ == "__main__":
    main()
