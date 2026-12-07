"""Frozen analysis for the prospective certified replication (docs/PLAN_CERTIFIED.md).

For each session: post-change mean |error| of the 13 product-probe observables (and Bell
pairs) for static calibration, the certified configuration (primary) and the pre-registered
plug-in SENTINEL (secondary); first alarm of each detector and whether it came before the
hidden change; post-change coverage. Then the tests fixed in the plan:

  P1  one-sided exact sign-flip test, static minus certified, over all sessions given;
      and the same within each device (descriptive) and for the plug-in controller.
  P2  sessions with an alarm before the change, with a Clopper-Pearson interval.
  P3  detection delay (first alarm at or after the change, minus the change batch).
  P4  pooled post-change coverage per workload, bootstrap over post-change batches.

    python scripts/analyze_certified.py --runs runs/garnet_e1_s09 ... runs/emerald_em_s05 \
        --config configs/e1_s09.json --out results/certified_prospective
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import beta

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.evaluate import evaluate_session  # noqa: E402
from sentinel_rem.stats import exact_signflip_p  # noqa: E402

PRIMARY, SECONDARY = "sentinel_certified", "sentinel"


def clopper(k, n):
    lo = 0.0 if k == 0 else beta.ppf(0.025, k, n - k + 1)
    hi = 1.0 if k == n else beta.ppf(0.975, k + 1, n - k)
    return lo, hi


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    cfg["policy"]["only_policies"] = ["static", SECONDARY, PRIMARY]
    rng = np.random.default_rng(0)
    sess, cov_rows = [], []
    for r in a.runs:
        run = Path(r)
        design, recs = load_records(run)
        tau = json.loads((run / "injection_sealed.json").read_text())["change_batch"]
        df, det = evaluate_session(design, recs, cfg=cfg, R=400, seed=0)
        post = df[df.t >= tau]
        row = {"run": run.name, "device": run.name.split("_")[0], "tau": tau}
        for kind in ("product", "bell"):
            for pol in ("static", SECONDARY, PRIMARY):
                g = post[(post.kind == kind) & (post.policy == pol)]
                row[f"{kind}_{pol}"] = g.groupby("t").abs_err.mean().mean()
                row[f"{kind}_{pol}_cov"] = g.covered.mean()
                cov_rows.append(g.assign(run=run.name)[["run", "t", "kind", "policy", "covered"]])
        for pol in (SECONDARY, PRIMARY):
            al = det[(det.policy == pol) & (det.alarm == True)].t.tolist()  # noqa: E712
            row[f"alarms_{pol}"] = al
            row[f"early_{pol}"] = any(t < tau for t in al)
            after = [t for t in al if t >= tau]
            row[f"delay_{pol}"] = (after[0] - tau) if after else np.nan
        sess.append(row)
        print(run.name, flush=True)
    s = pd.DataFrame(sess)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    s.to_csv(out / "sessions.csv", index=False)
    res = {}
    for pol in (PRIMARY, SECONDARY):
        for kind in ("product", "bell"):
            d = (s[f"{kind}_static"] - s[f"{kind}_{pol}"]).values
            res[f"P1 {kind} {pol}"] = {"wins": int((d > 0).sum()), "n": len(d), "p": exact_signflip_p(d),
                                      "by_device": {dev: {"wins": int((g[f"{kind}_static"] > g[f"{kind}_{pol}"]).sum()),
                                                          "n": len(g)} for dev, g in s.groupby("device")}}
        k = int(s[f"early_{pol}"].sum())
        res[f"P2 {pol}"] = {"sessions_with_early_alarm": k, "n": len(s), "ci95": clopper(k, len(s))}
        res[f"P3 {pol}"] = {"mean_delay": float(s[f"delay_{pol}"].mean()),
                            "missed": int(s[f"delay_{pol}"].isna().sum())}
    cov = pd.concat(cov_rows)
    for (kind, pol), g in cov.groupby(["kind", "policy"]):
        cl = g.groupby(["run", "t"]).covered.agg(["sum", "count"]).reset_index()
        bs = []
        for _ in range(4000):
            b = cl.iloc[rng.integers(len(cl), size=len(cl))]
            bs.append(b["sum"].sum() / b["count"].sum())
        res[f"P4 {kind} {pol}"] = {"coverage": float(cl["sum"].sum() / cl["count"].sum()),
                                   "ci95": [float(x) for x in np.percentile(bs, [2.5, 97.5])],
                                   "intervals": int(cl["count"].sum())}
    (out / "tests.json").write_text(json.dumps(res, indent=1, default=float))
    print(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main()
