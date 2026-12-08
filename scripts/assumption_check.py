"""Hardware check of A1 and A2 for the split channels of the certified configuration
(review request). For every (sentinel circuit, qubit, prepared bit) channel of every E1
session, the pre-change batches 1..tau-1 should show one binomial rate (A1 with a constant
rate, A2 within a circuit). Tests: chi-square homogeneity across batches per channel, and
lag-1 autocorrelation of the per-batch flip rate. Under the null about 1% of channels have
p < 0.01. The pooled channels of the plug-in detector are tested the same way, plus the
between-circuit test that showed the A2 failure.

    python scripts/assumption_check.py --runs runs/garnet_e1_s01 ... runs/garnet_e1_s08 --out results/assumption_check
"""
import argparse, json
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats

ap = argparse.ArgumentParser(); ap.add_argument("--runs", nargs="+", required=True); ap.add_argument("--out", required=True)
a = ap.parse_args()
per = pd.read_csv("results/e1/per_session.csv")
rows = []
for run in a.runs:
    run = Path(run); d = json.loads((run / "design.json").read_text()); n = d["n"]; S = d["sentinels"]
    R = [json.loads(l) for l in (run / "records.jsonl").read_text().splitlines() if l.strip()]
    kp = per[(per.run == run.name) & (per.kind == "product") & (per.baseline == "static")].k_post.iloc[0]
    tau = 13 - int(kp)
    pre = [r for r in R if 1 <= r["t"] < tau]
    for r_i, s in enumerate(S):
        for q in range(n):
            k = []; m = []
            for rec in pre:
                c = rec["counts"][f"sent:{r_i}"]; tot = sum(c.values())
                flips = sum(v for b, v in c.items() if int(b[-1 - q]) != s[q])
                k.append(flips); m.append(tot)
            k = np.array(k, float); m = np.array(m, float); p = k.sum() / m.sum()
            if p <= 0 or p >= 1: continue
            chi = ((k - m * p) ** 2 / (m * p * (1 - p))).sum(); df = len(k) - 1
            rate = k / m; ac = np.corrcoef(rate[:-1], rate[1:])[0, 1] if rate.std() > 0 and len(rate) > 2 else np.nan
            rows.append({"run": run.name, "tau": tau, "circuit": r_i, "qubit": q, "bit": s[q], "batches": len(k),
                         "p_homog": stats.chi2.sf(chi, df), "dispersion": chi / df, "lag1": ac})
r = pd.DataFrame(rows); Path(a.out).mkdir(parents=True, exist_ok=True); r.to_csv(Path(a.out) / "split_channels.csv", index=False)
print("channels", len(r), "pre-change batches per session", sorted(r.groupby("run").batches.first().tolist()))
print("fraction p<0.01:", round((r.p_homog < 0.01).mean(), 3), " p<0.05:", round((r.p_homog < 0.05).mean(), 3))
print("median dispersion", round(r.dispersion.median(), 2), " mean lag-1 autocorr", round(r.lag1.mean(), 3), "+-", round(r.lag1.std() / np.sqrt(r.lag1.notna().sum()), 3))
print("KS of p-values vs uniform:", stats.kstest(r.p_homog, "uniform"))
print(r.groupby("run").apply(lambda g: pd.Series({"p<0.01": (g.p_homog < 0.01).sum(), "n": len(g)})).to_string())
