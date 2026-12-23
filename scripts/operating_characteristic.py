"""Operating characteristic of S-CERT on a six-qubit block (review request).

Production ExactChangeDetector, fresh restarts, 24 split channels (alpha_run = 0.024), base rate
0.03, change at batch 7 of 13. Grid: change in P(0|1) of 0.01 to 0.08 on 1, 2, 3 or 6 qubits (2, 4,
6 or 12 split channels), 200 to 1600 shots per split channel and batch; 400 sessions per cell.
Reports the probability of detection within seven batches, the median and 90th-percentile delay
among detected sessions, and the sentinel shots per batch (4 m). A separate run of 2000 change-free
sessions with all 24 channels gives the empirical false-alarm probability per session at each m.

    python scripts/operating_characteristic.py grid|null|--combine
Output: results/operating_characteristic/{grid.csv, null.csv}
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from certified_scaling import first_alarm, CHANGE, T  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "results" / "operating_characteristic"
DELTAS, SHOTS, QUBITS, SIMS = (0.01, 0.02, 0.04, 0.06, 0.08), (200, 400, 800, 1600), (1, 2, 3, 6), 400


def grid():
    rng = np.random.default_rng(31)
    rows = []
    for d in DELTAS:
        for m in SHOTS:
            fa = np.array([[first_alarm(rng, d, m, 24) for _ in range(12)] for _ in range(SIMS)])
            for q in QUBITS:
                first = fa[:, :2 * q].min(axis=1)
                hit = (first >= CHANGE) & (first <= CHANGE + 6)
                dl = first[hit] - CHANGE
                rows.append({"delta": d, "shots": m, "qubits": q, "detect_within_7": hit.mean(),
                             "median_delay": float(np.median(dl)) if hit.any() else np.nan,
                             "p90_delay": float(np.percentile(dl, 90)) if hit.any() else np.nan,
                             "sentinel_shots_per_batch": 4 * m})
            print(d, m, flush=True)
    pd.DataFrame(rows).to_csv(OUT / "grid.csv", index=False)


def null():
    rng = np.random.default_rng(37)
    rows = []
    for m in SHOTS:
        n = 2000 if m <= 400 else 600
        fa = np.array([[first_alarm(rng, 0.0, m, 24) for _ in range(24)] for _ in range(n)])
        k = int(np.isfinite(fa.min(axis=1)).sum())
        rows.append({"shots": m, "sessions": n, "sessions_with_false_alarm": k, "rate": k / n,
                     "upper95_one_sided": 1 - 0.05 ** (1 / n) if k == 0 else np.nan, "bound": 0.024})
        print(m, k, flush=True)
    pd.DataFrame(rows).to_csv(OUT / "null.csv", index=False)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    {"grid": grid, "null": null}[sys.argv[1]]()
