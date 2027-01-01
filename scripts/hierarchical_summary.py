"""Hierarchical and leave-one-unit-out analysis of certified vs static (post hoc, review request).

Uses the same 23 sessions as scripts/clustered_summary.py (16 prospective, 7 valid second-period).
Reports
  1. a random-intercept model of the session difference d = static - certified (product probes,
     post-change) with qubit block as the random effect, and a second one with provider
     calibration set (device-day) as the random effect; the fixed intercept is the mean effect;
  2. leave-one-unit-out: drop each device, each block and each calibration set in turn and
     recompute the block-level result;
  3. the audited subset: the same analyses without the three second-period Emerald sessions
     whose day check is not on record (docs/PLAN_RERUNS.md);
  4. the audited set: the first period and the second period with its four reruns
     (results/certified_period2_reruns), 24 sessions.

    python scripts/hierarchical_summary.py
Output: results/hierarchical_summary.json
"""
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.stats import exact_signflip_p  # noqa: E402

UNAUDITED = {"emerald_p2_m02", "emerald_p2_m03", "emerald_p2_m04"}

a = pd.read_csv(ROOT / "results/certified_prospective/sessions.csv").assign(period=1)
b = pd.read_csv(ROOT / "results/certified_period2/sessions.csv").assign(period=2)
b = b[b.run != "emerald_p2_m01"]
b["with_reruns"] = False
r_ = pd.read_csv(ROOT / "results/certified_period2_reruns/sessions.csv").assign(period=2, with_reruns=True)
s = pd.concat([a.assign(with_reruns=False), b, r_], ignore_index=True)
s["d"] = s.product_static - s.product_sentinel_certified
s["rel"] = s.d / s.product_static
lay = lambda r: tuple(sorted(json.loads((ROOT / "configs" / (r.split("_", 1)[1] + ".json")).read_text())["hardware"]["layout"]))
s["block"] = [f"{d}:{lay(r)}" for d, r in zip(s.device, s.run)]
s["calset"] = [d + ":" + next(iter(set(json.loads((ROOT / "runs" / r / "calibration_ids.json").read_text()).values())))[:8]
               for d, r in zip(s.device, s.run)]
names = {}
for blk in sorted(s.block.unique()):
    lay_ = blk.split(":", 1)[1]
    names[blk] = {"(5, 6, 10, 11, 15, 16)": "E", "(40, 41, 46, 47, 50, 51)": "A", "(11, 12, 19, 20, 27, 28)": "B",
                  "(8, 9, 10, 16, 17, 18)": "C", "(23, 24, 31, 32, 39, 40)": "D"}.get(lay_, lay_)
s["blk"] = s.block.map(names)


def block_level(df):
    m = df.groupby("blk").d.mean().values
    k = len(m)
    ci = stats.t.interval(0.95, k - 1, loc=m.mean(), scale=m.std(ddof=1) / np.sqrt(k)) if k > 1 else (np.nan, np.nan)
    return {"sessions": int(len(df)), "blocks": k, "favouring": int((m > 0).sum()),
            "signflip_p": float(exact_signflip_p(m)), "mean_difference": round(float(m.mean()), 4),
            "t95": [round(float(ci[0]), 4), round(float(ci[1]), 4)],
            "mean_relative_reduction": round(float(df.groupby("blk").rel.mean().mean()), 3)}


def mixed(df, group):
    """Random-intercept model by REML, profiled over the ratio r = between/within variance.

    statsmodels' MixedLM was used here before. With the block as the group the between-block variance
    is zero (a singular fit), and its standard error is then unreliable (0.0113 instead of 0.0048); the
    script silenced the warning. The profile below has no such failure and reports the singular case."""
    y = df.d.values
    g = [y[(df[group] == u).values] for u in sorted(df[group].unique())]
    N, k = len(y), len(g)

    def fit(r):
        w = np.array([len(x) / (1 + r * len(x)) for x in g]); m = np.array([x.mean() for x in g])
        mu = (w * m).sum() / w.sum()
        ss = sum(((x - x.mean()) ** 2).sum() for x in g) + (w * (m - mu) ** 2).sum()
        s2 = ss / (N - 1)
        ll = -0.5 * ((N - 1) * np.log(s2) + sum(np.log(1 + r * len(x)) for x in g) + np.log(w.sum()))
        return ll, mu, np.sqrt(s2 / w.sum()), s2

    grid = np.concatenate([[0.0], np.logspace(-6, 3, 4000)])
    r = grid[int(np.argmax([fit(x)[0] for x in grid]))]
    _, est, se, s2 = fit(r)
    q = stats.t.ppf(0.975, k - 1)  # conservative: t with (units - 1) degrees of freedom
    return {"group": group, "units": int(k), "mean_effect": round(float(est), 4), "se": round(float(se), 4),
            "ci95_t_units_minus_1": [round(float(est - q * se), 4), round(float(est + q * se), 4)],
            "between_unit_sd": round(float(np.sqrt(r * s2)), 4), "within_unit_sd": round(float(np.sqrt(s2)), 4),
            "singular": bool(r == 0)}


def nested(df):
    """Device as the grouping factor, with calibration set and block as variance components."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        f = smf.mixedlm("d ~ 1", df, groups=df["device"], re_formula="0",
                        vc_formula={"calset": "0 + C(calset)", "blk": "0 + C(blk)"}).fit(reml=True)
    est, se = float(f.fe_params["Intercept"]), float(f.bse_fe["Intercept"])
    q = stats.t.ppf(0.975, 1)  # two devices: one degree of freedom
    return {"model": "device / calibration set / block", "mean_effect": round(est, 4), "se": round(se, 4),
            "ci95_t_1df": [round(est - q * se, 4), round(est + q * se, 4)],
            "vc_sd": {k: round(float(np.sqrt(max(v, 0))), 4) for k, v in zip(f.model.exog_vc.names, f.vcomp)},
            "residual_sd": round(float(np.sqrt(f.scale)), 4)}


def analyse(df):
    out = {"block_level": block_level(df), "mixed_block": mixed(df, "blk"), "mixed_calset": mixed(df, "calset"),
           "nested_device_calset_block": nested(df),
           "leave_one_out": {}}
    for col, lab in (("device", "device"), ("blk", "block"), ("calset", "calibration set")):
        for u in sorted(df[col].unique()):
            r = block_level(df[df[col] != u])
            out["leave_one_out"][f"without {lab} {u}"] = {k: r[k] for k in ("sessions", "blocks", "favouring", "signflip_p", "mean_difference", "t95")}
    return out


o = s[~s.with_reruns]
res = {"first period, 16 sessions": analyse(s[s.period == 1]), "all 23 sessions": analyse(o), "audited 20 sessions": analyse(o[~o.run.isin(UNAUDITED)]),
       "with reruns, 24 audited sessions": analyse(s[(s.period == 1) | s.with_reruns]),
       "note": "post hoc; block is the unit; 23 and 20: original second-period sessions; 24: the four Emerald originals replaced by their reruns"}
(ROOT / "results" / "hierarchical_summary.json").write_text(json.dumps(res, indent=1) + "\n")
for k in list(res)[:4]:
    r = res[k]
    print(k, r["block_level"], r["mixed_block"], r["mixed_calset"], r["nested_device_calset_block"], sep="\n  ")
    lo = r["leave_one_out"]
    print("  leave-one-out favouring:", {u: f'{v["favouring"]}/{v["blocks"]} d={v["mean_difference"]}' for u, v in lo.items()})
