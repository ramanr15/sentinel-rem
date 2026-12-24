"""Variance-weighted false-alarm budget for heterogeneous devices (review request: recover
sensitivity on noisy qubits without losing the guarantee).

The certified threshold log(C/alpha) splits the false-alarm budget alpha equally over the C split
channels (a union bound). Any split alpha * w_c with sum w_c = 1, fixed before monitoring, keeps the
same bound: P(any false alarm) <= sum_c alpha w_c = alpha. On a heterogeneous device the noisy
channels need the most evidence, so giving them more of the budget trades a little power on quiet
channels for a lot on noisy ones. Here w_c is proportional to p_c (1 - p_c) ** gamma, with p_c the
provider's published assignment error for that channel (external to the sentinel data, so the
weights are fixed before monitoring), gamma in {0 (uniform), 1, 2}.

Whole devices at the provider-measured rates (as scripts/scaling_heterogeneous.py), C = 4n, one
qubit's P(0|1) raised at batch 9 of 24, the median or the noisiest qubit.

    python scripts/weighted_thresholds.py --garnet FILE --emerald FILE
Output: results/weighted_thresholds/results.csv
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "scripts"))
from sentinel_rem.monitor import ExactChangeDetector  # noqa: E402
import scaling_heterogeneous as sh  # noqa: E402

ALPHA, T, TAU = 0.024, 24, 9


def run(base, m, q_change, delta, logthr, rng):
    C = base.size; rows = C // 2; n = C // 4
    R = np.tile(base, (T + 1, 1))
    if q_change is not None:
        for c in (2 * q_change + 1, 2 * (q_change + n) + 1):
            R[TAU:, c] += delta
    det = ExactChangeDetector(rows, alpha_run=1e-300, reset_mode="fresh", channels=C)
    def loc(k, mm):
        x = np.zeros((rows, 2, 2)); k2 = k.reshape(rows, 2)
        x[:, 0, 1], x[:, 0, 0] = k2[:, 0], mm - k2[:, 0]
        x[:, 1, 0], x[:, 1, 1] = k2[:, 1], mm - k2[:, 1]
        return x
    det.seed(loc(rng.binomial(2 * m, base), 2 * m))
    for t in range(1, T + 1):
        det.update(loc(rng.binomial(m, np.clip(R[t], 0, 1)), m))
        if (det.log_stat().reshape(-1) >= logthr).any():
            return t
    return np.inf


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--garnet", required=True); ap.add_argument("--emerald", required=True)
    a = ap.parse_args()
    g, e = sh.from_export(a.garnet), sh.from_export(a.emerald)
    rows = []
    for dname, (rates, qubits) in {"Garnet (20)": (g, sorted(g)), "Emerald (54)": (e, sorted(e))}.items():
        base, p01 = sh.device_rates(rates, qubits)
        order = np.argsort(p01); targets = {"median": int(order[len(order) // 2]), "noisiest": int(order[-1])}
        var = base * (1 - base)
        for gamma in (0, 1, 2):
            w = var ** gamma; w = w / w.sum()
            logthr = np.log(1 / (ALPHA * w))
            for m in (200, 400):
                rng = np.random.default_rng(900 + len(qubits) + m + gamma)
                null = np.array([run(base, m, None, 0, logthr, rng) for _ in range(300)])
                for delta in (0.04, 0.08):
                    for tn, tq in targets.items():
                        fa = np.array([run(base, m, tq, delta, logthr, rng) for _ in range(200)])
                        hit = (fa >= TAU) & (fa <= TAU + 6)
                        rows.append({"device": dname, "gamma": gamma, "m": m, "delta": delta, "changed": tn,
                                     "p01_changed": round(float(p01[tq]), 4),
                                     "thr_changed_channel": round(float(logthr[2 * tq + 1]), 2),
                                     "fa_null": float(np.isfinite(null).mean()),
                                     "early": float((fa < TAU).mean()), "detect_within_7": float(hit.mean()),
                                     "delay": float((fa[hit] - TAU).mean()) if hit.any() else np.nan})
                        print(rows[-1], flush=True)
    out = ROOT / "results" / "weighted_thresholds"; out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out / "results.csv", index=False)


if __name__ == "__main__":
    main()
