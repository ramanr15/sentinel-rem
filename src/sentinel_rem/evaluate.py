"""Replay every policy over one recorded session and score it against exact ideals.

The same function scores simulation runs and hardware runs. Policies see the data
strictly in time order and never see the injection schedule or the truth.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .bits import counts_to_arrays, flip_counts, marginal_counts, parity_signs, thin_counts
from .circuits import bell_ideal, ghz_ideal, mirror_ideal, product_ideal
from .mitigate import Prepared, augment, estimate
from .model import stats_from_counts
from .policies import default_policies


def _observables(n, edges):
    return [(q,) for q in range(n)] + [tuple(e) for e in edges]


def _workloads(design):
    n = design["n"]
    wl = []
    for k, th in enumerate(design["thetas"]):
        wl.append((f"prod:{k}", "product", lambda S, th=th: product_ideal(th, S)))
    for lab, tgt in design.get("mirror_targets", {}).items():
        wl.append((lab, "mirror", lambda S, tgt=tgt: mirror_ideal(tgt, S)))
    if design.get("ghz"):
        wl.append(("ghz", "ghz", lambda S: ghz_ideal(n, S)))
    if design.get("bell"):
        pairs = [tuple(p) for p in design["pairs"]]
        wl.append(("bell", "bell", lambda S: bell_ideal(n, pairs, S)))
    return wl


def evaluate_session(design, records, cfg=None, truth_fn=None, R=200, seed=0, level=0.95):
    cfg = cfg or {}
    rng = np.random.default_rng(seed)
    n, pairs = design["n"], [tuple(p) for p in design["pairs"]]
    edges = [tuple(e) for e in design["edges"]]
    sentinels = np.array(design["sentinels"], dtype=np.int8)
    ns = len(sentinels)
    rec0, recs = records[0], records[1:]
    t0_counts = {r: rec0["counts"][f"sent:{r}"] for r in range(ns)}
    if (cfg.get("policy") or {}).get("model_pairs") == "auto":
        # pair blocks chosen from the calibration block's own crosstalk estimates (causal)
        from .sentinels import crosstalk_estimates, data_driven_pairs
        pairs = data_driven_pairs(crosstalk_estimates(t0_counts, sentinels, edges, n), n,
                                  threshold=cfg["policy"].get("pair_threshold", 0.02))
    t0_full = stats_from_counts(t0_counts, sentinels, pairs, n)
    keep = design["c0_blocks"] * (design.get("sentinel_shots") or design["shots"])
    sub_rng = np.random.default_rng(seed + 1)
    t0_sub = stats_from_counts({r: thin_counts(c, keep, sub_rng) for r, c in t0_counts.items()},
                               sentinels, pairs, n)
    pols = default_policies(n, pairs, cfg, truth_fn)
    for p in pols:
        p.start(t0_full, t0_sub)

    obs = _observables(n, edges)
    wls = _workloads(design)
    twirl = design.get("twirl") or []
    if twirl:  # TREX-style baseline: twirled readout, static twirled calibration
        cal = {}
        for m, mask in enumerate(twirl):
            for k, v in flip_counts(rec0["counts"][f"twcal:{m}"], mask, n).items():
                cal[k] = cal.get(k, 0) + v
        cb, cw = counts_to_arrays(cal, n)
        cal_marg = {S: marginal_counts(cb, cw, S) for S in obs}

    rows, det = [], []
    for rec in recs:
        t = rec["t"]
        st = stats_from_counts({r: rec["counts"][f"sent:{r}"] for r in range(ns)}, sentinels, pairs, n)
        preps = {}
        for p in pols:
            view = p.step(t, st)
            preps[p.name] = Prepared(view, rng, R)
            if p.name.startswith("sentinel"):
                det.append({"t": t, "policy": p.name, "inject_on": rec.get("inject_on", False), **p.info()})
        for lab, kind, ideal_fn in wls:
            if lab not in rec["counts"]:
                continue
            bits, w = counts_to_arrays(rec["counts"][lab], n)
            for S in obs:
                Sa = augment(S, pairs)
                marg = marginal_counts(bits, w, Sa)
                ideal = ideal_fn(S)
                for name, prep in preps.items():
                    pt, lo, hi = estimate(marg, Sa, prep, rng, level, n_obs=len(S))
                    rows.append((t, lab, kind, len(S), str(S), name, pt, lo, hi, ideal))
            if kind == "product" and twirl:
                k = lab.split(":")[1]
                agg = {}
                for m, mask in enumerate(twirl):
                    for kk, v in flip_counts(rec["counts"][f"prodtw:{k}:{m}"], mask, n).items():
                        agg[kk] = agg.get(kk, 0) + v
                tb, tw = counts_to_arrays(agg, n)
                for S in obs:
                    pt, lo, hi = _trex(marginal_counts(tb, tw, S), cal_marg[S], S, rng, R, level)
                    rows.append((t, lab, kind, len(S), str(S), "trex", pt, lo, hi, ideal_fn(S)))
    df = pd.DataFrame(rows, columns=["t", "workload", "kind", "weight", "S", "policy",
                                     "est", "lo", "hi", "ideal"])
    df["abs_err"] = (df.est - df.ideal).abs()
    df["covered"] = (df.lo <= df.ideal) & (df.ideal <= df.hi)
    df["width"] = df.hi - df.lo
    return df, pd.DataFrame(det)


def _trex(marg, cal, S, rng, R, level):
    sg = parity_signs(len(S))
    num = float(np.sum(marg / marg.sum() * sg))
    den = float(np.sum(cal / cal.sum() * sg))
    pn = rng.dirichlet(marg.reshape(-1) + 0.5, size=R) @ sg.reshape(-1)
    pd_ = rng.dirichlet(cal.reshape(-1) + 0.5, size=R) @ sg.reshape(-1)
    vals = pn / np.where(np.abs(pd_) < 1e-6, 1e-6, pd_)
    a = (1 - level) / 2
    lo, hi = np.quantile(vals, [a, 1 - a])
    return num / den, float(lo), float(hi)
