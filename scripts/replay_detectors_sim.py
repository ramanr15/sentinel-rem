"""Run both change detectors on the stored simulation sessions (sentinel counts only).

    python scripts/replay_detectors_sim.py --runs-dir results/sim_full/runs --out results/sim_full/detector_exact_vs_sr.csv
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
from sentinel_rem.model import stats_from_counts  # noqa: E402
from sentinel_rem.monitor import ExactChangeDetector, SRDetector  # noqa: E402


def alarms_for(run: Path, seed: int = 0):
    d, recs = load_records(run)
    n, pairs = d["n"], [tuple(p) for p in d["pairs"]]
    S = np.array(d["sentinels"], dtype=np.int8)
    ns = len(S)
    t0 = {r: recs[0]["counts"][f"sent:{r}"] for r in range(ns)}
    keep = d["c0_blocks"] * (d.get("sentinel_shots") or d["shots"])
    sub_rng = np.random.default_rng(seed + 1)   # same subsample as evaluate_session
    t0_sub = stats_from_counts({r: thin_counts(c, keep, sub_rng) for r, c in t0.items()}, S, pairs, n)
    dets = {"sr": SRDetector(n, alpha=0.002, warmup=2), "exact": ExactChangeDetector(n, alpha_run=0.024)}
    for x in dets.values():
        x.seed(t0_sub.local.copy())
    out = {k: [] for k in dets}
    for rec in recs[1:]:
        st = stats_from_counts({r: rec["counts"][f"sent:{r}"] for r in range(ns)}, S, pairs, n)
        for k, x in dets.items():
            if x.update(st.local.copy())["alarm"]:
                out[k].append(rec["t"])
    return n, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs-dir", required=True)
    ap.add_argument("--detections", default="results/sim_full/detections.json")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cps = {}
    for e in json.loads(Path(a.detections).read_text()):
        cps[(e["n"], e["scenario"], e["seed"])] = e["change_points"]
    rows = []
    for run in sorted(Path(a.runs_dir).iterdir()):
        nq, sc, sd = run.name.split("_", 2)[0], "_".join(run.name.split("_")[1:-1]), run.name.split("_")[-1]
        n, al = alarms_for(run, int(sd[1:]))
        cp = cps.get((n, sc, int(sd[1:])), [])
        tau = cp[0] if cp and sc.startswith("step") else None
        for k, ts in al.items():
            rows.append({"n": n, "scenario": sc, "seed": int(sd[1:]), "detector": k, "alarms": ts,
                         "false_alarm": any(t < tau for t in ts) if tau else (len(ts) > 0 and sc == "static"),
                         "delay": (min(t for t in ts if t >= tau) - tau) if tau and any(t >= tau for t in ts) else np.nan})
    df = pd.DataFrame(rows)
    df.to_csv(a.out, index=False)
    g = df.groupby(["scenario", "detector"]).agg(sessions=("seed", "size"), false_alarm=("false_alarm", "mean"),
                                                 detected=("delay", lambda x: x.notna().mean()),
                                                 mean_delay=("delay", "mean")).round(3)
    print(g)


if __name__ == "__main__":
    main()
