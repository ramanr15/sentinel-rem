"""Whole-device monitoring with measured, heterogeneous readout rates (review request 4.7).

Every earlier scaling study used one base rate, 0.03, for every channel. Here each qubit keeps
the rates the provider measured for it: P(1|0) for its prepare-0 channels and P(0|1) for its
prepare-1 channels, from one calibration export per device (Garnet set d46ea140, 20 qubits;
Emerald set 023d35ff, 54 qubits; the six-qubit case is Garnet block E). The whole device is
monitored with the four-circuit construction and split channels, C = 4n, so a session sees every
qubit at once. One qubit's P(0|1) rises by DELTA at batch 9 of 24: the qubit with the median
P(0|1) or the one with the highest. Methods (implementations of scripts/method_comparison.py):

  S-CERT        certified, block restart, threshold log(C/0.024) from the channel count
  S-CERT-local  certified, channel-local restart (Cor. 3.2)
  CUSUM         plug-in CUSUM, threshold tuned as deployed: at six qubits, homogeneous rate 0.03,
                2.4% of change-free sessions with an alarm
  CUSUM-retuned the same CUSUM re-tuned on change-free sessions of this device's own rates

Reported per device, shots m, DELTA and changed qubit: fa_null (change-free sessions with any
alarm), false alarms per changing session, detection within 7 batches, mean delay, accumulated
calibration error with the bank (x 1e3), and sentinel shots per batch (4 m at every size).

The provider's exports are not distributed (docs/REPRODUCE.md section 6). Give them with
--garnet and --emerald; without them the script draws each device's rates from the quantiles in
results/scaling_heterogeneous/rate_quantiles.json, which is all that is committed.

    python scripts/scaling_heterogeneous.py [--garnet FILE --emerald FILE]
Output: results/scaling_heterogeneous/{results.csv, rate_quantiles.json}
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import method_comparison as mc  # noqa: E402

OUT = ROOT / "results" / "scaling_heterogeneous"
TAU, ALPHA = 9, 0.024
mc.TAU1, mc.TAU2, mc.T = TAU, 10 ** 6, 24
BLOCK_E = [5, 6, 10, 11, 15, 16]
QS = (0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0)


def from_export(path):
    obs = json.loads(Path(path).read_text())["observations"]
    r = {}
    for o in obs:
        f = o["dut_field"]
        if ".ssro.measure.constant." not in f or o.get("invalid") or o["value"] is None:
            continue
        qb, key = f.split(".")[-2], f.split(".")[-1]
        if key in ("error_0_to_1", "error_1_to_0"):
            r.setdefault(int(qb[2:]) - 1, {})[key] = float(o["value"])
    q = sorted(k for k, v in r.items() if len(v) == 2)
    return {i: (r[i]["error_0_to_1"], r[i]["error_1_to_0"]) for i in q}


def from_quantiles(qd, n, rng):
    u = np.sort(rng.uniform(size=n))
    p10 = np.interp(u, QS, qd["p10"]); p01 = np.interp(rng.permutation(u), QS, qd["p01"])
    return {i: (float(a), float(b)) for i, (a, b) in enumerate(zip(p10, p01))}


def device_rates(rates, qubits):
    """Channel rates, layout of method_comparison.counts: row r = qubit r % n, (prep0, prep1)."""
    p10 = np.array([rates[q][0] for q in qubits]); p01 = np.array([rates[q][1] for q in qubits])
    n = len(qubits)
    base = np.empty(4 * n)
    for row in range(2 * n):
        base[2 * row], base[2 * row + 1] = p10[row % n], p01[row % n]
    return np.clip(base, 1e-3, 0.45), p01


def sessions(rng, base, m, N, q_change, delta):
    C = base.size; n = C // 4
    R = np.tile(base, (mc.T + 1, 1))
    if q_change is not None:
        changed = [2 * q_change + 1, 2 * (q_change + n) + 1]
        for c in changed:
            R[TAU:, c] += delta
        # put the two changed channels first: method_comparison.run_local counts an alarm on
        # channels 0 and 1 as true after the change; every detector treats channels independently
        perm = changed + [c for c in range(C) if c not in changed]
        R, base = R[:, perm], base[perm]
    for _ in range(N):
        m0 = np.full(C, 2 * m); Mm = np.full((mc.T + 1, C), m)
        yield rng.binomial(m0, base), m0, rng.binomial(Mm, np.clip(R, 0, 1)), Mm, R


def tune(base, N=2000, seed=7):
    rng = np.random.default_rng(seed); s = []
    for k0, m0, K, Mm, R in sessions(rng, base, 200, N, None, 0):
        det = mc.PlugIn(base.size, np.inf, "cusum"); det.reset(k0, m0)
        s.append(max(det.step(K[t], Mm[t]) for t in range(1, mc.T + 1)))
    return float(np.quantile(s, 1 - ALPHA))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--garnet"); ap.add_argument("--emerald")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    qfile = OUT / "rate_quantiles.json"
    rng0 = np.random.default_rng(11)
    if a.garnet and a.emerald:
        g, e = from_export(a.garnet), from_export(a.emerald)
        qd = {dev: {"p10": [float(x) for x in np.quantile([v[0] for v in r.values()], QS)],
                    "p01": [float(x) for x in np.quantile([v[1] for v in r.values()], QS)], "qubits": len(r)}
              for dev, r in (("garnet", g), ("emerald", e))}
        qd["source"] = {"garnet": "calibration set d46ea140", "emerald": "calibration set 023d35ff"}
        qfile.write_text(json.dumps(qd, indent=1) + "\n")
    else:
        qd = json.loads(qfile.read_text())
        g, e = from_quantiles(qd["garnet"], 20, rng0), from_quantiles(qd["emerald"], 54, rng0)
    devices = {"Garnet block E (6)": (g, [q for q in BLOCK_E if q in g]),
               "Garnet (20)": (g, sorted(g)), "Emerald (54)": (e, sorted(e))}
    thr_deployed = mc.null_stats(MAKERS["CUSUM"], 6, 200, 2000, 7)
    thr_deployed = float(np.quantile(thr_deployed, 1 - ALPHA))
    rows = []
    for dname, (rates, qubits) in devices.items():
        base, p01 = device_rates(rates, qubits)
        thr_here = tune(base)
        order = np.argsort(p01)
        targets = {"median": int(order[len(order) // 2]), "highest": int(order[-1])}
        for m in (200, 400):
            for name, h in (("S-CERT", None), ("S-CERT-local", None), ("CUSUM", thr_deployed), ("CUSUM-retuned", thr_here)):
                runner = mc.run_local if name.endswith("-local") else mc.run_alarm
                make = (lambda C, h=h, name=name: MAKERS[name.replace("-retuned", "")](C, h))
                rng = np.random.default_rng(500 + len(qubits) + m)
                fnull = [len(runner(make(base.size), *s, False)[0]) > 0 for s in sessions(rng, base, m, 300, None, 0)]
                for delta in (0.04, 0.08):
                    for tname, tq in targets.items():
                        res = [runner(make(base.size), *s, True) for s in sessions(rng, base, m, 200, tq, delta)]
                        d1 = np.array([min([x for x in r[0] if x >= TAU], default=np.inf) for r in res])
                        hit = d1 <= TAU + 6
                        rows.append({"device": dname, "n": len(qubits), "channels": base.size, "m": m, "method": name,
                                     "delta": delta, "changed_qubit": tname, "p01_changed": round(float(p01[tq]), 4),
                                     "fa_null": float(np.mean(fnull)),
                                     "fa_per_session": float(np.mean([r[1] for r in res])),
                                     "detect_within_7": float(hit.mean()),
                                     "delay": float((d1[hit] - TAU).mean()) if hit.any() else np.nan,
                                     "loss_bank_x1e3": 1e3 * float(np.mean([r[4] for r in res])),
                                     "sentinel_shots_per_batch": 4 * m,
                                     "threshold": "log(C/0.024)" if name.startswith("S-CERT") else round(h, 3)})
                        print(rows[-1], flush=True)
        pd.DataFrame(rows).to_csv(OUT / "results.csv", index=False)


MAKERS = dict(mc.MAKERS)

if __name__ == "__main__":
    main()
