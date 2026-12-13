"""How much does the prospective result depend on treating sessions as independent?

Post hoc, from the frozen output (results/certified_prospective/sessions.csv). Coarser
units than the session: qubit block (Garnet E, Emerald A-D: five clusters), device and
provider calibration period (two clusters each, identical here), plus leave-one-block-out,
leave-one-device-out, a variance decomposition of the session differences and a
random-effects estimate with blocks as clusters.

    python scripts/certified_dependence.py
"""
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.stats import exact_signflip_p  # noqa: E402

OUT = Path("results/certified_prospective")
s = pd.read_csv(OUT / "sessions.csv")
BLOCK = {"emerald_em_s01": "Em-A", "emerald_em_s05": "Em-A", "emerald_em_s02": "Em-B", "emerald_em_s06": "Em-B",
         "emerald_em_s03": "Em-C", "emerald_em_s07": "Em-C", "emerald_em_s04": "Em-D", "emerald_em_s08": "Em-D"}
s["block"] = s.run.map(BLOCK).fillna("Ga-E")
s["delay"] = [4 if int(r.split("_s")[-1]) % 2 == 1 else 2 for r in s.run]
s["d"] = s.product_static - s.product_sentinel_certified
s["rel"] = s.d / s.product_static
res = {}

# 1. coarser units
for unit in ["block", "device"]:
    g = s.groupby(unit).d.mean()
    res[f"units_{unit}"] = {"n_units": len(g), "unit_means": g.round(4).to_dict(),
                            "all_favour": bool((g > 0).all()), "signflip_p": exact_signflip_p(g.values),
                            "smallest_attainable_p": 2.0 ** -len(g)}
# 2. leave one block out / one device out
res["leave_one_block_out"] = {b: {"n": int((s.block != b).sum()), "wins": int((s[s.block != b].d > 0).sum()),
                                  "p": exact_signflip_p(s[s.block != b].d.values),
                                  "mean_diff": round(float(s[s.block != b].d.mean()), 4)}
                              for b in sorted(s.block.unique())}
res["leave_one_device_out"] = {dv: {"n": int((s.device != dv).sum()), "p": exact_signflip_p(s[s.device != dv].d.values),
                                    "mean_rel": round(float(s[s.device != dv].rel.mean()), 3)}
                               for dv in sorted(s.device.unique())}
# 3. variance decomposition: how much of the spread is between devices, blocks, delay
tot = s.d.var(ddof=1)
res["variance_share"] = {}
for f in ["device", "block", "delay"]:
    ss_between = sum(len(g) * (g.d.mean() - s.d.mean()) ** 2 for _, g in s.groupby(f))
    res["variance_share"][f] = round(float(ss_between / ((len(s) - 1) * tot)), 3)
# within-cluster correlation of differences (one-way ICC, blocks)
groups = [g.d.values for _, g in s.groupby("block")]
k = np.mean([len(x) for x in groups])
msb = sum(len(x) * (x.mean() - s.d.mean()) ** 2 for x in groups) / (len(groups) - 1)
msw = sum(((x - x.mean()) ** 2).sum() for x in groups) / (len(s) - len(groups))
res["icc_block"] = round(float((msb - msw) / (msb + (k - 1) * msw)), 3)
# 4. random-effects mean with blocks as clusters (DerSimonian-Laird on block means)
bm = s.groupby("block").d.agg(["mean", "var", "count"])
bm["se2"] = bm["var"].fillna(bm["var"].mean()) / bm["count"]
w = 1 / bm.se2
q = (w * (bm["mean"] - (w * bm["mean"]).sum() / w.sum()) ** 2).sum()
tau2 = max(0.0, (q - (len(bm) - 1)) / (w.sum() - (w ** 2).sum() / w.sum()))
wr = 1 / (bm.se2 + tau2)
mu = (wr * bm["mean"]).sum() / wr.sum()
se = np.sqrt(1 / wr.sum())
tcrit = stats.t.ppf(0.975, len(bm) - 1)
res["random_effects_blocks"] = {"mean_diff": round(float(mu), 4), "ci95_t4": [round(float(mu - tcrit * se), 4),
                                                                              round(float(mu + tcrit * se), 4)],
                                "tau2": float(tau2)}
# 5. what the delay explains
res["by_delay"] = s.groupby("delay").rel.agg(["mean", "min", "max", "count"]).round(3).to_dict("index")
(OUT / "dependence.json").write_text(json.dumps(res, indent=1, default=float))
print(json.dumps(res, indent=1, default=float))
