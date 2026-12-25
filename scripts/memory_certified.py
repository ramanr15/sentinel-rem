"""Memory study with the certified configuration exactly as run on hardware (review request, post hoc).

scripts/memory_study.py has no per-circuit counts, so its certified arm pools them and restarts the
bank at full weight. Here each prepared bit's 400 shots come from two sentinel circuits of 200, as on
hardware, and the arms are the frozen split configuration, its pooled version (Proposition 2'), the bank
without an alarm and the tuned fixed memories. Score: observable error divided by that of the best
policy in the scenario; fixed memories are chosen leave-one-scenario-out as in memory_holdout.py.

    python scripts/memory_certified.py [reps]
Output: results/memory_certified/{scenario_means.csv, summary.csv}
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import memory_study as ms  # noqa: E402
from sentinel_rem.model import SentinelStats  # noqa: E402
from sentinel_rem.policies import FixedForget, Sentinel, Window, WindowAlarm  # noqa: E402

N, T = ms.N, ms.T
PAT = np.array([[0] * 6, [1] * 6, [0, 1, 0, 1, 0, 1], [1, 0, 1, 0, 1, 0]])


def stats(e0, e1, m, rng):
    c = np.zeros((4, N, 2, 2))
    for i, s in enumerate(PAT):
        f = rng.binomial(m // 2, np.where(s == 1, e1, e0)); q = np.arange(N)
        c[i, q, s, 1 - s] = f; c[i, q, s, s] = m // 2 - f
    return SentinelStats(c.sum(0), np.zeros((0, 4, 4)), c)


def policies():
    p = [Window(N, [], W=w) for w in (1, 2, 3, 4, 6, 8, 12)] + [FixedForget(N, [], lam=x) for x in (0.3, 0.5, 0.7, 0.8, 0.9, 0.95)]
    p += [WindowAlarm(N, [], W=w) for w in (1, 2, 3, 4, 6, 8, 12)] + [Sentinel(N, [], reset_on_alarm=False), Sentinel(N, [])]
    for name, split in (("certified_split", True), ("certified_pooled", False)):
        s = Sentinel(N, [], detector="exact", reset_mode="fresh", split_circuits=split, bank_restart="shrink:0.5"); s.name = name
        p.append(s)
    return p


def main(reps):
    rows = []
    for k, scen in enumerate(ms.SCEN):
        rng = np.random.default_rng([20261225, k]); tot = {}
        for _ in range(reps):
            E0, E1 = ms.path(scen, rng); t0 = stats(E0[0], E1[0], ms.M0, rng); pols = policies()
            for p in pols:
                p.start(t0, t0)
            for t in range(1, T + 1):
                st = stats(E0[t], E1[t], ms.M, rng)
                for p in pols:
                    L, _ = p.step(t, st).mean(); a, b = L[:, 0, 1], L[:, 1, 0]
                    z = (1 - E0[t] - E1[t])[:, None] * ms.ZS + (E1[t] - E0[t])[:, None]
                    tot[p.name] = tot.get(p.name, 0) + np.abs((z - (b - a)[:, None]) / (1 - a - b)[:, None] - ms.ZS).mean() / (T * reps)
        rows.append({"scenario": scen, **tot}); print(scen, flush=True)
    m = pd.DataFrame(rows).set_index("scenario"); out = ROOT / "results" / "memory_certified"; out.mkdir(parents=True, exist_ok=True)
    m.to_csv(out / "scenario_means.csv"); r = m.div(m.min(axis=1), axis=0); res = []
    fam = {"window": [c for c in m if c.startswith("window") and "alarm" not in c], "fixed forgetting": [c for c in m if c.startswith("forget")],
           "window + plug-in alarm": [c for c in m if c.endswith("_alarm")]}
    for f, cols in fam.items():
        v = [r.loc[h, r.drop(index=h)[cols].mean().idxmin()] for h in r.index]
        res.append({"controller": f, "mean": np.mean(v), "worst": np.max(v)})
    for c in ("sentinel_noreset", "sentinel", "certified_split", "certified_pooled", "window3", "forget0.8", "window3_alarm", "forget0.3"):
        res.append({"controller": c, "mean": r[c].mean(), "worst": r[c].max()})
    s = pd.DataFrame(res).round(3); s.to_csv(out / "summary.csv", index=False); print(s.to_string(index=False))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 150)
