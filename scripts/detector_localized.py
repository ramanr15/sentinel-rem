"""Detection delay for localized and gradual readout drift.

Sentinel counts are binomial draws from the readout channel (sentinels have no
two-qubit gates), so detection can be studied exactly without a circuit
simulator. Per-qubit rates follow the simulation study (e0 in [0.005,0.03],
e1 in [0.015,0.06]); every channel row gets m=400 sentinel shots per batch as on
hardware (4 sentinels x 200 shots, each row prepared in half of them), and the
seed block has 800 shots per row (C0 = 2 blocks). T = 12 batches, change at
batch 6 (7 post-change batches). Both detectors are run on the same counts.

    python scripts/detector_localized.py --reps 400 --out results/detector_localized
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.monitor import ExactChangeDetector, SRDetector  # noqa: E402

T, TAU, M, M0 = 12, 6, 400, 800


def scenario_rates(name, n, rng):
    e0 = rng.uniform(0.005, 0.03, n)
    e1 = rng.uniform(0.015, 0.06, n)
    E0 = np.tile(e0, (T + 1, 1))
    E1 = np.tile(e1, (T + 1, 1))
    q = rng.integers(n)
    if name == "none":
        pass
    elif name == "all_+0.08":                      # hardware-like global step
        E1[TAU:] += 0.08
    elif name.startswith("one_+"):                 # one qubit, additive jump in e1
        E1[TAU:, q] += float(name.split("+")[1])
    elif name == "one_x2":                         # one qubit, TLS-like doubling of e1
        E1[TAU:, q] *= 2.0
    elif name == "one_e0_+0.02":                   # one qubit, |0> row (e.g. thermal population)
        E0[TAU:, q] += 0.02
    elif name == "ramp_all_0.08":                  # gradual: linear ramp to +0.08 at T
        for t in range(TAU, T + 1):
            E1[t] += 0.08 * (t - TAU + 1) / (T - TAU + 1)
    elif name == "ramp_one_0.08":
        for t in range(TAU, T + 1):
            E1[t, q] += 0.08 * (t - TAU + 1) / (T - TAU + 1)
    else:
        raise ValueError(name)
    return np.clip(E0, 1e-4, 0.4), np.clip(E1, 1e-4, 0.4)


def local(e0, e1, m, rng):
    n = len(e0)
    L = np.zeros((n, 2, 2))
    f0, f1 = rng.binomial(m, e0), rng.binomial(m, e1)
    L[:, 0, 1], L[:, 0, 0], L[:, 1, 0], L[:, 1, 1] = f0, m - f0, f1, m - f1
    return L


def run(name, n, rng):
    E0, E1 = scenario_rates(name, n, rng)
    seed = local(E0[0], E1[0], M0, rng)
    dets = {"sr": SRDetector(n, alpha=0.002, warmup=2), "exact": ExactChangeDetector(n, alpha_run=0.024)}
    for d in dets.values():
        d.seed(seed.copy())
    alarms = {k: [] for k in dets}
    for t in range(1, T + 1):
        L = local(E0[t], E1[t], M, rng)
        for k, d in dets.items():
            if d.update(L.copy())["alarm"]:
                alarms[k].append(t)
    return alarms


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=400)
    ap.add_argument("--out", default="results/detector_localized")
    a = ap.parse_args()
    rng = np.random.default_rng(20261205)
    scen = ["none", "all_+0.08", "one_+0.08", "one_+0.04", "one_+0.02", "one_x2",
            "one_e0_+0.02", "ramp_all_0.08", "ramp_one_0.08"]
    rows = []
    for n in (6, 16, 54, 150):
        for s in scen:
            for r in range(a.reps):
                al = run(s, n, rng)
                for k, ts in al.items():
                    pre = [t for t in ts if t < TAU]
                    post = [t for t in ts if t >= TAU]
                    rows.append({"n": n, "scenario": s, "detector": k, "rep": r,
                                 "false_alarm": len(pre) > 0 if s != "none" else len(ts) > 0,
                                 "detected": (len(post) > 0) if s != "none" else np.nan,
                                 "delay": (post[0] - TAU) if post else np.nan})
    df = pd.DataFrame(rows)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "raw.csv", index=False)
    g = df.groupby(["scenario", "n", "detector"]).agg(
        detected=("detected", "mean"), mean_delay=("delay", "mean"),
        median_delay=("delay", "median"), false_alarm=("false_alarm", "mean")).reset_index()
    g.to_csv(out / "summary.csv", index=False)
    with pd.option_context("display.width", 200, "display.max_rows", 200):
        print(g.round(3))


if __name__ == "__main__":
    main()
