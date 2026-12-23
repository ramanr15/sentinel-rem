"""Why a certified threshold matters: a tuned plug-in threshold carried to another configuration
(review request: the operational value of the guarantee when accuracy is comparable).

The conventional design tunes its alarm threshold by simulation for one configuration. Here the
plug-in Shiryaev-Roberts detector (pooled channels, the production class) is tuned so that 2.4% of
change-free sessions alarm in a reference configuration A (6 qubits, 400 shots per prepared bit and
batch, 12 batches, rates uniform in [0.01, 0.05]). The tuned threshold is then used unchanged in
configurations that differ in one respect each: more qubits, a longer session, fewer or more shots,
higher rates. The certified detector needs no tuning: its threshold log(C / 0.024) follows from the
number of channels. For each configuration both detectors run on the same 1000 change-free sessions;
reported is the fraction with any alarm (all false).

    python scripts/threshold_transfer.py
Output: results/threshold_transfer.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.monitor import ExactChangeDetector, SRDetector  # noqa: E402

SIMS = 1000
CONFIGS = {"A (reference)": dict(n=6, m=400, T=12, lo=0.01, hi=0.05),
           "54 qubits": dict(n=54, m=400, T=12, lo=0.01, hi=0.05),
           "48 batches": dict(n=6, m=400, T=48, lo=0.01, hi=0.05),
           "100 shots": dict(n=6, m=100, T=12, lo=0.01, hi=0.05),
           "1600 shots": dict(n=6, m=1600, T=12, lo=0.01, hi=0.05),
           "rates 0.05 to 0.15": dict(n=6, m=400, T=12, lo=0.05, hi=0.15)}


def counts(rng, e0, e1, m):
    n = len(e0)
    x = np.zeros((n, 2, 2))
    a, b = rng.binomial(m, e0), rng.binomial(m, e1)
    x[:, 0, 1], x[:, 0, 0], x[:, 1, 0], x[:, 1, 1] = a, m - a, b, m - b
    return x


def session_max(rng, c):
    """Running maxima of the plug-in and certified log statistics over a change-free session."""
    n, m, T = c["n"], c["m"], c["T"]
    e0, e1 = rng.uniform(c["lo"], c["hi"], n), rng.uniform(c["lo"], c["hi"], n)
    sr = SRDetector(n=n, alpha=1e-300, warmup=2)
    ex = ExactChangeDetector(n=n, alpha_run=1e-300, reset_mode="fresh", channels=2 * n)
    seed = counts(rng, e0, e1, 2 * m)
    sr.seed(seed)
    ex.seed(seed)
    msr = mex = -np.inf
    for _ in range(T):
        x = counts(rng, e0, e1, m)
        r = sr.update(x)
        q = ex.update(x)
        msr = max(msr, r["max_logR"] if np.isfinite(r["max_logR"]) else -np.inf)
        mex = max(mex, q["max_logR"])
    return msr, mex


rng = np.random.default_rng(3)
res = {k: np.array([session_max(rng, c) for _ in range(SIMS)]) for k, c in CONFIGS.items()}
theta = float(np.quantile(res["A (reference)"][:, 0], 1 - 0.024))      # tuned plug-in threshold
rows = []
for k, c in CONFIGS.items():
    r = res[k]
    cert_thr = np.log(2 * c["n"] / 0.024)
    rows.append({"configuration": k, "plugin_tuned_logthreshold": round(theta, 3),
                 "plugin_false_alarm_rate": float((r[:, 0] >= theta).mean()),
                 "certified_logthreshold": round(float(cert_thr), 3),
                 "certified_false_alarm_rate": float((r[:, 1] >= cert_thr).mean())})
    print(rows[-1], flush=True)
pd.DataFrame(rows).to_csv(ROOT / "results" / "threshold_transfer.csv", index=False)
