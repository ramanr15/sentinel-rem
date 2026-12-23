"""What the fresh restart buys: false alarms after a true alarm, R-A against R-F (review request).

One channel of a 24-channel block (certified threshold log(24/0.024)), m = 200 shots, rate 0.03
rising to 0.03 + delta at batch 4 and constant afterwards for T = 40 batches. The first alarm at or
after batch 4 is true; every later alarm is false (no further change). Compared: the certified
detector restarting from the alarm batch (R-A) and freshly (R-F), and the plug-in Shiryaev-Roberts
detector (alpha = 0.024 for this channel's share) with both rules. Reported: the mean number of
false alarms after the true one, per channel, and the fraction of channels with any.
Proposition 3 bounds the R-F certified count by alpha/(1-alpha) per constant interval for the whole
block, so per channel it is far smaller; nothing is proved for R-A.

    python scripts/restart_inflation.py
Output: results/restart_inflation.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.monitor import ExactChangeDetector, SRDetector  # noqa: E402

P0, T, CH, M, SIMS = 0.03, 40, 4, 200, 1500


def loc(k, m):
    x = np.zeros((1, 2, 2))
    x[0, 1, 0], x[0, 1, 1], x[0, 0, 0] = k, m - k, 1
    return x


def run(kind, mode, delta, rng):
    if kind == "certified":
        d = ExactChangeDetector(n=1, alpha_run=0.024, reset_mode=mode, channels=24)
    else:
        d = SRDetector(n=1, alpha=0.024 / 12, warmup=2, reset_mode=mode)   # same per-channel share
    d.seed(loc(rng.binomial(400, P0), 400))
    true_seen, false = False, 0
    for t in range(1, T + 1):
        p = P0 + (delta if t >= CH else 0.0)
        if d.update(loc(rng.binomial(M, p), M))["alarm"]:
            if t >= CH and not true_seen:
                true_seen = True
            elif true_seen:
                false += 1
    return true_seen, false


rows = []
for kind in ("certified", "plug-in"):
    for mode, lab in (("alarm_batch", "R-A"), ("fresh", "R-F")):
        for delta in (0.04, 0.08):
            rng = np.random.default_rng(13)
            r = np.array([run(kind, mode, delta, rng) for _ in range(SIMS)])
            det = r[:, 0].astype(bool)
            fa = r[det, 1]
            rows.append({"detector": kind, "restart": lab, "delta": delta, "detected_frac": det.mean(),
                         "mean_false_after_true": fa.mean() if det.any() else np.nan,
                         "frac_any_false_after_true": (fa > 0).mean() if det.any() else np.nan})
            print(rows[-1], flush=True)
pd.DataFrame(rows).to_csv(ROOT / "results" / "restart_inflation.csv", index=False)
