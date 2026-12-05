"""Pool several analysed hardware sessions (the paper's main hardware result).

    python scripts/pool_sessions.py --runs runs/emerald_s1 runs/emerald_s2 runs/emerald_s3

Each run must already have been analysed with analyze_run.py. Reports each session
separately and a pooled one-sided sign-flip test over all post-change batches
(each batch keeps its own sign flip), Holm-adjusted across baselines.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.stats import holm, pooled_signflip_p  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--kind", default="product")
    ap.add_argument("--out", default="results/hardware_pooled")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    per, diffs, dets = [], {}, []
    for r in a.runs:
        r = Path(r)
        pb = pd.read_csv(r / "analysis" / f"per_batch_{a.kind}.csv", index_col=0)
        tau = json.loads((r / "injection_sealed.json").read_text())["change_batch"]
        post = pb[pb.index >= tau]
        summ = json.loads((r / "analysis" / "summary.json").read_text())
        dets.append({"run": r.name, **summ["detector"]})
        for b in post.columns:
            if b == "sentinel":
                continue
            d = (post[b] - post["sentinel"]).values
            diffs.setdefault(b, []).append(d)
            per.append({"run": r.name, "baseline": b, "k_post": len(d), "mean_diff": d.mean()})
    rows = []
    rng = np.random.default_rng(0)
    for b, ds in diffs.items():
        x = np.concatenate(ds)
        rows.append({"baseline": b, "sessions": len(ds), "k_post_total": len(x), "mean_diff": x.mean(),
                     "p_pooled_one_sided": pooled_signflip_p(ds, rng)})
    pooled = pd.DataFrame(rows)
    pooled["role"] = np.where(pooled.baseline == "static", "primary", "secondary")
    sec = pooled.role == "secondary"
    pooled["p_adjusted"] = pooled.p_pooled_one_sided
    pooled.loc[sec, "p_adjusted"] = holm(pooled.loc[sec, "p_pooled_one_sided"].values)
    pd.DataFrame(per).to_csv(out / "per_session.csv", index=False)
    pooled.to_csv(out / "pooled.csv", index=False)
    pd.DataFrame(dets).to_csv(out / "detector.csv", index=False)
    print(pd.DataFrame(per).round(5).to_string())
    print(pooled.round(5).to_string())
    print(pd.DataFrame(dets).to_string())


if __name__ == "__main__":
    main()
