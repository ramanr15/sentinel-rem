"""Replay only the drift detector over saved sessions for several alpha values.

Gives per-session false-alarm probability and detection delay (paper Fig. 4) and
is used to choose the frozen alpha. Works on simulation run folders, or on
hardware sessions passed with --runs.

    python scripts/detector_sensitivity.py --root results/sim_pilot_8q/runs --out results/sim_pilot_8q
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
from sentinel_rem.bits import thin_counts  # noqa: E402
from sentinel_rem.drift import make_trajectory  # noqa: E402
from sentinel_rem.model import stats_from_counts  # noqa: E402
from sentinel_rem.monitor import SRDetector  # noqa: E402

ALPHAS = (0.02, 0.01, 0.005, 0.002, 0.001)


def change_point(run: Path, design):
    """Recover the scenario's change point from the run name (sim) or the sealed file (hardware)."""
    sealed = run / "injection_sealed.json"
    if sealed.exists():
        return json.loads(sealed.read_text())["change_batch"], "hardware"
    name = run.name  # e.g. 8q_step_s3
    parts = name.split("_")
    scen, seed = "_".join(parts[1:-1]), int(parts[-1][1:])
    rng = np.random.default_rng(10_000 + seed)
    tr = make_trajectory(design["n"], len(design["pairs"]), design["T"], scen, rng)
    return (tr.change_points[0] if (tr.change_points and scen.startswith("step")) else None), scen


def replay(design, recs, alpha, warmup=2, seed=0):
    n, pairs = design["n"], [tuple(p) for p in design["pairs"]]
    S = np.array(design["sentinels"], dtype=np.int8)
    keep = design["c0_blocks"] * (design.get("sentinel_shots") or design["shots"])
    rng = np.random.default_rng(seed + 1)
    t0 = stats_from_counts({r: thin_counts(recs[0]["counts"][f"sent:{r}"], keep, rng) for r in range(len(S))},
                           S, pairs, n)
    det = SRDetector(n, alpha=alpha, warmup=warmup)
    det.seed(t0.local)
    alarms = []
    for rec in recs[1:]:
        st = stats_from_counts({r: rec["counts"][f"sent:{r}"] for r in range(len(S))}, S, pairs, n)
        if det.update(st.local)["alarm"]:
            alarms.append(rec["t"])
    return alarms


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", help="folder containing many session folders")
    ap.add_argument("--runs", nargs="*", default=[])
    ap.add_argument("--out", default=".")
    a = ap.parse_args()
    runs = [Path(r) for r in a.runs] + (sorted(Path(a.root).iterdir()) if a.root else [])
    rows = []
    for run in runs:
        design, recs = load_records(run)
        tau, scen = change_point(run, design)
        for al in ALPHAS:
            alarms = replay(design, recs, al)
            pre = [x for x in alarms if tau is None or x < tau]
            post = [x for x in alarms if tau is not None and x >= tau]
            rows.append({"run": run.name, "scenario": scen, "n": design["n"], "alpha": al,
                         "false_alarm": len(pre) > 0, "detected": bool(post),
                         "delay": (post[0] - tau) if post else np.nan, "has_change": tau is not None})
    df = pd.DataFrame(rows)
    out = Path(a.out)
    df.to_csv(out / "detector_sensitivity_raw.csv", index=False)
    null = df[df.scenario == "static"].groupby("alpha").false_alarm.mean().rename("P(false alarm | static session)")
    steps = df[df.scenario.str.startswith("step")]
    g = steps.groupby(["scenario", "alpha"]).agg(P_detect=("detected", "mean"), median_delay=("delay", "median"),
                                                 P_false_alarm_before=("false_alarm", "mean"))
    print(null.to_string())
    print(g.round(3).to_string())
    null.to_csv(out / "detector_null.csv")
    g.to_csv(out / "detector_steps.csv")


if __name__ == "__main__":
    main()
