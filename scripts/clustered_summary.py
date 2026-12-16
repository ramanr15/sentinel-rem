"""Certified vs static at every unit of analysis, with effect sizes (post hoc, review request).

Sessions: the 16 prospective sessions and the 7 valid second-period sessions (p2_m01 left out
under the A3 rule of docs/DEVIATIONS_HW2.md; p2_m02 kept as a session and as a block, but
left out of the calibration-set clusters, as the plan says). For each unit: the number of
units, how many favour the certified configuration, the exact one-sided sign-flip p, the
mean difference of unit means (static minus certified, product probes) with a t interval
across units, and the mean relative reduction.

    python scripts/clustered_summary.py
Output: results/clustered_summary.json
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.stats import exact_signflip_p  # noqa: E402

a = pd.read_csv(ROOT / "results/certified_prospective/sessions.csv").assign(period=1)
b = pd.read_csv(ROOT / "results/certified_period2/sessions.csv").assign(period=2)
b = b[b.run != "emerald_p2_m01"]
s = pd.concat([a, b], ignore_index=True)
s["d"] = s.product_static - s.product_sentinel_certified
s["rel"] = s.d / s.product_static
s["bell_d"] = s.bell_static - s.bell_sentinel_certified
lay = lambda r: tuple(sorted(json.loads((ROOT / "configs" / (r.split("_", 1)[1] + ".json")).read_text())["hardware"]["layout"]))
s["block"] = [f"{d}:{lay(r)}" for d, r in zip(s.device, s.run)]
s["calset"] = [next(iter(set(json.loads((ROOT / "runs" / r / "calibration_ids.json").read_text()).values())))[:8] for r in s.run]
early = {"garnet": "71340e4b", "emerald": "b578d9a8"}
s["cluster_ok"] = ~((s.period == 2) & (s.calset == s.device.map(early)))


def row(units):
    m = units.d.values
    k = len(m)
    ci = stats.t.interval(0.95, k - 1, loc=m.mean(), scale=m.std(ddof=1) / np.sqrt(k)) if k > 1 else (np.nan, np.nan)
    return {"units": k, "favouring": int((m > 0).sum()), "signflip_p": exact_signflip_p(m),
            "mean_difference": round(float(m.mean()), 4), "t95": [round(float(ci[0]), 4), round(float(ci[1]), 4)],
            "mean_relative_reduction": round(float(units.rel.mean()), 3),
            "bell_favouring": int((units.bell_d > 0).sum())}


res = {"session (23)": row(s[["d", "rel", "bell_d"]]),
       "qubit block": row(s.groupby("block")[["d", "rel", "bell_d"]].mean()),
       "provider calibration set": row(s[s.cluster_ok].groupby(s.device + ":" + s.calset)[["d", "rel", "bell_d"]].mean()),
       "device": row(s.groupby("device")[["d", "rel", "bell_d"]].mean())}
(ROOT / "results" / "clustered_summary.json").write_text(json.dumps(res, indent=1, default=float) + "\n")
print(json.dumps(res, indent=1, default=float))
print("1-(1-0.024)^39 =", round(1 - 0.976 ** 39, 3))
