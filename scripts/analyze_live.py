"""Analyse a live session (E3): natural drift, provider recalibrations, alarms, accuracy over time.

    python scripts/analyze_live.py --run runs/garnet_live1 --config configs/e3_live1.json

Writes <run>/analysis_live/: timeline.csv (per batch: wall time, sentinel P(1|0) and
P(0|1) per qubit, provider readout error and T1, calibration-set id, alarm statistic,
mitigated error for static / SENTINEL / window+alarm / window 3), summary.json, and
fig_live.pdf. Pre-specified questions (docs/PLAN_E1_E2_E3.md): false alarms per hour
without injected drift; alarms within one batch of a provider recalibration; whether
static error grows with time since calibration and SENTINEL's does not.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.evaluate import evaluate_session  # noqa: E402
from sentinel_rem.model import stats_from_counts  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--R", type=int, default=400)
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    cfg["policy"]["extra_baselines"] = {"window_alarm": [3]}
    cfg["policy"]["exact_arm"] = True   # the certified arm is in the default policies
    run = Path(a.run)
    out = run / "analysis_live"
    out.mkdir(exist_ok=True)
    d, recs = load_records(run)
    S = np.array(d["sentinels"], dtype=np.int8)
    pairs = [tuple(p) for p in d["pairs"]]
    ns = len(S)
    df, det = evaluate_session(d, recs, cfg=cfg, R=a.R, seed=0)
    err = df[df.kind == "product"].groupby(["t", "policy"]).abs_err.mean().unstack()
    rows = []
    t_start = recs[0]["time_start"]
    for r in recs[1:]:
        st = stats_from_counts({k: r["counts"][f"sent:{k}"] for k in range(ns)}, S, pairs, d["n"]).local
        e1 = st[:, 1, 0] / st[:, 1].sum(-1)
        e0 = st[:, 0, 1] / st[:, 0].sum(-1)
        prov = (r.get("meta") or {}).get("provider") or {}
        jobs = (r.get("meta") or {}).get("jobs") or []
        cal = next((j.get("calibration_set_id") for j in jobs if isinstance(j, dict) and j.get("calibration_set_id")), None)
        row = {"t": r["t"], "hours": (r["time_start"] - t_start) / 3600,
               "turnaround_s": r["time_end"] - r["time_start"], "calibration_set_id": cal,
               "e1_mean": e1.mean(), "e0_mean": e0.mean()}
        for q in range(d["n"]):
            row[f"e1_q{q}"], row[f"e0_q{q}"] = e1[q], e0[q]
        pv = [v for v in prov.values() if isinstance(v, dict)]
        if pv:
            row["provider_readout_err_mean"] = np.nanmean([v["readout_err"] or np.nan for v in pv])
            row["provider_t1_min_us"] = np.nanmin([v["t1_us"] or np.nan for v in pv])
        rows.append(row)
    tl = pd.DataFrame(rows).set_index("t")
    for pol in ("static", "sentinel", "window3_alarm", "window3", "unmitigated"):
        if pol in err:
            tl[f"err_{pol}"] = err[pol]
    for pol in ("sentinel", "sentinel_exact", "sentinel_certified"):
        dd = det[det.policy == pol].set_index("t")
        tl[f"alarm_{pol}"] = dd.alarm.astype(bool)
        tl[f"logR_{pol}"] = dd.max_logR
    tl.to_csv(out / "timeline.csv")

    hours = float(tl.hours.max()) if len(tl) else 0.0
    cal_changes = [int(t) for t, (a_, b_) in zip(tl.index[1:], zip(tl.calibration_set_id[:-1], tl.calibration_set_id[1:]))
                   if a_ and b_ and a_ != b_]
    alarms = {p: [int(t) for t in tl.index[tl[f"alarm_{p}"]]] for p in ("sentinel", "sentinel_exact", "sentinel_certified")}
    near = {p: [t for t in v if any(abs(t - c) <= 1 for c in cal_changes)] for p, v in alarms.items()}
    trend = {}
    for pol in ("static", "sentinel"):
        if f"err_{pol}" in tl:
            sl = stats.linregress(tl.hours, tl[f"err_{pol}"])
            trend[pol] = {"slope_per_hour": sl.slope, "p": sl.pvalue}
    diff = (tl.err_static - tl.err_sentinel).values
    # operational timing from the online log: when each batch's sentinels were measured,
    # when the controller had acted on them, and whether the next batch was submitted after that
    timing = {}
    lp = run / "live_log.jsonl"
    if lp.exists():
        lg = [json.loads(x) for x in lp.read_text().splitlines() if x.strip()]
        lg.sort(key=lambda z: z["t"])
        act = [g["returned"] + (g.get("controller_ms", 0) + g.get("mitigation_ms", 0)) / 1000 for g in lg]
        nxt = [lg[i + 1]["submitted"] - act[i] for i in range(len(lg) - 1)]
        timing = {"turnaround_s": [float(np.median([g["turnaround_s"] for g in lg])),
                                   float(np.max([g["turnaround_s"] for g in lg]))],
                  "controller_ms_median": float(np.median([g.get("controller_ms", np.nan) for g in lg])),
                  "mitigation_ms_median": float(np.median([g.get("mitigation_ms", np.nan) for g in lg])),
                  "return_to_action_s_max": float(np.max([a_ - g["returned"] for a_, g in zip(act, lg)])),
                  "action_to_next_submit_s_min": float(np.min(nxt)) if nxt else None,
                  "next_batch_used_updated_calibration": bool(all(x > 0 for x in nxt)),
                  "certified_alarms_online": [g["t"] for g in lg if g.get("certified_alarm")],
                  "plugin_alarms_online": [g["t"] for g in lg if g.get("alarm")]}
    summary = {"timing": timing, "batches": len(tl), "hours": hours, "turnaround_s_median": float(tl.turnaround_s.median()),
               "provider_recalibrations_at_batches": cal_changes, "alarms": alarms,
               "alarms_within_one_batch_of_recalibration": near,
               "alarms_not_near_recalibration_per_hour": {p: (len(v) - len(near[p])) / max(hours, 1e-9)
                                                          for p, v in alarms.items()},
               "e1_range": [float(tl.e1_mean.min()), float(tl.e1_mean.max())],
               "error_trend_vs_hours": trend,
               "mean_error": {p: float(tl[f"err_{p}"].mean()) for p in ("static", "sentinel", "window3_alarm", "window3")
                              if f"err_{p}" in tl},
               "static_minus_sentinel_mean": float(diff.mean()), "batches_sentinel_better": int((diff > 0).sum())}
    (out / "summary.json").write_text(json.dumps(summary, indent=1, default=float))
    print(json.dumps(summary, indent=1, default=float))

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(3, 1, figsize=(7.16, 5.2), sharex=True, constrained_layout=True)
    ax[0].plot(tl.hours, tl.e1_mean, "o-", ms=3, label="sentinel $P(0|1)$")
    ax[0].plot(tl.hours, tl.e0_mean, "s-", ms=3, label="sentinel $P(1|0)$")
    if "provider_readout_err_mean" in tl:
        ax[0].plot(tl.hours, tl.provider_readout_err_mean, "k--", lw=1, label="provider readout error")
    ax[0].legend(frameon=False, fontsize=7)
    ax[0].set_ylabel("rate")
    for pol, c in (("static", "#c0392b"), ("sentinel", "#1f4e9c"), ("window3_alarm", "0.5")):
        if f"err_{pol}" in tl:
            ax[1].plot(tl.hours, tl[f"err_{pol}"], "o-", ms=3, color=c, label=pol)
    ax[1].legend(frameon=False, fontsize=7)
    ax[1].set_ylabel("mean |error|")
    ax[2].plot(tl.hours, tl.logR_sentinel, "o-", ms=3, label="SR detector")
    ax[2].axhline(det[det.policy == "sentinel"].log_threshold.iloc[0], color="#c0392b", ls="--", lw=1)
    for c in cal_changes:
        for x in ax:
            x.axvline(tl.hours.loc[c], color="0.7", lw=0.8, ls=":")
    ax[2].set_ylabel("$\\log R$")
    ax[2].set_xlabel("hours since start")
    fig.savefig(out / "fig_live.pdf")


if __name__ == "__main__":
    main()
