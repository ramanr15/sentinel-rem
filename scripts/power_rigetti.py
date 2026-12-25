"""Power of the R1 design (docs/PLAN_R1.md) with the frozen controllers on a simulated lattice.

Each campaign draws a new device, selects blocks with the planned rule and runs two sessions.
    python scripts/power_rigetti.py --p 0.05 0.08 --campaigns 20
Output: results/rigetti_power.csv (one row per block)
"""
import argparse
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import json  # noqa: E402

import sentinel_rem.evaluate as ev  # noqa: E402
from sentinel_rem.acquisition import hidden_change_batch  # noqa: E402
from sentinel_rem.rigetti import choose_blocks, grid_device, session_blocks, session_tasks, split_counts  # noqa: E402

CFG = json.loads((ROOT / "configs" / "r1_s01.json").read_text())
CERT = "sentinel_certified"


def one(a):
    p, k = a
    dev = grid_device(1000 + k)
    err = {q: (dev.e01[q] + dev.e10[q]) / 2 for q in dev.e01}
    sess = choose_blocks(dev.edges, err, tries=300, per_session=CFG["rigetti"]["blocks_per_session"])
    rows = []
    for s, lays in enumerate(sess):
        cfg = json.loads(json.dumps(CFG))
        cfg["design"]["seed"] = 500000 + 10 * k + s
        cfg["design"]["inject"]["p"] = p
        ds = session_blocks(cfg, dev.edges, lays)
        phys = [q for l in lays for q in l]
        rec = [dict() for _ in ds]
        for t, lab, qc, sh in session_tasks(ds, p):
            for b, part in enumerate(split_counts(dev.run(qc, phys, sh), [d.n for d in ds])):
                rec[b].setdefault(t, {})[lab] = part
        for b, d in enumerate(ds):
            tau = hidden_change_batch(d)
            df, det = ev.evaluate_session(d.to_json(), [{"t": t, "counts": c} for t, c in sorted(rec[b].items())],
                                          cfg=cfg, R=20, seed=0)
            al = [int(x) for x in det[(det.policy == CERT) & (det.alarm == True)].t]  # noqa: E712
            lo = tau if tau is not None else 1
            m = df[(df.t >= lo) & (df.kind == "product")].groupby(["policy", "t"]).abs_err.mean().groupby("policy").mean()
            rows.append(dict(p=p, campaign=k, session=s, block=b, tau=tau, static=m["static"], certified=m[CERT],
                             first=next((x for x in al if x >= lo), None),
                             early=sum(x < lo for x in al) if tau is not None else len(al)))
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--p", type=float, nargs="+", default=[0.04, 0.06, 0.08, 0.10])
    ap.add_argument("--campaigns", type=int, default=10)
    a = ap.parse_args()
    with Pool() as pool:
        r = pd.DataFrame([x for y in pool.imap_unordered(one, [(p, k) for p in a.p for k in range(a.campaigns)]) for x in y])
    r = r.sort_values(["p", "campaign", "session", "block"])
    r.to_csv(ROOT / "results" / "rigetti_power.csv", index=False)
    for p, g in r.groupby("p"):
        c, sh = g[g.tau.notna()], g[g.tau.isna()]
        d = c.static - c.certified
        w = (d > 0).groupby(c.campaign).agg(["sum", "size"])
        from sentinel_rem.stats import exact_signflip_p
        ps = [exact_signflip_p(x.values) for _, x in d.groupby(c.campaign)]
        print(f"p={p:.2f} static {c.static.mean():.4f} certified {c.certified.mean():.4f} "
              f"blocks favouring {(d > 0).mean():.3f} campaigns p<0.05 {np.mean(np.array(ps) < .05):.2f} "
              f"(blocks/campaign {w['size'].mean():.1f}) detected {c['first'].notna().mean():.3f} "
              f"delay {(c['first'] - c.tau).mean():.2f} early {int(c.early.sum())}/{len(c)} "
              f"sham alarms {int((sh.early > 0).sum())}/{len(sh)} sham diff {(sh.static - sh.certified).mean():+.4f}")
