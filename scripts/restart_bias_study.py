"""Does restarting the calibration from the alarm batch bias it?

The alarm batch is selected for being extreme. With bank_restart="alarm_batch" its
sentinel counts seed the bank after the restart; with "discard" they calibrate only the
alarm batch's own targets and the bank restarts empty from the next batch. We compare the
two after true alarms (steps) and after false alarms (no drift, with a deliberately
trigger-happy detector so that false alarms are frequent), for the pre-registered SENTINEL
and the certified configuration.

Reported per batch relative to the alarm (k = 0 is the alarm batch): signed bias of the
e1 estimate (estimate minus truth, averaged over qubits), its absolute error, coverage of
the 95% posterior interval for e1, and the calibration-induced error of a mitigated <Z>.

    python scripts/restart_bias_study.py --reps 2000 --out results/restart_bias

With --with-block a fifth rule is added (review request): "discard+block" drops the alarm
batch, as "discard" does, and the next batch carries one extra, independent calibration block
(M0 more sentinel shots), so the restarted calibration uses only data that played no part in
the alarm. Its extra cost is M0 shots per alarm.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from memory_study import N, T, M, M0, ZS, stats  # noqa: E402
from sentinel_rem.mitigate import Prepared, estimate  # noqa: E402
from sentinel_rem.policies import Sentinel  # noqa: E402


def path(scen, rng):
    e0 = rng.uniform(0.005, 0.03, N)
    e1 = rng.uniform(0.015, 0.06, N)
    E0, E1 = np.tile(e0, (T + 1, 1)), np.tile(e1, (T + 1, 1))
    tau = None
    if scen == "step":
        tau = int(rng.integers(6, 19))
        E1[tau:] += 0.08
    elif scen == "step_small":
        tau = int(rng.integers(6, 19))
        E1[tau:] *= 1.6
    return E0, E1, tau


def make(kind, bank, trigger_happy):
    if kind == "sentinel":
        p = Sentinel(N, [], alpha=0.2 if trigger_happy else 0.002, bank_restart=bank)
    else:
        p = Sentinel(N, [], detector="exact", reset_mode="fresh", bank_restart=bank,
                     alpha_run=0.9 if trigger_happy else 0.024)
    p.name = f"{kind}|{bank}"
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=2000)
    ap.add_argument("--out", default="results/restart_bias")
    ap.add_argument("--with-block", action="store_true")
    a = ap.parse_args()
    rng = np.random.default_rng(31)
    rows = []
    for scen in ("step", "step_small", "none"):
        th = scen == "none"
        for rep in range(a.reps):
            E0, E1, tau = path(scen, rng)
            t0_sub = stats(E0[0], E1[0], M0, rng)
            rules = ["alarm_batch", "shrink:0.5", "shrink:0.25", "discard"] + (["discard+block"] if a.with_block else [])
            pols = [make(k, b.split("+")[0], th) for k in ("sentinel", "certified") for b in rules]
            for p_, b in zip(pols, [b for k in ("sentinel", "certified") for b in rules]):
                p_.name = p_.name.split("|")[0] + "|" + b
            for p in pols:
                p.start(t0_sub, t0_sub)
            first = {p.name: None for p in pols}
            for t in range(1, T + 1):
                st = stats(E0[t], E1[t], M, rng)
                st_block = stats(E0[t], E1[t], M + M0, rng) if a.with_block else None
                for p in pols:
                    use = st_block if (p.name.endswith("+block") and first[p.name] == t - 1) else st
                    view = p.step(t, use)
                    if p.info()["alarm"] and first[p.name] is None:
                        first[p.name] = t
                    fa = first[p.name]
                    if fa is None or t - fa > 4:
                        continue
                    L, _ = view.mean()
                    e0h, e1h = L[:, 0, 1], L[:, 1, 0]
                    Ls, _ = view.sample(rng, 200)
                    lo, hi = np.percentile(Ls[:, :, 1, 0], [2.5, 97.5], axis=0)
                    zobs = (1 - E0[t] - E1[t])[:, None] * ZS[None, :] + (E1[t] - E0[t])[:, None]
                    zhat = (zobs - (e1h - e0h)[:, None]) / (1 - e0h - e1h)[:, None]
                    # coverage of the final mitigated-observable intervals: single-qubit <Z>
                    # for true values in ZS, 200 target shots, same estimator as the hardware
                    prep = Prepared(view, rng, 200)
                    hit = []
                    for q in range(N):
                        for z in ZS:
                            p1 = (1 - z) / 2 * (1 - E1[t, q]) + (1 + z) / 2 * E0[t, q]
                            k1 = rng.binomial(200, p1)
                            _, lo_z, hi_z = estimate(np.array([200 - k1, k1], float), [q], prep, rng)
                            hit.append(lo_z <= z <= hi_z)
                    true_alarm = tau is not None and fa >= tau
                    rows.append({"scenario": scen, "rep": rep, "policy": p.name, "k": t - fa,
                                 "alarm": "true" if true_alarm else "false",
                                 "bias_e1": float(np.mean(e1h - E1[t])), "abs_e1": float(np.mean(np.abs(e1h - E1[t]))),
                                 "cover_e1": float(np.mean((lo <= E1[t]) & (E1[t] <= hi))),
                                 "z_err": float(np.abs(zhat - ZS[None, :]).mean()),
                                 "cover_obs": float(np.mean(hit))})
        print(scen, flush=True)
    df = pd.DataFrame(rows)
    o = Path(a.out)
    o.mkdir(parents=True, exist_ok=True)
    df.to_csv(o / "per_batch.csv", index=False)
    s = df.groupby(["scenario", "alarm", "policy", "k"]).agg(
        n=("bias_e1", "size"), bias_e1=("bias_e1", "mean"), abs_e1=("abs_e1", "mean"),
        cover_e1=("cover_e1", "mean"), z_err=("z_err", "mean"),
        cover_obs=("cover_obs", "mean")).reset_index()
    s.to_csv(o / "summary.csv", index=False)
    with pd.option_context("display.width", 200, "display.max_rows", 300):
        print(s.round(4))


if __name__ == "__main__":
    main()
