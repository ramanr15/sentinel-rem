"""Model state of every monitored IQM session when both error types are read (post hoc).

The controller's model state (src/sentinel_rem/operating_state.py) uses the neighbourhood effect on
P(0|1) only. This script applies the same rule and tolerance to the effect on P(1|0) as well, from the
same calibration blocks as scripts/operating_states.py, and combines the two: MODEL-INSUFFICIENT if
either is, MODEL-ADEQUATE only if both are, INSUFFICIENT-EVIDENCE otherwise. No frozen file is changed.

    python scripts/assumption_monitor.py && python scripts/model_state_both.py
Output: results/model_state_both.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.bits import counts_to_arrays  # noqa: E402
from sentinel_rem.operating_state import model_state  # noqa: E402
from sentinel_rem.sentinels import crosstalk_estimates  # noqa: E402


def effects(counts, S, edges, n, prep):
    """P(wrong | prepared `prep`) with the neighbour in 1 minus with it in 0, for every directed coupling."""
    arr = {r: counts_to_arrays(c, n) for r, c in counts.items()}
    out = []
    for a, b in edges:
        for q, nb in ((a, b), (b, a)):
            k, m = np.zeros(2), np.zeros(2)
            for r, s in enumerate(S):
                if s[q] == prep:
                    bits, w = arr[r]
                    k[s[nb]] += w[bits[:, q] != prep].sum()
                    m[s[nb]] += w.sum()
            if m.min() > 0:
                p = k / m
                out.append({"qubit": q, "neighbour": nb, "x": p[1] - p[0], "se": float(np.sqrt((p * (1 - p) / m).sum()))})
    return out


def combine(a, b):
    if "MODEL-INSUFFICIENT" in (a, b):
        return "MODEL-INSUFFICIENT"
    return "MODEL-ADEQUATE" if a == b == "MODEL-ADEQUATE" else "INSUFFICIENT-EVIDENCE"


rows = []
for run in pd.read_csv(ROOT / "results" / "assumption_monitor.csv").run:
    d, recs = load_records(ROOT / "runs" / run)
    S, E, n = d["sentinels"], [tuple(e) for e in d["edges"]], d["n"]
    c = {r: dict(recs[0]["counts"][f"sent:{r}"]) for r in range(len(S))}
    e1, e0 = effects(c, S, E, n, 1), effects(c, S, E, n, 0)
    ref = crosstalk_estimates(c, S, E, n)                       # the frozen estimator, for P(0|1)
    assert np.allclose(sorted(x["x"] for x in ref), sorted(x["x"] for x in e1))
    s1, s0 = model_state(e1)[0], model_state(e0)[0]
    rows.append({"run": run, "state_P01": s1, "state_P10": s0, "state_both": combine(s1, s0),
                 "max_effect_P01": round(max(abs(x["x"]) for x in e1), 4),
                 "max_effect_P10": round(max(abs(x["x"]) for x in e0), 4)})
o = pd.DataFrame(rows)
o.to_csv(ROOT / "results" / "model_state_both.csv", index=False)
print(o.to_string(index=False))
print("\nP(0|1) only:", o.state_P01.value_counts().to_dict(), "\nboth:       ", o.state_both.value_counts().to_dict())
