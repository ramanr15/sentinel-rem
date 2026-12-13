"""The strongest conventional alternative, replayed on the 16 prospective hardware sessions (post hoc).

Review request: compare SENTINEL with interleaved calibration + a conventional sequential change
detector + a fixed recalibration window, under the same calibration-shot budget and the same
readout inversion. The frozen package already has that policy (WindowAlarm: the plug-in
Shiryaev-Roberts detector, empirically calibrated, restarting a sliding window of W batches).
We replay it for every W in 1..8 on the raw counts of the 16 sessions, beside plain windows,
fixed forgetting, periodic recalibration, static calibration and the certified configuration.
Every policy sees the same sentinel counts and uses the same block inversion.

The hindsight-best W is reported, but it is chosen after seeing the data, so it is an
optimistic bound for the conventional design, not a fair competitor.

    python scripts/strong_baseline_replay.py
Output: results/strong_baseline/{per_session.csv, summary.json}
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.evaluate import evaluate_session  # noqa: E402
from sentinel_rem.stats import exact_signflip_p  # noqa: E402

RUNS = [f"garnet_e1_s{k:02d}" for k in range(9, 17)] + [f"emerald_em_s{k:02d}" for k in range(1, 9)]
WS = [1, 2, 3, 4, 6, 8]


def main():
    cfg = json.loads((ROOT / "configs" / "e1_s09.json").read_text())
    cfg["policy"]["extra_baselines"] = {"windows": WS, "window_alarm": WS, "forgets": [0.5, 0.8, 0.9]}
    rows = []
    for r in RUNS:
        run = ROOT / "runs" / r
        design, recs = load_records(run)
        df, _ = evaluate_session(design, recs, cfg=cfg, R=200, seed=0)
        tau = json.loads((run / "injection_sealed.json").read_text())["change_batch"]
        post = df[df.t >= tau]
        for (kind, pol), g in post[post.kind.isin(["product", "bell"])].groupby(["kind", "policy"]):
            rows.append({"run": r, "kind": kind, "policy": pol,
                         "err": float(g.groupby("t").abs_err.mean().mean()), "cov": float(g.covered.mean())})
        print(r, flush=True)
    s = pd.DataFrame(rows)
    out = ROOT / "results" / "strong_baseline"
    out.mkdir(parents=True, exist_ok=True)
    s.to_csv(out / "per_session.csv", index=False)
    res = {}
    for kind in ("product", "bell"):
        k = s[s.kind == kind].pivot(index="run", columns="policy", values="err")
        c = s[s.kind == kind].pivot(index="run", columns="policy", values="cov")
        cert = k["sentinel_certified"]
        tab = {}
        for pol in k.columns:
            d = (k[pol] - cert).values            # positive: certified better
            tab[pol] = {"mean_err": round(float(k[pol].mean()), 4), "coverage": round(float(c[pol].mean()), 3),
                        "certified_better_in": int((d > 0).sum()), "mean_diff_vs_certified": round(float(d.mean()), 5),
                        "two_sided_signflip_p": round(float(min(1.0, 2 * min(exact_signflip_p(d), exact_signflip_p(-d)))), 4)}
        wa = {p: v for p, v in tab.items() if p.endswith("_alarm")}
        best = min(wa, key=lambda p: wa[p]["mean_err"]) if wa else None
        res[kind] = {"policies": dict(sorted(tab.items(), key=lambda kv: kv[1]["mean_err"])),
                     "best_window_alarm_in_hindsight": best}
    (out / "summary.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: {"best_window_alarm": v["best_window_alarm_in_hindsight"],
                          "top": list(v["policies"].items())[:6]} for k, v in res.items()}, indent=1))


if __name__ == "__main__":
    main()
