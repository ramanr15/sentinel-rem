"""Power analysis for credit-limited IQM sessions.

Simulates the *exact* hardware session (same layout graph, batches, shots,
workloads, hidden change batch rule, budget matching) under the physical drift
injection, for several injection strengths, and applies the pre-registered
hardware analysis to every simulated session. Output: expected errors, per-session
power, pooled power over 2-3 sessions, detection delay, and estimated credits.

    python scripts/power_hardware.py --out results/power --seeds 30
"""
from __future__ import annotations

import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.acquisition import Design, hidden_change_batch, load_records, run_session  # noqa: E402
from sentinel_rem.credits import estimate_credits  # noqa: E402
from sentinel_rem.drift import AerDriftBackend, make_trajectory, true_matrices  # noqa: E402
from sentinel_rem.evaluate import evaluate_session  # noqa: E402
from sentinel_rem.stats import exact_signflip_p, pooled_signflip_p  # noqa: E402

# Logical coupling graph of the 6-qubit Emerald patch chosen by --mode plan
EDGES = [(0, 1), (0, 2), (1, 3), (2, 3), (2, 4), (2, 5)]

DESIGNS = {
    "G_T12_s175": dict(T=12, shots=175, n_product=2, mirror_depths=[], bell=True),
    "G_T12_s150": dict(T=12, shots=150, n_product=2, mirror_depths=[], bell=True),
    "G_T12_s200": dict(T=12, shots=200, n_product=2, mirror_depths=[], bell=True),
    "G_T14_s150": dict(T=14, shots=150, n_product=2, mirror_depths=[], bell=True),
    "G_T14_s180": dict(T=14, shots=180, n_product=2, mirror_depths=[], bell=True),
    "G_T16_s120": dict(T=16, shots=120, n_product=2, mirror_depths=[], bell=True),
    "G_T16_s150": dict(T=16, shots=150, n_product=2, mirror_depths=[], bell=True),
    "FINAL_T12_s150_p2_bell": dict(T=12, shots=150, n_product=2, mirror_depths=[], bell=True),
    "A_T8_s200_p3": dict(T=8, shots=200, n_product=3, mirror_depths=[2]),
    "B_T12_s150_p3": dict(T=12, shots=150, n_product=3, mirror_depths=[2]),
    "C_T12_s150_p2_nomirror": dict(T=12, shots=150, n_product=2, mirror_depths=[]),
    "D_T14_s120_p3": dict(T=14, shots=120, n_product=3, mirror_depths=[2]),
}
STRENGTHS = (0.04, 0.08, 0.12)   # added P(read 0 | 1) from the pre-measurement delay
BASELINES = ("static", "trex", "periodic4", "window3", "forget0.8")


def design_for(name, seed):
    kw = dict(DESIGNS[name])
    kw.setdefault("bell", False)
    return Design(n=6, edges=EDGES, ghz=False, twirl_masks=0, c0_blocks=2, n_mirror=1, seed=seed,
                  inject={"enabled": True, "mode": "delay", "delay_us": 4.0, "change_batch": None},
                  **kw).build()


def one(args):
    name, de1, seed, work = args
    d = design_for(name, seed)
    tau = hidden_change_batch(d)
    traj = make_trajectory(6, len(d.pairs), d.T, f"inject:{de1}:{tau}", np.random.default_rng(seed + 5))
    rd = Path(work) / f"{name}_{de1}_{seed}"
    run_session(d, AerDriftBackend(traj, d.pairs, seed=seed), rd, resume=False, verbose=False)
    des, recs = load_records(rd)
    cfg = json.loads((Path(__file__).resolve().parents[1] / "configs/iqm_free_tier.json").read_text())
    df, det = evaluate_session(des, recs, cfg=cfg, truth_fn=lambda t: true_matrices(traj, t, d.pairs),
                               R=100, seed=seed)
    prod = df[df.kind == "product"]
    pb = prod.groupby(["t", "policy"]).abs_err.mean().unstack()
    post = pb[pb.index >= tau]
    pre = pb[pb.index < tau]
    s = det[det.policy == "sentinel"]
    alarms = s.t[s.alarm.astype(bool)].tolist()
    row = {"design": name, "de1": de1, "seed": seed, "tau": tau, "k_post": len(post),
           "false_alarm": any(a < tau for a in alarms),
           "delay": (min(a for a in alarms if a >= tau) - tau) if any(a >= tau for a in alarms) else np.nan,
           "cov_sentinel": prod[prod.policy == "sentinel"].covered.mean(),
           "cov_static": prod[prod.policy == "static"].covered.mean()}
    for pol in pb.columns:
        row[f"post_{pol}"] = post[pol].mean()
        row[f"pre_{pol}"] = pre[pol].mean()
    diffs = {}
    for b in BASELINES:
        if b in post:
            dd = (post[b] - post["sentinel"]).values
            diffs[b] = dd.tolist()
            row[f"p_{b}"] = exact_signflip_p(dd)
    row["diffs"] = json.dumps(diffs)
    return row


def summarize(df, draws=200, B=2000):
    rng = np.random.default_rng(0)
    summ = []
    for (n, de), g in df.groupby(["design", "de1"]):
        d = design_for(n, 0)
        r = {"design": n, "de1": de, "shots": d.shot_budget()["total_shots"], "jobs": d.T + 1,
             "credits_job_overhead": round(estimate_credits(d), 1),
             "credits_circuit_overhead": round(estimate_credits(
                 d, {"s_per_job": 0.0, "s_per_circuit": 0.08}), 1),
             "post_static": g.post_static.mean(), "post_sentinel": g.post_sentinel.mean(),
             "post_oracle": g.post_oracle.mean() if "post_oracle" in g else np.nan,
             "pre_static": g.pre_static.mean(), "pre_sentinel": g.pre_sentinel.mean(),
             "cov_sentinel": g.cov_sentinel.mean(), "cov_static": g.cov_static.mean(),
             "post_sentinel_pair": g.post_sentinel_pair.mean() if "post_sentinel_pair" in g else np.nan,
             "P_detect_le1": float(np.mean(g.delay <= 1)), "P_false_alarm": g.false_alarm.mean(),
             "power_1session_static": float(np.mean(g.p_static < 0.05))}
        # pooled power: random groups of 3 sessions
        dl = [json.loads(x)["static"] for x in g.diffs]
        hits2 = hits3 = 0
        for _ in range(draws):
            i2 = rng.choice(len(dl), 2, replace=False)
            i3 = rng.choice(len(dl), 3, replace=False)
            hits2 += pooled_signflip_p([dl[i] for i in i2], rng, B) < 0.05
            hits3 += pooled_signflip_p([dl[i] for i in i3], rng, B) < 0.05
        r["power_2sessions_static"] = hits2 / draws
        r["power_3sessions_static"] = hits3 / draws
        for b in ("window3", "forget0.8"):
            dlb = [json.loads(x).get(b, []) for x in g.diffs]
            hits = 0
            for _ in range(draws):
                i3 = rng.choice(len(dlb), 3, replace=False)
                hits += pooled_signflip_p([dlb[i] for i in i3], rng, B) < 0.05
            r[f"power_3sessions_{b}"] = hits / draws
        summ.append(r)
    return pd.DataFrame(summ)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results/power")
    ap.add_argument("--seeds", type=int, default=30)
    ap.add_argument("--procs", type=int, default=2)
    ap.add_argument("--designs", nargs="*", default=list(DESIGNS))
    ap.add_argument("--summarize-only", action="store_true", help="rebuild the summary from power_sessions.csv")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if a.summarize_only:
        df = pd.read_csv(out / "power_sessions.csv")
    else:
        tasks = [(n, de, s, str(out / "runs")) for n in a.designs for de in STRENGTHS for s in range(a.seeds)]
        with Pool(a.procs) as pool:
            rows = pool.map(one, tasks)
        df = pd.DataFrame(rows)
        df.to_csv(out / "power_sessions.csv", index=False)

    S = summarize(df)
    S.to_csv(out / "power_summary.csv", index=False)
    pd.set_option("display.width", 250)
    print(S.round(4).to_string())


if __name__ == "__main__":
    main()
