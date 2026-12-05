"""Simulation study: drift scenarios x seeds x register sizes.

Usage:
    python scripts/run_sim_study.py --config configs/sim_study.json --out results/sim
    python scripts/run_sim_study.py --config configs/sim_study.json --out results/sim_quick --quick
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.acquisition import Design, load_records, run_session  # noqa: E402
from sentinel_rem.drift import AerDriftBackend, make_trajectory, true_matrices  # noqa: E402
from sentinel_rem.evaluate import evaluate_session  # noqa: E402
from sentinel_rem.plots import scenario_bars  # noqa: E402
from sentinel_rem.stats import holm, paired_summary  # noqa: E402


def grid_edges(rows, cols):
    """Square-lattice patch, matching the IQM Garnet/Emerald connectivity class."""
    idx = lambda r, c: r * cols + c  # noqa: E731
    e = []
    for r in range(rows):
        for c in range(cols):
            if c + 1 < cols:
                e.append((idx(r, c), idx(r, c + 1)))
            if r + 1 < rows:
                e.append((idx(r, c), idx(r + 1, c)))
    return e


def one_session(args):
    cfg, size, scenario, seed, work = args
    rows, cols = size
    n = rows * cols
    d = Design(n=n, edges=grid_edges(rows, cols), seed=seed, **cfg["design"]).build()
    rng = np.random.default_rng(10_000 + seed)
    traj = make_trajectory(n, len(d.pairs), d.T, scenario, rng)
    run_dir = Path(work) / f"{n}q_{scenario}_s{seed}"
    run_session(d, AerDriftBackend(traj, d.pairs, seed=seed), run_dir, resume=False, verbose=False)
    des, recs = load_records(run_dir)
    df, det = evaluate_session(des, recs, cfg=cfg, truth_fn=lambda t: true_matrices(traj, t, d.pairs),
                               R=cfg.get("R", 150), seed=seed)
    cp = traj.change_points[0] if traj.change_points else None
    prim = df[df.kind == "product"]
    out = []
    for pol, g in prim.groupby("policy"):
        step = cp is not None and scenario.startswith("step")
        post = g[g.t >= cp] if step else g
        trans = g[(g.t >= cp) & (g.t < cp + 3)] if step else g
        out.append({"n": n, "scenario": scenario, "seed": seed, "policy": pol,
                    "err": g.abs_err.mean(), "err_post": post.abs_err.mean(),
                    "err_transient": trans.abs_err.mean(),
                    "coverage": g.covered.mean(), "width": g.width.mean()})
    for kind in ("mirror", "ghz", "bell"):
        for pol, g in df[df.kind == kind].groupby("policy"):
            out.append({"n": n, "scenario": scenario, "seed": seed, "policy": pol, "kind": kind,
                        "err": g.abs_err.mean(), "coverage": g.covered.mean()})
    s = det[det.policy == "sentinel"]
    alarms = s.t[s.alarm.astype(bool)].tolist()
    dt = {"n": n, "scenario": scenario, "seed": seed, "alarms": alarms,
          "change_points": traj.change_points}
    return out, dt


def summarise(res: pd.DataFrame, rng):
    rows = []
    main = res[res.kind.isna()] if "kind" in res else res
    for (n, sc), g in main.groupby(["n", "scenario"]):
        for metric in ("err", "err_transient"):
            if metric == "err_transient" and not sc.startswith("step"):
                continue
            piv = g.pivot(index="seed", columns="policy", values=metric)
            for b in piv.columns:
                if b in ("sentinel", "oracle"):
                    continue
                s = paired_summary((piv[b] - piv["sentinel"]).values, rng)
                rows.append({"n": n, "scenario": sc, "metric": metric, "baseline": b, **s})
    out = pd.DataFrame(rows)
    # Multiplicity: each (register size, drift scenario, metric) is its own experiment;
    # Holm is applied across the baselines within it (not across all ~300 tests, which
    # would make even 12/12 sessions in one direction unreachable at n = 12).
    out["p_holm_t"] = np.nan
    out["p_holm_w"] = np.nan
    for _, idx in out.groupby(["n", "scenario", "metric"]).groups.items():
        out.loc[idx, "p_holm_t"] = holm(out.loc[idx, "p_t"].fillna(1).values)
        out.loc[idx, "p_holm_w"] = holm(out.loc[idx, "p_w"].fillna(1).values)
    return out


def detection_table(dets: pd.DataFrame, T: int):
    rows = []
    for (n, sc), g in dets.groupby(["n", "scenario"]):
        fa, delays, missed, sessions = 0, [], 0, len(g)
        for _, r in g.iterrows():
            cps = r.change_points
            if sc.startswith("step"):
                tau = cps[0]
                fa += sum(a < tau for a in r.alarms)
                after = [a for a in r.alarms if a >= tau]
                if after:
                    delays.append(after[0] - tau)
                else:
                    missed += 1
            elif sc == "static":
                fa += len(r.alarms)
        rows.append({"n": n, "scenario": sc, "sessions": sessions,
                     "false_alarms_per_100_batches": 100 * fa / (sessions * T) if (sc == "static" or sc.startswith("step")) else np.nan,
                     "detected": (sessions - missed) if sc.startswith("step") else np.nan,
                     "median_delay": float(np.median(delays)) if delays else np.nan})
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/sim_study.json")
    ap.add_argument("--out", default="results/sim")
    ap.add_argument("--quick", action="store_true", help="few seeds, smallest size only")
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--summarize-only", action="store_true", help="recompute tables from saved session files")
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    sizes = [tuple(s) for s in cfg["sizes"]]
    seeds = range(cfg["seeds"])
    if a.quick:
        sizes, seeds = sizes[:1], range(4)
    t0 = time.time()
    if a.summarize_only:
        res = pd.read_csv(out / "session_metrics.csv")
        dets = pd.read_json(out / "detections.json")
    else:
        tasks = [(cfg, sz, sc, s, str(out / "runs")) for sz in sizes for sc in cfg["scenarios"] for s in seeds]
        with Pool(a.procs) as pool:
            results = pool.map(one_session, tasks)
        res = pd.DataFrame([r for rs, _ in results for r in rs])
        dets = pd.DataFrame([d for _, d in results])
        res.to_csv(out / "session_metrics.csv", index=False)
        dets.to_json(out / "detections.json", orient="records")
    rng = np.random.default_rng(0)
    summ = summarise(res, rng)
    summ.to_csv(out / "paired_comparisons.csv", index=False)
    det_tab = detection_table(dets, cfg["design"]["T"])
    det_tab.to_csv(out / "detection.csv", index=False)
    main_ = res[res.kind.isna()] if "kind" in res else res
    tab = main_.groupby(["n", "scenario", "policy"])[["err", "err_post", "err_transient", "coverage", "width"]].mean()
    tab.to_csv(out / "mean_metrics.csv")
    for n in sorted(summ.n.unique()):
        scenario_bars(summ[(summ.n == n) & (summ.metric == "err")], out / f"fig_sim_paired_{n}q.pdf",
                      ylabel="Δ mean |error| vs. sentinel")
    print(tab.round(4).to_string())
    print(summ.round(4).to_string())
    print(det_tab.to_string())
    print(f"done in {time.time() - t0:.0f}s -> {out}")


if __name__ == "__main__":
    main()
