"""E7 deeper workloads: where readout mitigation stops mattering (docs/PLAN_E7.md).

    python scripts/analyze_e7.py --runs runs/garnet_e7_s01 runs/garnet_e7_s02 runs/garnet_e7_s03 \
        --configs configs/e7_s01.json configs/e7_s02.json configs/e7_s03.json

Not part of the frozen plan. Run it once, after all three sessions are collected. It opens
each session's sealed change batch only after every policy has been evaluated.

Workload classes, in order of two-qubit gate count: product (0 CZ), Bell (2), GHZ (5),
mirror depth 2, mirror depth 4. For each class and session it reports the mean absolute
error of the unmitigated estimate, the static and sentinel mitigated estimates, the
readout share (unmitigated - sentinel) / unmitigated, the residual error after
mitigation, the coverage of the readout-only intervals, and the post-change gain of
sentinel over static. The pre-specified questions are in docs/PLAN_E7.md.

Outputs in results/e7: per_session.csv, pooled.csv, summary.json, fig_e7.pdf.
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

ORDER = ["product", "bell", "ghz", "mirror2", "mirror4"]
LABEL = {"product": "Product", "bell": "Bell", "ghz": "GHZ", "mirror2": "Mirror\nd=2", "mirror4": "Mirror\nd=4"}
POLICIES = ["unmitigated", "static", "sentinel", "sentinel_certified"]


def workload_class(row):
    if row.kind == "mirror":
        return "mirror" + row.workload.split(":")[1]
    return row.kind


def circuit_counts(recs):
    """Two-qubit gate count and depth per workload class, from the transpiled circuits."""
    circ = {}
    for r in recs[1:2]:
        circ = r["meta"].get("circuits", {})
    out = {}
    for lab, c in circ.items():
        if lab.startswith("sent"):
            continue
        cls = "product" if lab.startswith("prod") else ("mirror" + lab.split(":")[1] if lab.startswith("mirror")
                                                        else lab)
        out.setdefault(cls, {"twoq": c.get("twoq"), "depth": c.get("depth")})
    return out


def session_table(run: Path, cfg_path: Path, R: int):
    cfg = json.loads(cfg_path.read_text())
    design, recs = load_records(run)
    obs = run / "analysis" / "observables.csv"
    if obs.exists():
        df = pd.read_csv(obs)
    else:
        df, _ = evaluate_session(design, recs, cfg=cfg, R=R, seed=0)
    # opened only now, after every policy has been evaluated
    tau = json.loads((run / "injection_sealed.json").read_text()).get("change_batch")
    df = df[df.policy.isin(POLICIES)].copy()
    df["cls"] = df.apply(workload_class, axis=1)
    counts = circuit_counts(recs)
    rows = []
    for cls in ORDER:
        sub = df[df.cls == cls]
        if sub.empty:
            continue
        pb = sub.groupby(["t", "policy"]).abs_err.mean().unstack()
        pre, post = pb[pb.index < tau], pb[pb.index >= tau]
        row = {"session": run.name, "workload": cls, "change_batch": tau,
               "twoq": counts.get(cls, {}).get("twoq"), "depth": counts.get(cls, {}).get("depth")}
        for p in POLICIES:
            row[f"err_{p}"] = float(pb[p].mean())
            row[f"pre_{p}"] = float(pre[p].mean())
            row[f"post_{p}"] = float(post[p].mean())
        row["readout_correction"] = row["err_unmitigated"] - row["err_sentinel"]
        row["readout_share"] = row["readout_correction"] / row["err_unmitigated"]
        row["residual"] = row["err_sentinel"]
        row["post_gain_vs_static"] = row["post_static"] - row["post_sentinel"]
        row["coverage_sentinel"] = float(sub[sub.policy == "sentinel"].covered.mean())
        rows.append(row)
    return pd.DataFrame(rows)


def make_figure(per, pooled, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    col = {"unmitigated": "#8c8c8c", "static": "#2a78b5", "sentinel": "#d1612a",
           "readout_correction": "#2a78b5", "residual": "#d1612a"}
    x = np.arange(len(pooled))
    ticks = [f"{LABEL[w]}\n{int(c)} CZ" if pd.notna(c) else LABEL[w] for w, c in zip(pooled.workload, pooled.twoq)]
    sess = [g.set_index("workload").reindex(pooled.workload) for _, g in per.groupby("session")]
    fig, ax = plt.subplots(1, 3, figsize=(7.2, 2.6))

    def series(a, key, name, dx=0.0):
        a.plot(x + dx, pooled[key], "o-", color=col[name], lw=1.5, ms=4.5, label=name.replace("_", " ").capitalize())
        for g in sess:
            a.plot(x + dx, g[key], ".", color=col[name], alpha=0.35, ms=4)

    for k, p in enumerate(["unmitigated", "static", "sentinel"]):
        series(ax[0], f"err_{p}", p, (k - 1) * 0.1)
    ax[0].set_ylabel("Mean absolute error", fontsize=8)
    series(ax[1], "readout_correction", "readout_correction")
    series(ax[1], "residual", "residual")
    ax[1].set_ylabel("Error (absolute)", fontsize=8)
    ax[2].plot(x, pooled.coverage_sentinel, "o-", color=col["sentinel"], lw=1.5, ms=4.5, label="Sentinel")
    for g in sess:
        ax[2].plot(x, g.coverage_sentinel, ".", color=col["sentinel"], alpha=0.35, ms=4)
    ax[2].axhline(0.95, color="#bbbbbb", lw=0.8, ls="--")
    ax[2].set_ylim(0, 1.02)
    ax[2].set_ylabel("Interval coverage", fontsize=8)
    for a, t in zip(ax, ["(a)", "(b)", "(c)"]):
        a.set_xticks(x, ticks, fontsize=6)
        a.tick_params(axis="y", labelsize=7)
        a.spines[["top", "right"]].set_visible(False)
        a.legend(frameon=False, fontsize=6)
        a.set_title(t, fontsize=8, loc="left")
    fig.tight_layout()
    fig.savefig(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--configs", nargs="+", required=True)
    ap.add_argument("--R", type=int, default=400)
    ap.add_argument("--out", default="results/e7")
    a = ap.parse_args()
    if len(a.runs) != len(a.configs):
        sys.exit("give one config per run, in the same order")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    per = pd.concat([session_table(Path(r), Path(c), a.R) for r, c in zip(a.runs, a.configs)],
                    ignore_index=True)
    per.to_csv(out / "per_session.csv", index=False)

    num = [c for c in per.columns if c not in ("session", "workload")]
    pooled = per.groupby("workload", sort=False)[num].mean().reindex(
        [w for w in ORDER if w in set(per.workload)]).reset_index()
    pooled["readout_correction"] = pooled.err_unmitigated - pooled.err_sentinel
    pooled["readout_share"] = pooled.readout_correction / pooled.err_unmitigated
    pooled.to_csv(out / "pooled.csv", index=False)

    # Pre-specified checks (docs/PLAN_E7.md)
    pi = pooled.set_index("workload")
    q1 = {}
    for s, g in per.groupby("session"):
        g = g.set_index("workload")
        if {"mirror2", "mirror4"} <= set(g.index):
            q1[s] = {"share_falls_d2_to_d4": bool(g.readout_share["mirror4"] < g.readout_share["mirror2"]),
                     "residual_grows_d2_to_d4": bool(g.residual["mirror4"] > g.residual["mirror2"]),
                     "correction_d2": round(float(g.readout_correction["mirror2"]), 4),
                     "correction_d4": round(float(g.readout_correction["mirror4"]), 4)}
    summary = {
        "sessions": sorted(per.session.unique().tolist()),
        "change_batches": per.groupby("session").change_batch.first().to_dict(),
        "Q1_mirror_depth": {
            "pooled": {"readout_share": {w: round(float(pi.readout_share[w]), 4) for w in ("mirror2", "mirror4")
                                         if w in pi.index},
                       "residual": {w: round(float(pi.residual[w]), 4) for w in ("mirror2", "mirror4")
                                    if w in pi.index},
                       "readout_correction": {w: round(float(pi.readout_correction[w]), 4)
                                              for w in ("mirror2", "mirror4") if w in pi.index}},
            "each_session": q1,
            "holds_in_all_sessions": bool(q1) and all(v["share_falls_d2_to_d4"] and v["residual_grows_d2_to_d4"]
                                                       for v in q1.values())},
        "Q2_coverage_sentinel": {w: {"pooled": round(float(pi.coverage_sentinel[w]), 3),
                                     "below_0.90": bool(pi.coverage_sentinel[w] < 0.90)} for w in pi.index},
        "Q3_post_change_gain_sentinel_vs_static": {
            w: {"pooled": round(float(pi.post_gain_vs_static[w]), 4),
                "relative_to_residual": round(float(pi.post_gain_vs_static[w] / pi.post_sentinel[w]), 3),
                "sessions_positive": int((per[per.workload == w].post_gain_vs_static > 0).sum()),
                "sessions": int((per.workload == w).sum())}
            for w in pi.index},
        "descriptive_all_workloads": {w: {"twoq": pi.twoq[w], "unmitigated": round(float(pi.err_unmitigated[w]), 4),
                                          "sentinel": round(float(pi.err_sentinel[w]), 4),
                                          "readout_correction": round(float(pi.readout_correction[w]), 4),
                                          "readout_share": round(float(pi.readout_share[w]), 4)}
                                      for w in pi.index},
        "note": "Three sessions: descriptive. Smallest possible two-sided sign-flip p over sessions is 1/4.",
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1, default=float))
    make_figure(per, pooled, out / "fig_e7.pdf")
    cols = ["workload", "twoq", "err_unmitigated", "err_static", "err_sentinel", "readout_correction", "readout_share",
            "post_gain_vs_static", "coverage_sentinel"]
    print(pooled[cols].round(4).to_string(index=False))
    print(json.dumps(summary, indent=1, default=float))


if __name__ == "__main__":
    main()
