"""Correlated (state-dependent) readout crosstalk: when is the local model safe?

Shot-level simulation of the hardware session layout (2x3 block, 4 sentinels, 2
product probes, 12 batches, 200 shots), so every policy runs through the same code as
on hardware. Readout: per-qubit flip rates (e0 in [0.005,0.03], e1 in [0.015,0.06]) plus
state-dependent crosstalk on chosen couplings: the P(0|1) of qubit j rises by `xt` for
each crosstalk neighbour that is in |1>. At a hidden batch tau in 5..8 every e1 rises
by 0.08 (the hardware step). Crosstalk edges are either all couplings in the pair-model
matching ("matched") or the couplings outside it ("unmatched").

    python scripts/correlated_readout_sim.py --reps 20 --out results/correlated_readout
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.evaluate import evaluate_session  # noqa: E402

TEMPLATE = json.loads((ROOT / "runs" / "garnet_s1" / "design.json").read_text())


def sample(bits_prob, e0, e1, xt, xt_edges, shots, rng):
    """bits_prob: P(bit=1) per qubit (product state). Returns counts dict (qiskit order)."""
    n = len(e0)
    true = (rng.random((shots, n)) < bits_prob).astype(np.int8)
    e1_eff = np.tile(e1, (shots, 1))
    for i, j in xt_edges:
        e1_eff[:, j] += xt * true[:, i]
        e1_eff[:, i] += xt * true[:, j]
    flip = np.where(true == 1, rng.random((shots, n)) < e1_eff, rng.random((shots, n)) < e0)
    obs = true ^ flip
    out = {}
    for row in obs:
        k = "".join(str(b) for b in row[::-1])
        out[k] = out.get(k, 0) + 1
    return out


def one(xt, which, seed, cfg):
    rng = np.random.default_rng(seed)
    d = json.loads(json.dumps(TEMPLATE))
    d["bell"], d["seed"] = False, seed
    n, T, shots = d["n"], d["T"], d["shots"]
    edges = [tuple(e) for e in d["edges"]]
    pairs = [tuple(p) for p in d["pairs"]]
    xt_edges = pairs if which == "matched" else [e for e in edges if tuple(sorted(e)) not in {tuple(sorted(p)) for p in pairs}]
    th = rng.uniform(0.15 * np.pi, 0.85 * np.pi, (2, n))
    d["thetas"] = th.tolist()
    e0 = rng.uniform(0.005, 0.03, n)
    e1 = rng.uniform(0.015, 0.06, n)
    tau = int(rng.integers(5, 9))
    S = np.array(d["sentinels"])
    recs = []
    for t in range(T + 1):
        e1t = e1 + (0.08 if t >= tau else 0.0)
        reps = d["c0_blocks"] + T if t == 0 else 1
        counts = {f"sent:{r}": sample(S[r].astype(float), e0, e1t, xt, xt_edges, shots * reps, rng) for r in range(len(S))}
        if t > 0:
            for k in range(2):
                counts[f"prod:{k}"] = sample(np.sin(th[k] / 2) ** 2, e0, e1t, xt, xt_edges, shots, rng)
        recs.append({"t": t, "counts": counts})
    df, det = evaluate_session(d, recs, cfg=cfg, R=100, seed=seed)
    g = df[(df.kind == "product") & (df.t >= tau)]
    rows = []
    for pol, gg in g.groupby("policy"):
        rows.append({"xt": xt, "edges": which, "seed": seed, "policy": pol, "err_post": gg.abs_err.mean(),
                     "coverage_post": gg.covered.mean()})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=20)
    ap.add_argument("--out", default="results/correlated_readout")
    a = ap.parse_args()
    cfg = json.loads((ROOT / "configs" / "iqm_free_tier.json").read_text())
    cfg["policy"]["only_policies"] = ["static", "sentinel", "sentinel_pair", "window3", "unmitigated"]
    rows = []
    for xt in (0.0, 0.02, 0.05, 0.1):
        for which in (("matched", "unmatched") if xt > 0 else ("matched",)):
            for s in range(a.reps):
                rows += one(xt, which, 1000 + s, cfg)
    df = pd.DataFrame(rows)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "raw.csv", index=False)
    g = df.groupby(["xt", "edges", "policy"])[["err_post", "coverage_post"]].mean().unstack("policy")
    g.round(4).to_csv(out / "summary.csv")
    with pd.option_context("display.width", 250):
        print(g.round(4))


if __name__ == "__main__":
    main()
