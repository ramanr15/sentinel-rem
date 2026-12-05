"""Replay recorded sessions with the exact (plug-in-free) change detector.

No new hardware shots: the controller with ExactChangeDetector is run on the
same records as every other policy (cfg policy.exact_arm = true).

    python scripts/replay_exact_detector.py --runs runs/garnet_s1 ... --config configs/iqm_free_tier.json --out results/exact_replay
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
from sentinel_rem.stats import exact_signflip_p  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--R", type=int, default=400)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    cfg.setdefault("policy", {})["exact_arm"] = True
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows, per = [], []
    for r in a.runs:
        run = Path(r)
        design, recs = load_records(run)
        sealed = run / "injection_sealed.json"
        tau = None
        if sealed.exists():
            d = json.loads(sealed.read_text())
            tau = int(d.get("change_batch", d.get("tau")))
        df, det = evaluate_session(design, recs, cfg=cfg, R=a.R, seed=0)
        for pol in ("sentinel", "sentinel_exact"):
            dd = det[det.policy == pol]
            rows.append({"run": run.name, "policy": pol, "tau": tau,
                         "alarms": dd.t[dd.alarm.astype(bool)].tolist(),
                         "max_pre_stat": float(dd[dd.t < tau].max_logR.max()) if tau is not None else float(dd.max_logR.max()),
                         "threshold": float(dd.log_threshold.iloc[0])})
        for kind in ("product", "bell"):
            pb = df[df.kind == kind].groupby(["t", "policy"]).abs_err.mean().unstack()
            pb["run"], pb["kind"], pb["tau"] = run.name, kind, (np.nan if tau is None else tau)
            per.append(pb.reset_index())
    det_df = pd.DataFrame(rows)
    per_df = pd.concat(per)
    per_df["tau"] = per_df["tau"].astype(float)
    det_df.to_csv(out / "detector.csv", index=False)
    per_df.to_csv(out / "per_batch.csv", index=False)
    print(det_df.to_string())
    for kind in ("product", "bell"):
        g = per_df[(per_df.kind == kind) & per_df.tau.notna() & (per_df.t >= per_df.tau)]
        if len(g):
            d1 = (g.static - g.sentinel_exact).values
            d2 = (g.sentinel_exact - g.sentinel).values
            print(kind, "post k=", len(g), "static", round(g.static.mean(), 4), "sentinel", round(g.sentinel.mean(), 4),
                  "sentinel_exact", round(g.sentinel_exact.mean(), 4),
                  "p(static>exact)", exact_signflip_p(d1), "mean exact-sr", round(d2.mean(), 5))
        nul = per_df[(per_df.kind == kind) & per_df.tau.isna()]
        if len(nul):
            print(kind, "null session all batches: static", round(nul.static.mean(), 5), "sentinel",
                  round(nul.sentinel.mean(), 5), "exact", round(nul.sentinel_exact.mean(), 5))


if __name__ == "__main__":
    main()
