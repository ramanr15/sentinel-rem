"""Tuning sensitivity of the window and forgetting baselines, and window + alarm.

Replays recorded sessions with sliding windows W = 1..8, fixed forgetting
lambda in {0.5,...,0.95} and windows that restart on the same alarm SENTINEL uses.
Reports post-change mean error per session and over the injected sessions.

    python scripts/baseline_sensitivity.py --runs runs/garnet_s1 runs/garnet_s2 runs/garnet_s3 --config configs/iqm_free_tier.json --out results/baseline_sensitivity
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.evaluate import evaluate_session  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--R", type=int, default=200)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    cfg["policy"]["extra_baselines"] = {"windows": [1, 2, 3, 4, 5, 6, 8],
                                        "forgets": [0.5, 0.6, 0.7, 0.8, 0.9, 0.95],
                                        "window_alarm": [2, 3, 4, 6, 8]}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for r in a.runs:
        run = Path(r)
        design, recs = load_records(run)
        tau = json.loads((run / "injection_sealed.json").read_text())["change_batch"]
        t0 = time.time()
        df, det = evaluate_session(design, recs, cfg=cfg, R=a.R, seed=0)
        for kind in ("product", "bell"):
            pb = df[(df.kind == kind) & (df.t >= tau)].groupby("policy").abs_err.mean()
            for pol, v in pb.items():
                rows.append({"run": run.name, "kind": kind, "policy": pol, "post_err": v})
        print(run.name, "evaluated in", round(time.time() - t0, 1), "s")
    d = pd.DataFrame(rows)
    d.to_csv(out / "post_change_errors.csv", index=False)
    piv = d.pivot_table(index="policy", columns=["kind", "run"], values="post_err")
    piv[("mean", "product")] = d[d.kind == "product"].groupby("policy").post_err.mean()
    piv[("mean", "bell")] = d[d.kind == "bell"].groupby("policy").post_err.mean()
    piv = piv.sort_values(("mean", "product"))
    piv.round(4).to_csv(out / "summary.csv")
    with pd.option_context("display.width", 250, "display.max_rows", 100):
        print(piv.round(4))


if __name__ == "__main__":
    main()
