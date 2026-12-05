"""Number of sentinel circuits vs register size (answers the scaling objection).

Square-lattice patches up to the full 54-qubit Emerald size, plus the real IQM
Garnet coupling map. The count stays at a small constant because a strength-2
covering array on a bounded-degree graph does not grow with n.

    python scripts/sentinel_scaling.py --out results/scaling
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.sentinels import check_cover, covering_sentinels  # noqa: E402


def grid(r, c):
    return [(i * c + j, i * c + j + 1) for i in range(r) for j in range(c - 1)] + \
           [(i * c + j, (i + 1) * c + j) for i in range(r - 1) for j in range(c)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results/scaling")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for r, c in [(2, 2), (2, 3), (2, 4), (3, 4), (4, 4), (4, 5), (5, 6), (6, 8), (6, 9)]:
        e = grid(r, c)
        best = min(len(covering_sentinels(r * c, e, seed=s)) for s in range(5))
        S = covering_sentinels(r * c, e, seed=0)
        assert check_cover(S, e)
        rows.append({"graph": f"square {r}x{c}", "qubits": r * c, "edges": len(e),
                     "sentinels": best, "full_basis_calibration": f"2^{r * c}",
                     "local_calibration": 2})
    try:
        from iqm.qiskit_iqm import IQMFakeGarnet
        b = IQMFakeGarnet()
        e = [tuple(x) for x in b.coupling_map.get_edges()]
        e = sorted({tuple(sorted(x)) for x in e})
        n = b.num_qubits
        best = min(len(covering_sentinels(n, e, seed=s)) for s in range(5))
        rows.append({"graph": "IQM Garnet (full chip)", "qubits": n, "edges": len(e), "sentinels": best,
                     "full_basis_calibration": f"2^{n}", "local_calibration": 2})
    except Exception as ex:  # iqm-client not installed
        print("skipping Garnet:", ex)
    df = pd.DataFrame(rows)
    df.to_csv(out / "sentinel_scaling.csv", index=False)
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
