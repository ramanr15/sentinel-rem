"""Device-day clustering and leave-one-device-day-out sensitivity (review request 4.5).

Sessions (first period, and all audited sessions with completed reruns in place) are grouped by
device and UTC submission date. Reported: per-device and per-device-day means, an exact
one-sided sign-flip test over device-day means, and the session-weighted mean difference with
each device-day left out in turn.

    python scripts/device_day_clusters.py
Output: results/device_day_clusters.json
"""
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
UNAUDITED = {"emerald_p2_m02", "emerald_p2_m03", "emerald_p2_m04"}
acc = pd.read_csv(ROOT / "results/session_accounting.csv").set_index("session")
a = pd.read_csv(ROOT / "results/certified_prospective/sessions.csv").assign(period=1)
b = pd.read_csv(ROOT / "results/certified_period2/sessions.csv").assign(period=2)
b = b[b.run != "emerald_p2_m01"]
rr = ROOT / "results/certified_reruns_interim/sessions.csv"
if rr.exists():
    r = pd.read_csv(rr).assign(period=2)
    b = pd.concat([b[~b.run.isin([x[:-1] for x in r.run])], r], ignore_index=True)
s = pd.concat([a, b], ignore_index=True)
s["d"] = s.product_static - s.product_sentinel_certified
s["device"] = s.run.str.split("_").str[0]
s["day"] = s.device + ":" + [str(acc.loc[x, "date_utc"]) for x in s.run]


def signflip(x):
    x = np.asarray(x); obs = x.mean()
    sims = [np.mean(x * np.array(g)) for g in itertools.product((1, -1), repeat=len(x))]
    return float(np.mean(np.array(sims) >= obs - 1e-15))


out = {}
for name, df in (("first period", s[s.period == 1]), ("audited", s[~s.run.isin(UNAUDITED)])):
    dd = df.groupby("day").d.agg(["mean", "size"])
    loo = {k: round(float(df[df.day != k].d.mean()), 4) for k in dd.index}
    out[name] = {"sessions": int(len(df)), "mean": round(float(df.d.mean()), 4),
                 "per_device": {k: round(float(v), 4) for k, v in df.groupby("device").d.mean().items()},
                 "device_days": {k: {"mean": round(float(v["mean"]), 4), "sessions": int(v["size"])} for k, v in dd.iterrows()},
                 "device_days_favouring": f"{int((dd['mean'] > 0).sum())} of {len(dd)}",
                 "signflip_p_device_days": signflip(dd["mean"].values),
                 "leave_one_device_day_out": loo, "leave_one_out_min": min(loo.values()), "leave_one_out_max": max(loo.values())}
    print(name, json.dumps(out[name], indent=1))
(ROOT / "results" / "device_day_clusters.json").write_text(json.dumps(out, indent=1))
