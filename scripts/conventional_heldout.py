"""Conventional design with a held-out window, and an equivalence test against S-CERT (review request).

The conventional design (interleaved calibration, plug-in Shiryaev-Roberts alarm, window of W
batches restarted by the alarm) was compared with S-CERT at the hindsight-best W. Here W is chosen
on one device and evaluated on the other (Garnet -> Emerald and Emerald -> Garnet), so its
hyperparameter is selected independently of the sessions it is scored on. Then the per-block
difference S-CERT minus conventional (product probes, post-change, from
results/strong_baseline/per_session.csv) is tested for equivalence within a margin of +-0.005
(about 7% of the static error) by two one-sided t tests on the five block means (TOST), and the
90% t interval is reported. Block = qubit layout of the session.

    python scripts/conventional_heldout.py
Output: results/conventional_heldout.json
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
MARGIN = 0.005
WS = [1, 2, 3, 4, 6, 8]


def block_of(run):
    cfg = json.loads((ROOT / "configs" / (run.split("_", 1)[1] + ".json")).read_text())
    return run.split("_")[0] + ":" + str(sorted(cfg["hardware"]["layout"]))


s = pd.read_csv(ROOT / "results" / "strong_baseline" / "per_session.csv")
out = {}
for kind in ("product", "bell"):
    k = s[s.kind == kind].pivot(index="run", columns="policy", values="err")
    dev = pd.Series([r.split("_")[0] for r in k.index], index=k.index)
    rows = {}
    chosen = {}
    for train, test in (("garnet", "emerald"), ("emerald", "garnet")):
        w = min(WS, key=lambda w: k.loc[dev == train, f"window{w}_alarm"].mean())
        chosen[test] = w
        for r in k.index[dev == test]:
            rows[r] = k.loc[r, f"window{w}_alarm"]
    conv = pd.Series(rows)
    d = (k["sentinel_certified"] - conv).dropna()          # negative: S-CERT better
    blk = d.groupby([block_of(r) for r in d.index]).mean()
    n = len(blk)
    mu, se = blk.mean(), blk.std(ddof=1) / np.sqrt(n)
    t_lo = (mu + MARGIN) / se                               # H0: mu <= -margin
    t_hi = (mu - MARGIN) / se                               # H0: mu >= +margin
    p_tost = max(stats.t.sf(t_lo, n - 1), stats.t.cdf(t_hi, n - 1))
    ci90 = stats.t.interval(0.90, n - 1, loc=mu, scale=se)
    out[kind] = {"window_chosen_for": chosen, "sessions": int(len(d)),
                 "session_mean_err_cert": round(float(k.loc[d.index, "sentinel_certified"].mean()), 4),
                 "session_mean_err_conv_heldout": round(float(conv.loc[d.index].mean()), 4),
                 "blocks": n, "block_mean_diff_cert_minus_conv": round(float(mu), 5),
                 "ci90": [round(float(ci90[0]), 5), round(float(ci90[1]), 5)], "margin": MARGIN,
                 "tost_p": round(float(p_tost), 4), "equivalent_at_0.05": bool(p_tost < 0.05),
                 "cert_better_blocks": int((blk < 0).sum())}
(ROOT / "results" / "conventional_heldout.json").write_text(json.dumps(out, indent=1) + "\n")
print(json.dumps(out, indent=1))
