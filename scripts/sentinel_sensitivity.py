"""Replay recorded sessions with SENTINEL variants: detector, reset rule, fixed share and
forgetting bank. Reports post-change error per session (product and Bell), alarm batches,
and the sign of static minus each variant.

    python scripts/sentinel_sensitivity.py --runs runs/garnet_e1_s01 ... --config configs/e1_s01.json \
        --out results/sentinel_sensitivity
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.evaluate import evaluate_session  # noqa: E402

VARIANTS = [
    ("exact_alarmbatch", {"detector": "exact"}),
    ("exact_fresh", {"detector": "exact", "reset_mode": "fresh"}),
    ("sr_fresh", {"reset_mode": "fresh"}),
    ("share0.01", {"share": 0.01}),
    ("share0.2", {"share": 0.2}),
    ("bank_1_0.7", {"lambdas": (1.0, 0.7)}),
    ("bank_1_0.9", {"lambdas": (1.0, 0.9)}),
    ("bank_wide", {"lambdas": (1.0, 0.95, 0.9, 0.8, 0.7, 0.5, 0.4, 0.2)}),
    ("bank_no1", {"lambdas": (0.9, 0.7, 0.4)}),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--R", type=int, default=100)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    cfg["policy"]["extra_baselines"] = {"window_alarm": [3],
                                        "sentinel_variants": [{"name": n, "kwargs": k} for n, k in VARIANTS]}
    cfg["policy"]["only_policies"] = ["static", "sentinel", "window3_alarm"] + [n for n, _ in VARIANTS]
    rows, alarms = [], []
    for r in a.runs:
        run = Path(r)
        design, recs = load_records(run)
        sealed = run / "injection_sealed.json"
        tau = json.loads(sealed.read_text()).get("change_batch") if sealed.exists() else None
        df, det = evaluate_session(design, recs, cfg=cfg, R=a.R, seed=0)
        t0 = tau if tau is not None else 1
        for kind in ("product", "bell"):
            pb = df[(df.kind == kind) & (df.t >= t0)].groupby("policy").abs_err.mean()
            for pol, v in pb.items():
                rows.append({"run": run.name, "tau": tau, "kind": kind, "policy": pol, "post_err": v})
        d = det if isinstance(det, pd.DataFrame) else pd.DataFrame(det)
        if "alarm" in d.columns:
            for pol, g in d[d.alarm == True].groupby("policy"):  # noqa: E712
                alarms.append({"run": run.name, "tau": tau, "policy": pol, "alarms": g.t.tolist()})
        print(run.name, flush=True)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out / "post_change_errors.csv", index=False)
    pd.DataFrame(alarms).to_csv(out / "alarms.csv", index=False)


if __name__ == "__main__":
    main()
