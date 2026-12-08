"""Leave-one-scenario-out check of the memory study (review request): pick the best fixed
memory (window, window with alarm, or fixed forgetting) on nine drift scenarios, then score
it on the tenth, which it has not seen; compare with the bank (`sentinel`), which is not tuned.
Score = observable error relative to the best policy on that scenario (oracle ratio).

    python scripts/memory_holdout.py --out results/memory_holdout
"""
import argparse
from pathlib import Path
import pandas as pd
ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); a = ap.parse_args()
d = pd.read_csv("results/memory_study/session_means.csv")
m = d.groupby(["scenario", "policy"]).z_err.mean().unstack(1)
tuned = [c for c in m.columns if c.startswith(("window", "forget"))]
ratio = m.div(m[tuned + ["sentinel"]].min(axis=1), axis=0)
rows = []
for held in m.index:
    train = ratio.drop(index=held)
    for fam, cols in [("window + alarm", [c for c in tuned if c.endswith("_alarm")]),
                      ("window", [c for c in tuned if c.startswith("window") and not c.endswith("_alarm")]),
                      ("fixed forgetting", [c for c in tuned if c.startswith("forget")])]:
        pick = train[cols].mean().idxmin()
        rows.append({"held_out": held, "family": fam, "picked": pick, "ratio": ratio.loc[held, pick]})
    rows.append({"held_out": held, "family": "bank (SENTINEL)", "picked": "sentinel", "ratio": ratio.loc[held, "sentinel"]})
r = pd.DataFrame(rows); Path(a.out).mkdir(parents=True, exist_ok=True); r.to_csv(Path(a.out) / "holdout.csv", index=False)
s = r.groupby("family").ratio.agg(["mean", "max"]).round(2)
print(r.pivot(index="held_out", columns="family", values="ratio").round(2).to_string())
print(r[r.family != "bank (SENTINEL)"].groupby("family").picked.agg(lambda x: sorted(set(x))).to_string())
print(s.to_string())
