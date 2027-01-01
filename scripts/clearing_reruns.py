"""Clearing the bank on an alarm in the second period with its four reruns (post hoc).

The comparison "clearing" of scripts/warning_baselines.py, which is frozen and stays unchanged, on the
four Garnet sessions and the four Emerald reruns of the second period. Same rules, seeds and metrics.

    python scripts/clearing_reruns.py
Output: results/review/clearing_reruns.csv
"""
import pandas as pd

import review_replays as rr
import warning_baselines as wb

RUNS = [r + "r" if r.startswith("emerald") else r for r in rr.P2]
NAMES = {rr.POOL: "clear", "sentinel_noreset": "never", **{f"sentinel_many{k}": f"many{k}" for k in wb.MANY}}

if __name__ == "__main__":
    rows = []
    for r in RUNS:
        d, recs = wb.load_records(wb.ROOT / "runs" / r)
        df, det = wb.ev.evaluate_session(d, recs, cfg=rr.cfg("static", "sentinel_noreset", rr.POOL), R=2, seed=0)
        m = rr.metrics(df, rr.tau_of(r)); al = det[(det.policy == "sentinel_many3") & (det.alarm == True)]  # noqa: E712
        rows += [{"run": r, "rule": v, "crossed": al.crossed.tolist(), **m[k]} for k, v in NAMES.items()]
    s = pd.DataFrame(rows); s.to_csv(wb.ROOT / "results/review/clearing_reruns.csv", index=False)
    print(s.groupby("rule")[["batch", "session_avg"]].mean().round(4).to_string())
    print(s[s.rule == "clear"][["run", "crossed"]].to_string(index=False))
