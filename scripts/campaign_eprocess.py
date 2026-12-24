"""Anytime-valid evidence for the hardware campaign (review request 4.1, 4.9).

The hardware comparison of S-CERT with equal-budget static calibration was extended after data
were seen (a second period, reruns, further sessions planned). A fixed-sample test does not
survive such optional continuation; an e-process does. For sessions in chronological order let
d_i = static minus certified post-change product-probe error, X_i = clip(d_i, -c, c)/c with
c = 0.1 fixed here, and

    K_n = prod_{i<=n} (1 + lambda_i X_i),   lambda_i in [0, 1/2] chosen from X_1..X_{i-1}
          (lambda_i = clip(mean / (mean^2 + var), 0, 1/2) of the past X, 1/4 before two sessions).

Null (the sequential sign-flip null): given everything before session i, d_i is symmetric about
zero. Then E[X_i | past] = 0, K_n is a non-negative martingale, and by Ville's inequality
P(sup_n K_n >= 1/a) <= a: 1/K_n is a p-value valid at any stopping time, whatever rule decided
to add, rerun or stop sessions, provided no session is excluded because of its outcome.
The same construction at the level of provider calibration sets (unit means, in order of first
use) weakens the independence assumption.

Outputs the running e-value for: the first period (16), all valid sessions (23) and the audited
sessions (20), at session level and calibration-set level.

    python scripts/campaign_eprocess.py
Output: results/campaign_eprocess.json
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
C = 0.1
UNAUDITED = {"emerald_p2_m02", "emerald_p2_m03", "emerald_p2_m04"}

acc = pd.read_csv(ROOT / "results/session_accounting.csv").set_index("session")
a = pd.read_csv(ROOT / "results/certified_prospective/sessions.csv").assign(period=1)
b = pd.read_csv(ROOT / "results/certified_period2/sessions.csv").assign(period=2)
b = b[b.run != "emerald_p2_m01"]
# reruns that have completed replace their originals (per-session rows computed exactly as in
# period 2: scripts/analyze_certified.py with configs/e1_s09.json); the frozen period-2 test with
# reruns is run only after the 31 Dec cut-off
rr = ROOT / "results/certified_reruns_interim/sessions.csv"
if rr.exists():
    r = pd.read_csv(rr).assign(period=2)
    b = b[~b.run.isin([x[:-1] for x in r.run])]
    b = pd.concat([b, r], ignore_index=True)
s = pd.concat([a, b], ignore_index=True)
s["d"] = s.product_static - s.product_sentinel_certified
s["date"] = [acc.loc[r, "date_utc"] for r in s.run]
s["calset"] = [acc.loc[r, "device"] + ":" + str(acc.loc[r, "calibration_set"]) for r in s.run]
s = s.sort_values(["date", "run"]).reset_index(drop=True)


def eprocess(d):
    x = np.clip(np.asarray(d, float), -C, C) / C
    K, path = 1.0, []
    for i in range(len(x)):
        past = x[:i]
        if i < 2:
            lam = 0.25
        else:
            mu, var = past.mean(), past.var(ddof=1)
            lam = float(np.clip(mu / (mu ** 2 + var + 1e-12), 0, 0.5))
        K *= 1 + lam * x[i]
        path.append(K)
    return path


out = {"clip_c": C, "order": "chronological (date, then session name)"}
sets = {"first period": s[s.period == 1], "all valid": s,
        "audited": s[~s.run.isin(UNAUDITED)]}
for name, df in sets.items():
    p = eprocess(df.d.values)
    cs = df.groupby("calset", sort=False).d.mean()
    pc = eprocess(cs.values)
    out[name] = {"sessions": int(len(df)), "e_value": p[-1], "p_anytime": min(1.0, 1 / p[-1]),
                 "max_e": max(p), "path": [round(v, 3) for v in p],
                 "calibration_sets": int(len(cs)), "e_value_calset": pc[-1], "p_anytime_calset": min(1.0, 1 / pc[-1])}
    print(name, {k: v for k, v in out[name].items() if k != "path"})
(ROOT / "results" / "campaign_eprocess.json").write_text(json.dumps(out, indent=1))
