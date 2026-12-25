"""Component table of the article: every controller on the sixteen confirmatory sessions, per-batch and
session-averaged error (post hoc). Uses the change-point oracle of scripts/oracle_baselines.py.

    python scripts/component_table.py
Output: results/review/components.csv
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
import oracle_baselines as ob  # noqa: E402
import review_replays as rr  # noqa: E402
from sentinel_rem.acquisition import load_records  # noqa: E402

rows = []
for r in rr.CONF:
    d, recs = load_records(ROOT / "runs" / r); ob.TAU["now"] = rr.tau_of(r)
    c = {"policy": {"extra_baselines": {**rr.VAR, "forgets": [0.3], "window_alarm": [3]}}}
    df, _ = ob.ev.evaluate_session(d, recs, cfg=c, R=2, seed=0)
    rows += [{"run": r, "policy": p, **m} for p, m in rr.metrics(df, rr.tau_of(r)).items()]
s = pd.DataFrame(rows); s.to_csv(rr.OUT / "components.csv", index=False)
print(s.groupby("policy")[["batch", "session_avg"]].mean().round(4).sort_values("batch").to_string())
