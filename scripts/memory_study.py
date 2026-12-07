"""When does the forgetting bank help? A calibration-tracking study over many drift shapes.

Fast, model-level simulation (no circuits): each batch gives every qubit 400 sentinel shots
per prepared bit, as on the hardware; the initial block gives 800 per bit to the adaptive
policies and the whole calibration budget to static. Every policy is the production class
from sentinel_rem.policies, fed SentinelStats in time order.

Metrics per batch, averaged over qubits and batches:
  * calib_err : |e0_hat - e0| + |e1_hat - e1| of the model used for that batch;
  * z_err     : error of a mitigated single-qubit <Z>, averaged over true <Z> in
                {-1, -0.5, 0, 0.5, 1}, with no target shot noise (isolates calibration);
  * cover_e1  : whether the 95% posterior interval for e1 covers the truth;
  * eff_mem   : the bank's effective memory in batches (SENTINEL variants).

Scenarios (T = 24 batches): none, step, step and recovery, repeated steps, ramp, slow sine,
fast sine, OU wander, telegraph (two-level systems), step on one qubit.

    python scripts/memory_study.py --reps 300 --out results/memory_study
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.model import SentinelStats  # noqa: E402
from sentinel_rem.policies import (FixedForget, Sentinel, StaticMatched, Window,  # noqa: E402
                                   WindowAlarm)

N, T, M, M0 = 6, 24, 400, 800
SCEN = ["none", "step", "step_recover", "repeated", "ramp", "sine_slow", "sine_fast", "ou", "telegraph",
        "step_one"]
ZS = np.array([-1.0, -0.5, 0.0, 0.5, 1.0])


def path(scen, rng):
    e0 = rng.uniform(0.005, 0.03, N)
    e1 = rng.uniform(0.015, 0.06, N)
    E0 = np.tile(e0, (T + 1, 1))
    E1 = np.tile(e1, (T + 1, 1))
    t = np.arange(T + 1)[:, None]
    if scen == "step":
        tau = rng.integers(6, 19)
        E1[tau:] += 0.08
    elif scen == "step_recover":
        a = rng.integers(5, 10)
        b = a + rng.integers(5, 9)
        E1[a:b] += 0.08
    elif scen == "repeated":
        for k, tau in enumerate((6, 12, 18)):
            E1[tau:] += 0.06 if k % 2 == 0 else -0.06
    elif scen == "ramp":
        E1 = E1 + 0.08 * t / T
    elif scen == "sine_slow":
        E1 = E1 * (1 + 0.6 * np.sin(2 * np.pi * t / 12 + rng.uniform(0, 2 * np.pi, N)))
    elif scen == "sine_fast":
        E1 = E1 * (1 + 0.6 * np.sin(2 * np.pi * t / 4 + rng.uniform(0, 2 * np.pi, N)))
    elif scen == "ou":
        x = np.zeros((2, N))
        for s in range(1, T + 1):
            x = 0.85 * x + rng.normal(0, 0.18, (2, N))
            E0[s] = e0 * np.exp(x[0])
            E1[s] = e1 * np.exp(x[1])
    elif scen == "telegraph":
        tls = rng.random(N) < 0.33
        state = np.zeros(N, bool)
        for s in range(1, T + 1):
            state ^= tls & (rng.random(N) < 0.2)
            E1[s] = np.where(state, e1 * 2.5, e1)
    elif scen == "step_one":
        tau = rng.integers(6, 19)
        E1[tau:, rng.integers(N)] += 0.05
    return np.clip(E0, 1e-4, 0.3), np.clip(E1, 1e-4, 0.3)


def stats(e0, e1, m, rng):
    L = np.zeros((N, 2, 2))
    f0, f1 = rng.binomial(m, e0), rng.binomial(m, e1)
    L[:, 0, 1], L[:, 0, 0], L[:, 1, 0], L[:, 1, 1] = f0, m - f0, f1, m - f1
    return SentinelStats(L, np.zeros((0, 4, 4)))


def policies():
    pols = [StaticMatched(N, [])]
    pols += [Window(N, [], W=W) for W in (1, 2, 3, 4, 6, 8, 12)]
    pols += [FixedForget(N, [], lam=lam) for lam in (0.5, 0.7, 0.8, 0.9, 0.95)]
    pols += [WindowAlarm(N, [], W=W) for W in (1, 2, 3, 4, 6, 8, 12)]
    nr = Sentinel(N, [], reset_on_alarm=False)
    pols.append(nr)
    pols.append(Sentinel(N, []))
    cert = Sentinel(N, [], detector="exact", reset_mode="fresh")
    cert.name = "sentinel_certified"
    pols.append(cert)
    return pols


COVER = {"static", "window3", "window3_alarm", "sentinel_noreset", "sentinel", "sentinel_certified"}
LAMS = np.array([1.0, 0.9, 0.7, 0.4])


def eff_memory(weights, since):
    mem = np.where(LAMS < 1, 1 / (1 - np.minimum(LAMS, 0.999)), since)
    return float(np.dot(weights, mem))


def run_one(scen, rng, timing):
    E0, E1 = path(scen, rng)
    t0_sub = stats(E0[0], E1[0], M0, rng)
    t0_full = stats(E0[0], E1[0], M0 + T * M, rng)
    t0_full.local[:, :, :] = t0_full.local  # whole budget for static
    pols = policies()
    for p in pols:
        p.start(t0_full, t0_sub)
    rows = []
    since = {p.name: 1 for p in pols}
    for t in range(1, T + 1):
        st = stats(E0[t], E1[t], M, rng)
        for p in pols:
            t1 = time.perf_counter()
            view = p.step(t, st)
            timing[p.name] = timing.get(p.name, 0.0) + time.perf_counter() - t1
            L, _ = view.mean()
            e0h, e1h = L[:, 0, 1], L[:, 1, 0]
            cal = np.abs(e0h - E0[t]) + np.abs(e1h - E1[t])
            zobs = (1 - E0[t] - E1[t])[:, None] * ZS[None, :] + (E1[t] - E0[t])[:, None]
            zhat = (zobs - (e1h - e0h)[:, None]) / (1 - e0h - e1h)[:, None]
            r = {"t": t, "policy": p.name, "calib_err": cal.mean(), "z_err": np.abs(zhat - ZS[None, :]).mean()}
            if p.name in COVER:
                Ls, _ = view.sample(rng, 200)
                lo, hi = np.percentile(Ls[:, :, 1, 0], [2.5, 97.5], axis=0)
                r["cover_e1"] = float(np.mean((lo <= E1[t]) & (E1[t] <= hi)))
                r["width_e1"] = float(np.mean(hi - lo))
            if p.name.startswith("sentinel") and p.name != "sentinel_noreset":
                info = p.info()
                if info.get("alarm"):
                    since[p.name] = 1
                else:
                    since[p.name] += 1
                r["eff_mem"] = eff_memory(np.array(info["weights"]), since[p.name])
            elif p.name == "sentinel_noreset":
                r["eff_mem"] = eff_memory(np.array(p.info()["weights"]), t + 2)
            rows.append(r)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=300)
    ap.add_argument("--out", default="results/memory_study")
    a = ap.parse_args()
    rng = np.random.default_rng(20261207)
    out, timing = [], {}
    for scen in SCEN:
        for rep in range(a.reps):
            for r in run_one(scen, rng, timing):
                r.update(scenario=scen, rep=rep)
                out.append(r)
        print(scen, flush=True)
    df = pd.DataFrame(out)
    o = Path(a.out)
    o.mkdir(parents=True, exist_ok=True)
    df.groupby(["scenario", "rep", "policy"]).mean(numeric_only=True).reset_index().to_csv(o / "session_means.csv",
                                                                                         index=False)
    n_steps = len(SCEN) * a.reps * T
    pd.Series({k: 1e3 * v / n_steps for k, v in timing.items()}, name="ms_per_batch").to_csv(o / "timing.csv")


if __name__ == "__main__":
    main()
