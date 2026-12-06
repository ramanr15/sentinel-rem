"""Analyse one recorded session (hardware or dry run) with the pre-registered plan.

    python scripts/analyze_run.py --run runs/emerald_s1 --config configs/iqm_emerald_main.json

Outputs (in <run>/analysis): per-observable table, per-batch errors, paired
comparisons with block bootstrap + Holm, detector trace, coverage, circuit table,
and figures. The sealed change batch is opened only here, after all policies have run.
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
from sentinel_rem.evaluate import evaluate_session  # noqa: E402
from sentinel_rem.plots import coverage_plot, detector_trace, error_timeline  # noqa: E402
from sentinel_rem.stats import compare_hardware, exact_signflip_p, holm  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--R", type=int, default=400)
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    run = Path(a.run)
    out = run / "analysis"
    out.mkdir(exist_ok=True)
    design, recs = load_records(run)
    df, det = evaluate_session(design, recs, cfg=cfg, R=a.R, seed=0)
    df.to_csv(out / "observables.csv", index=False)
    det.to_csv(out / "detector.csv", index=False)

    sealed = run / "injection_sealed.json"
    sealed_d = json.loads(sealed.read_text()) if sealed.exists() else {}
    tau = sealed_d.get("change_batch")

    frames = [(k, df[df.kind == k]) for k in ["product", "bell", "mirror", "ghz"]]
    if "qubit" in sealed_d:
        # Localized injection (S5): the pre-specified primary endpoint uses only the
        # observables whose support contains the injected qubit.
        q = int(sealed_d["qubit"])
        import ast
        touches = df.S.apply(lambda s: q in (ast.literal_eval(s) if isinstance(s, str) else tuple(s)))
        frames = [(f"{k}_affected", df[(df.kind == k) & touches]) for k in ["product", "bell"]] + frames

    summary = {}
    for kind, sub in frames:
        if sub.empty:
            continue
        per_batch = sub.groupby(["t", "policy"]).abs_err.mean().unstack()
        per_batch.to_csv(out / f"per_batch_{kind}.csv")
        cmp_all = compare_hardware(per_batch, ref="sentinel")
        cmp_all.to_csv(out / f"paired_{kind}_all.csv", index=False)
        res = {"all_batches": cmp_all.round(5).to_dict("records")}
        if tau is not None:
            post = per_batch.loc[per_batch.index >= tau]
            pre = per_batch.loc[per_batch.index < tau]
            if len(post) >= 2:
                # PRIMARY (pre-registered): exact one-sided sign-flip test on post-change
                # per-batch differences baseline - sentinel, Holm across baselines.
                prim = []
                for b in post.columns:
                    if b == "sentinel":
                        continue
                    d = (post[b] - post["sentinel"]).values
                    prim.append({"baseline": b, "k_post": len(d), "mean_diff": float(d.mean()),
                                 "p_exact_one_sided": exact_signflip_p(d)})
                prim = pd.DataFrame(prim)
                # H1 (static vs sentinel) is the single primary test at alpha = 0.05.
                # All other baselines form the secondary family, Holm-adjusted.
                prim["role"] = np.where(prim.baseline == "static", "primary", "secondary")
                sec = prim.role == "secondary"
                prim["p_adjusted"] = prim.p_exact_one_sided
                prim.loc[sec, "p_adjusted"] = holm(prim.loc[sec, "p_exact_one_sided"].values)
                prim.to_csv(out / f"primary_{kind}_post.csv", index=False)
                res["primary_post_change"] = prim.round(5).to_dict("records")
                res["post_mean_error"] = post.mean().round(5).to_dict()
                res["pre_mean_error"] = pre.mean().round(5).to_dict()
                # H2 non-inferiority before the change (margin 0.005)
                d_pre = (pre["sentinel"] - pre["static"]).values
                res["H2_pre_change_sentinel_minus_static"] = float(d_pre.mean()) if len(d_pre) else None
                # H4 coverage after the change
                sub_post = sub[sub.t >= tau]
                res["coverage_post"] = sub_post.groupby("policy").covered.mean().round(4).to_dict()
                if len(post) >= 3:
                    c = compare_hardware(post, ref="sentinel")
                    c.to_csv(out / f"paired_{kind}_post.csv", index=False)
                    res["post_change_block_bootstrap"] = c.round(5).to_dict("records")
        res["coverage"] = sub.groupby("policy").covered.mean().round(4).to_dict()
        summary[kind] = res
        error_timeline(per_batch, tau, out / f"fig_error_{kind}.pdf",
                       title=f"{design['n']}-qubit {kind} workload")
        coverage_plot(sub.groupby("policy").covered.mean(), out / f"fig_coverage_{kind}.pdf")

    d = det[det.policy == "sentinel"]
    alarms = d.t[d.alarm.astype(bool)].tolist()
    summary["detector"] = {"alarms": alarms, "change_batch": tau, "sealed": sealed_d,
                           "false_alarms": [x for x in alarms if tau is None or x < tau],
                           "delay": (min([x for x in alarms if x >= tau]) - tau)
                           if tau is not None and any(x >= tau for x in alarms) else None}
    detector_trace(det, tau, out / "fig_detector.pdf")

    circ = {}
    for r in recs[1:2]:
        circ = r["meta"].get("circuits", {})
    pd.DataFrame(circ).T.to_csv(out / "circuit_complexity.csv")
    summary["shots_total"] = int(sum(sum(c.values()) for r in recs for c in r["counts"].values()))
    (out / "summary.json").write_text(json.dumps(summary, indent=1, default=float))
    print(json.dumps(summary, indent=1, default=float))


if __name__ == "__main__":
    main()
