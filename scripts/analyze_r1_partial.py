"""Exploratory description of the incomplete R1-short session (13 of 16 tasks).

docs/PLAN_R1_SHORT.md: an unfinished session is reported as incomplete and not tested, so nothing
here is a test and no p-value is computed. The three tasks that were never run are, of batch 2, the
fourth sentinel, the product probe and the Bell circuit; the frozen primary endpoint needs the
product probe and does not exist.

What is computed, on each of the nine blocks:
  detector    frozen certified detector (24 channels, threshold log(24/0.024)); in batch 2 the six
              channels of the missing sentinel receive no shots, which leaves the bound valid
  no change   frozen evaluation of batch 1, which is complete and precedes every change
  held out    post hoc: the frozen certified controller and static calibration use the all-zeros and
              all-ones sentinels only (12 channels, threshold log(12/0.024)); the checkerboard
              sentinel, whose values are exactly +-1, is the target. Mean |error| over 13 observables.

    python scripts/analyze_r1_partial.py
Output: results/rigetti_r1_partial/{blocks.csv,summary.json}
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import run_r1_short as rs  # noqa: E402
import run_rigetti as rr  # noqa: E402
import sentinel_rem.evaluate as ev  # noqa: E402
from sentinel_rem.bits import counts_to_arrays, marginal_counts, thin_counts  # noqa: E402
from sentinel_rem.mitigate import Prepared, estimate  # noqa: E402
from sentinel_rem.model import stats_from_counts  # noqa: E402
from sentinel_rem.monitor import ExactChangeDetector  # noqa: E402
from sentinel_rem.policies import default_policies  # noqa: E402
from sentinel_rem.rigetti import split_counts  # noqa: E402

CERT = "sentinel_certified"
cfg = rs.config()
edges = [tuple(e) for e in json.loads((ROOT / "configs" / "r1_topology.json").read_text())]
blocks = json.loads((ROOT / "configs" / "r1_short_layout.json").read_text())["blocks"]
ds, tasks = rs.build(cfg, edges, blocks)
msb = json.loads((ROOT / "runs" / "rigetti_first" / "bit_order.json").read_text())["msb_first"]
rec = [dict() for _ in ds]
snap = set()
span = []
for i, (t, lab, qc, sh) in enumerate(tasks):
    f = ROOT / "runs" / "rigetti_r1_short_raw" / f"task{i:03d}.json"
    if not f.exists():
        continue
    d = json.loads(f.read_text())
    assert d["t"] == t and d["shots"] == sh
    snap.add(d["raw"]["calibration_info"]["updated_at"])
    span += [d["start"], d["end"]]
    c = rr.ordered(rr.find_counts(d["raw"]["output"], qc.num_clbits), sh, msb)
    for b, part in enumerate(split_counts(c, [x.n for x in ds])):
        rec[b].setdefault(t, {})[lab] = part


def flips(d, counts):
    """Flip counts and shots per sentinel circuit and qubit, shape (4*6, 2, 2) as the detector reads them."""
    return stats_from_counts({r: counts.get(f"sent:{r}", {}) for r in range(4)}, np.array(d.sentinels), [], d.n)


def mean_rate(d, counts, rows=(0, 1, 2)):
    st = stats_from_counts({r: counts[f"sent:{r}"] for r in rows}, np.array(d.sentinels), [], d.n).local
    return float(np.mean([st[:, 0, 1].sum() / st[:, 0].sum(), st[:, 1, 0].sum() / st[:, 1].sum()]))


rows = []
for b, d in enumerate(ds):
    changed = bool(d.inject["enabled"])
    S4 = np.array(d.sentinels)
    r = rec[b]
    keep = d.c0_blocks * d.sentinel_shots
    rng = np.random.default_rng(1)
    sub = {k: thin_counts(v, keep, rng) for k, v in r[0].items()}
    det = ExactChangeDetector(24, alpha_run=0.024, reset_mode="fresh", channels=24)
    det.seed(flips(d, sub).circ.reshape(-1, 2, 2))
    a1 = det.update(flips(d, r[1]).circ.reshape(-1, 2, 2))
    a2 = det.update(flips(d, r[2]).circ.reshape(-1, 2, 2))
    row = {"block": b, "qubits": blocks[b], "changed": changed, "alarm1": a1["alarm"], "log1": a1["max_logR"],
           "alarm2": a2["alarm"], "log2": a2["max_logR"], "threshold": a1["log_threshold"],
           "err0": mean_rate(d, r[0]), "err1": mean_rate(d, r[1]), "err2": mean_rate(d, r[2])}
    df, _ = ev.evaluate_session(d.to_json(), [{"t": 0, "counts": r[0]}, {"t": 1, "counts": r[1]}], cfg=cfg, R=400, seed=0)
    for (k, p), e in df[df.policy.isin(["unmitigated", "static", CERT])].groupby(["kind", "policy"]).abs_err.mean().items():
        row[f"b1_{k}_{p}"] = float(e)
    # held-out sentinel
    two = S4[:2]
    st = lambda c: stats_from_counts({q: c[f"sent:{q}"] for q in (0, 1)}, two, [], d.n)  # noqa: E731
    pol = {p.name: p for p in default_policies(d.n, [], cfg) if p.name in ("static", CERT)}
    for p in pol.values():
        p.start(st(r[0]), st(sub))
    obs = [(q,) for q in range(6)] + [tuple(e) for e in d.edges]
    for t in (1, 2):
        s = st(r[t])
        bits, w = counts_to_arrays(r[t]["sent:2"], 6)
        for name, p in pol.items():
            v = p.step(t, s)
            rg = np.random.default_rng(0)
            pr = Prepared(v, rg, 400)
            e = [abs(estimate(marginal_counts(bits, w, S), list(S), pr, rg, 0.95, n_obs=len(S))[0]
                     - (-1) ** int(sum(S4[2][list(S)]))) for S in obs]
            row[f"held{t}_{name}"] = float(np.mean(e))
        e = [abs(float(np.sum(w * np.prod(1 - 2 * bits[:, list(S)].astype(int), axis=1)) / w.sum()) - (-1) ** int(sum(S4[2][list(S)]))) for S in obs]
        row[f"held{t}_unmitigated"] = float(np.mean(e))
    rows.append(row)
s = pd.DataFrame(rows)
out = ROOT / "results" / "rigetti_r1_partial"
out.mkdir(parents=True, exist_ok=True)
s.to_csv(out / "blocks.csv", index=False)
c, h = s[s.changed], s[~s.changed]
hd = c.held2_static - c[f"held2_{CERT}"]
res = {"tasks_done": sum(1 for i in range(len(tasks)) if (ROOT / "runs" / "rigetti_r1_short_raw" / f"task{i:03d}.json").exists()),
       "tasks_planned": len(tasks), "calibration_snapshots": sorted(snap), "minutes": round((max(span) - min(span)) / 60, 1),
       "blocks_changed": len(c), "blocks_sham": len(h),
       "alarms_before_change": int(s.alarm1.sum()), "alarms_batch2_changed": int(c.alarm2.sum()), "alarms_batch2_sham": int(h.alarm2.sum()),
       "max_log_stat_no_change": float(max(s.log1.max(), h.log2.max())), "min_log_stat_changed": float(c.log2.min()), "threshold": float(s.threshold[0]),
       "error_shift_changed": [float((c.err2 - c.err1).mean()), float((c.err2 - c.err1).min()), float((c.err2 - c.err1).max())],
       "error_shift_sham": (h.err2 - h.err1).tolist(), "mean_readout_error": float(s.err0.mean()),
       "batch1": {k[3:]: float(s[k].mean()) for k in s.columns if k.startswith("b1_")},
       "held_out_batch1_all": {p: float(s[f"held1_{p}"].mean()) for p in ("unmitigated", "static", CERT)},
       "held_out_batch2_changed": {p: float(c[f"held2_{p}"].mean()) for p in ("unmitigated", "static", CERT)},
       "held_out_batch2_sham": {p: float(h[f"held2_{p}"].mean()) for p in ("unmitigated", "static", CERT)},
       "held_out_blocks_favouring": f"{int((hd > 0).sum())} of {len(c)}", "held_out_difference": [float(hd.mean()), float(hd.min()), float(hd.max())]}
(out / "summary.json").write_text(json.dumps(res, indent=1) + "\n")
print(json.dumps(res, indent=1))
print(s.drop(columns=["qubits"]).round(4).T.to_string())

# ---------------------------------------------------------------- neighbour dependence of the errors
# Each qubit is prepared in 0 once with every neighbour in 0 (all zeros) and once with every
# neighbour in 1 (a checkerboard), and likewise in 1. Same definition at every batch that has both.
ctx = []
for b, d in enumerate(ds):
    S4 = np.array(d.sentinels)
    for t in (0, 1, 2):
        C = flips(d, rec[b][t]).circ
        for q in range(6):
            for prep in (0, 1):
                same = 0 if prep == 0 else 1
                other = next(r for r in (2, 3) if S4[r, q] == prep)
                m = C[other, q, prep].sum()
                if m == 0:
                    continue
                ctx.append({"block": b, "qubit": blocks[b][q], "t": t, "prep": prep,
                            "neighbours_same": C[same, q, prep, 1 - prep] / C[same, q, prep].sum(),
                            "neighbours_opposite": C[other, q, prep, 1 - prep] / m})
x = pd.DataFrame(ctx)
x.to_csv(out / "neighbour_dependence.csv", index=False)
z = []
for b, d in enumerate(ds):
    S4 = np.array(d.sentinels)
    A = [flips(d, rec[b][t]).circ for t in (0, 1)]
    for r in range(4):
        for q in range(6):
            p = S4[r, q]
            k, m = [a[r, q, p, 1 - p] for a in A], [a[r, q, p].sum() for a in A]
            pool = sum(k) / sum(m)
            z.append({"block": b, "qubit": blocks[b][q], "sentinel": r, "prep": int(p), "initial": k[0] / m[0], "batch1": k[1] / m[1],
                      "z": (k[1] / m[1] - k[0] / m[0]) / np.sqrt(pool * (1 - pool) * (1 / m[0] + 1 / m[1]))})
z = pd.DataFrame(z)
z.to_csv(out / "change_before_the_change.csv", index=False)
big = z[z.z.abs() > 4]
t0 = x[x.t == 0]
ro = json.loads((ROOT / "runs" / "rigetti_pilot1" / "readout.json").read_text())
extra = {"P10_neighbours_0_median": float(t0[t0.prep == 0].neighbours_same.median()), "P10_neighbours_1_median": float(t0[t0.prep == 0].neighbours_opposite.median()),
         "P10_neighbours_1_max": float(t0[t0.prep == 0].neighbours_opposite.max()), "P10_neighbours_0_max": float(t0[t0.prep == 0].neighbours_same.max()),
         "P01_neighbours_1_median": float(t0[t0.prep == 1].neighbours_same.median()), "P01_neighbours_0_median": float(t0[t0.prep == 1].neighbours_opposite.median()),
         "qubits": int(len(t0) / 2), "qubits_P10_effect_over_0.02": int(((t0.neighbours_opposite - t0.neighbours_same)[t0.prep == 0] > .02).sum()),
         "qubits_P10_effect_over_0.10": int(((t0.neighbours_opposite - t0.neighbours_same)[t0.prep == 0] > .10).sum()),
         "blocks_with_P10_effect_over_0.10": int(t0[(t0.prep == 0) & (t0.neighbours_opposite - t0.neighbours_same > .10)].block.nunique()),
         "channels_z_over_4_before_change": int(len(big)), "of_channels": int(len(z)), "of_which_checkerboard": int((big.sentinel >= 2).sum()),
         "dispersion_uniform_sentinels": float((z[z.sentinel < 2].z ** 2).mean()), "dispersion_checkerboard": float((z[z.sentinel >= 2].z ** 2).mean()),
         "largest_abs_z_uniform": float(z[z.sentinel < 2].z.abs().max()), "blocks_with_big_z": sorted(int(v) for v in big.block.unique()),
         "blocks_alarmed_before": [int(v) for v in s[s.alarm1].block],
         "changed_alarmed_batch2_of_those_quiet_before": f"{int(c[~c.alarm1].alarm2.sum())} of {int((~c.alarm1).sum())}"}
# operating state of the paper (effects in P(0|1) only), and the same rule applied to P(1|0)
from sentinel_rem.operating_state import model_state  # noqa: E402
for prep, name in ((1, "model_state_P01_rule_of_the_paper"), (0, "model_state_same_rule_on_P10")):
    st_ = {}
    for b in range(len(ds)):
        g = t0[(t0.block == b) & (t0.prep == prep)]
        m = ds[b].t0_shots_per_sentinel
        st_[b] = model_state([{"qubit": int(r.qubit), "x": r.neighbours_opposite - r.neighbours_same,
                               "se": float(np.sqrt((r.neighbours_opposite * (1 - r.neighbours_opposite) + r.neighbours_same * (1 - r.neighbours_same)) / m))}
                              for r in g.itertuples()])[0]
    extra[name] = pd.Series(st_).value_counts().to_dict()
res["neighbour_dependence"] = extra
(out / "summary.json").write_text(json.dumps(res, indent=1) + "\n")
print(json.dumps(extra, indent=1))
print(big.round(3).to_string())
