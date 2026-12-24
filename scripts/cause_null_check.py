"""False attributions of the cause detector when preparation does not change (Corollary 2.2 check).

Per qubit and batch: m shots of the XX pattern and m of the plain-zero pattern. P(1) of the zero
pattern is e0; of the XX pattern, e0 + b(1 - 2 e0) with b the (constant) probability that two X gates
leave the qubit in |1>. Scenarios: constant readout; a step of e0 (readout change of P(1|0)); a step
of e1 (no effect on either pattern). Preparation b is constant in every scenario, so every cause
alarm is a false attribution. 2000 sessions of 12 batches, six qubits, alpha_c = 0.01.

    python scripts/cause_null_check.py
Output: results/cause_null_check.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.monitor import ExactChangeDetector  # noqa: E402

n, T, N, m = 6, 12, 2000, 200
rows = []
rng = np.random.default_rng(3)
for name, e0a, e0b, b in (("constant readout", 0.015, 0.015, 0.002), ("P(1|0) step 0.015 -> 0.04", 0.015, 0.04, 0.002),
                          ("constant, larger prep error", 0.015, 0.015, 0.01), ("P(1|0) step, larger prep error", 0.015, 0.04, 0.01)):
    fa = 0
    for _ in range(N):
        det = ExactChangeDetector(n, alpha_run=0.01, reset_mode="fresh", channels=n)
        x = np.zeros((n, 2, 2)); x[:, 0, 0] = 1
        det.seed(x)
        for t in range(1, T + 1):
            e0 = e0a if t < 7 else e0b
            kz = rng.binomial(m, e0, n); kx = rng.binomial(m, e0 + b * (1 - 2 * e0), n)
            x = np.zeros((n, 2, 2)); x[:, 1, 0], x[:, 1, 1], x[:, 0, 0] = kx, kz, 1
            if det.update(x)["alarm"]:
                fa += 1; break
    rows.append({"scenario": name, "false_attribution_rate": fa / N, "bound": 0.01})
    print(rows[-1], flush=True)
pd.DataFrame(rows).to_csv(ROOT / "results" / "cause_null_check.csv", index=False)
