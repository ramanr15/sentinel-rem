"""Frozen analysis of R1-short (docs/PLAN_R1_SHORT.md). Run once, after the session.

    python scripts/analyze_r1_short.py                       # runs/rigetti_r1_short_b*
    python scripts/analyze_r1_short.py --root DIR --out DIR   # a dry run
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import beta

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import sentinel_rem.evaluate as ev  # noqa: E402
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.stats import exact_signflip_p  # noqa: E402

CERT = "sentinel_certified"
ap = argparse.ArgumentParser()
ap.add_argument("--root", default=str(ROOT / "runs"))
ap.add_argument("--out", default=str(ROOT / "results" / "rigetti_r1_short"))
a = ap.parse_args()
cfg = json.loads((ROOT / "configs" / "r1_short.json").read_text())
rows = []
for run in sorted(Path(a.root).glob("rigetti_r1_short_b*")):
    d, recs = load_records(run)
    df, det = ev.evaluate_session(d, recs, cfg=cfg, R=400, seed=0)      # before the seal is opened
    al = [int(x) for x in det[(det.policy == CERT) & (det.alarm == True)].t]  # noqa: E712
    tau = json.loads((run / "injection_sealed.json").read_text())["change_batch"]
    lo = tau if tau is not None else 1
    row = {"run": run.name, "session": run.name.split("_b")[0], "changed": tau is not None, "tau": tau, "alarms": al,
           "early": sum(x < lo for x in al) if tau is not None else len(al),
           "delay": next((x - tau for x in al if x >= tau), None) if tau is not None else None}
    for kind in ("product", "bell"):
        g = df[(df.t >= lo) & (df.kind == kind)]
        for pol, e in g.groupby(["policy", "t"]).abs_err.mean().groupby("policy").mean().items():
            row[f"{kind}_{pol}"] = float(e)
        row[f"{kind}_coverage"] = float(g[g.policy == CERT].covered.mean())
    rows.append(row)
s = pd.DataFrame(rows)
out = Path(a.out)
out.mkdir(parents=True, exist_ok=True)
s.to_csv(out / "blocks.csv", index=False)
c, sh = s[s.changed], s[~s.changed]
dp, db = c.product_static - c[f"product_{CERT}"], c.bell_static - c[f"bell_{CERT}"]


def cp(k, n):
    return [0.0 if k == 0 else float(beta.ppf(.025, k, n - k + 1)), 1.0 if k == n else float(beta.ppf(.975, k + 1, n - k))]


ea = int((s.early > 0).sum())
res = {"P1_product": {"favouring": f"{int((dp > 0).sum())} of {len(c)}", "signflip_p": exact_signflip_p(dp.values),
                      "smallest_p": 2.0 ** -len(c), "mean_difference": float(dp.mean()),
                      "static": float(c.product_static.mean()), "certified": float(c[f"product_{CERT}"].mean()),
                      "by_session": dp.groupby(c.session).mean().to_dict()},
       "P2_false_alarms": {"blocks_with_one": ea, "blocks": len(s), "interval": cp(ea, len(s)), "sham_blocks": len(sh)},
       "P3_delay": {"missed": int(c.delay.isna().sum()), "delays": c.delay.tolist()},
       "P4_sham_harm": {"mean_difference": float((sh.product_static - sh[f"product_{CERT}"]).mean()) if len(sh) else None},
       "secondary_bell": {"favouring": f"{int((db > 0).sum())} of {len(c)}", "signflip_p": exact_signflip_p(db.values)},
       "coverage_changed_blocks": {"product": float(c.product_coverage.mean()), "bell": float(c.bell_coverage.mean())}}
(out / "tests.json").write_text(json.dumps(res, indent=1, default=float) + "\n")
print(json.dumps(res, indent=1, default=float))
