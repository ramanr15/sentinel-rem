"""Engineering design chart for the certified detector (review request).

Production ExactChangeDetector as in scripts/certified_scaling.py, for n in {6, 16, 54, 150}
qubits (log-threshold log(4n/0.024)), change of P(0|1) by delta in {0.01, 0.02, 0.04, 0.08} on one
or three qubits, m in {100, 200, 400, 800, 1600} shots per split channel and batch. Reports the
probability of detection within seven batches and the mean delay among detected sessions.

    python scripts/design_chart.py [n ...]   (or --combine)
Output: results/design_chart/{chart.csv, shots_for_90.csv}
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from certified_scaling import first_alarm, CHANGE  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "design_chart"
SIMS, DELTAS, SHOTS = 400, (0.01, 0.02, 0.04, 0.08), (100, 200, 400, 800, 1600)


def run(n):
    rng = np.random.default_rng(2000 + n)
    rows = []
    for delta in DELTAS:
        for m in SHOTS:
            fa = np.array([[first_alarm(rng, delta, m, 4 * n) for _ in range(6)] for _ in range(SIMS)])
            for q in (1, 3):
                first = fa[:, :2 * q].min(axis=1)
                hit = (first >= CHANGE) & (first <= CHANGE + 6)
                rows.append({"n": n, "delta": delta, "shots": m, "qubits_changed": q, "detect_within_7": hit.mean(),
                             "mean_delay": float((first[hit] - CHANGE).mean()) if hit.any() else np.nan,
                             "sentinel_shots_per_batch": 4 * m})
            print(n, delta, m, flush=True)
    return rows


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    a = sys.argv[1:]
    if a != ["--combine"]:
        for n in ([int(x) for x in a] or [6, 16, 54, 150]):
            pd.DataFrame(run(n)).to_csv(OUT / f"chart_n{n}.csv", index=False)
    df = pd.concat([pd.read_csv(p) for p in sorted(OUT.glob("chart_n*.csv"))], ignore_index=True)
    df.to_csv(OUT / "chart.csv", index=False)
    rows = []
    for (n, d, q), g in df.groupby(["n", "delta", "qubits_changed"]):
        ok = g[g.detect_within_7 >= 0.9].shots
        rows.append({"n": n, "delta": d, "qubits_changed": q, "shots_for_90": int(ok.min()) if len(ok) else ">1600"})
    s = pd.DataFrame(rows)
    s.to_csv(OUT / "shots_for_90.csv", index=False)
    print(s.pivot_table(index=["qubits_changed", "delta"], columns="n", values="shots_for_90", aggfunc="first"))
