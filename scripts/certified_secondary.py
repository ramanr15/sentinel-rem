"""Secondary summaries of the prospective certified replication, from the frozen output.

Reads results/certified_prospective/sessions.csv (written by the frozen
scripts/analyze_certified.py) and adds what the 8 December amendment of docs/PLAN_CERTIFIED.md
asks for beyond it: the exact sign-flip test within each device, Holm-corrected together
with the plug-in controller's P1, plus effect sizes and per-block results (descriptive).
It does not recompute any session.

    python scripts/certified_secondary.py
"""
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
P, S = "sentinel_certified", "sentinel"
BLOCK = {"emerald_em_s01": "A", "emerald_em_s05": "A", "emerald_em_s02": "B", "emerald_em_s06": "B",
         "emerald_em_s03": "C", "emerald_em_s07": "C", "emerald_em_s04": "D", "emerald_em_s08": "D"}


def effect(d, base):
    m, sd, n = d.mean(), d.std(ddof=1), len(d)
    h = stats.t.ppf(0.975, n - 1) * sd / np.sqrt(n)
    return {"mean_diff": round(float(m), 4), "ci95": [round(float(m - h), 4), round(float(m + h), 4)],
            "mean_rel_reduction": round(float(np.mean(d / base)), 3),
            "rel_range": [round(float((d / base).min()), 3), round(float((d / base).max()), 3)]}


res = {}
# confirmatory P1 (repeated from the frozen output, for one table)
d_all = (s.product_static - s[f"product_{P}"]).values
res["P1_confirmatory_all16"] = {"wins": int((d_all > 0).sum()), "n": len(d_all), "p": exact_signflip_p(d_all),
                                **effect(d_all, s.product_static.values)}
# secondary family, Holm
fam = {}
for dev, g in s.groupby("device"):
    d = (g.product_static - g[f"product_{P}"]).values
    fam[f"{dev}_certified"] = exact_signflip_p(d)
    res[f"P1_{dev}"] = {"wins": int((d > 0).sum()), "n": len(d), "p_raw": exact_signflip_p(d),
                        **effect(d, g.product_static.values)}
d_plug = (s.product_static - s[f"product_{S}"]).values
fam["plugin_all16"] = exact_signflip_p(d_plug)
order = sorted(fam, key=fam.get)
holm, running = {}, 0.0
for k, name in enumerate(order):
    running = max(running, min(1.0, (len(order) - k) * fam[name]))
    holm[name] = running
res["secondary_family_holm"] = {k: {"p_raw": fam[k], "p_holm": holm[k]} for k in fam}
res["plugin_vs_certified"] = {
    "certified_minus_plugin_mean": round(float((s[f"product_{P}"] - s[f"product_{S}"]).mean()), 5),
    "max_abs": round(float((s[f"product_{P}"] - s[f"product_{S}"]).abs().max()), 4)}
# per block on Emerald (descriptive)
e = s[s.device == "emerald"].copy()
e["block"] = e.run.map(BLOCK)
res["emerald_by_block"] = {b: {"sessions": g.run.tolist(),
                               "static": g.product_static.round(4).tolist(),
                               "certified": g[f"product_{P}"].round(4).tolist(),
                               "wins": int((g.product_static > g[f"product_{P}"]).sum())}
                           for b, g in e.groupby("block")}
# Bell (secondary in the plan)
d_bell = (s.bell_static - s[f"bell_{P}"]).values
res["bell_all16"] = {"wins": int((d_bell > 0).sum()), "n": len(d_bell), "p": exact_signflip_p(d_bell),
                     **effect(d_bell, s.bell_static.values)}
# coverage per device
res["coverage_product_certified_by_device"] = s.groupby("device")[f"product_{P}_cov"].agg(["mean", "min", "max"]).round(3).to_dict("index")
(OUT / "secondary.json").write_text(json.dumps(res, indent=1, default=float))
print(json.dumps(res, indent=1, default=float))
