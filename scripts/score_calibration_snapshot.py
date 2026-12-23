"""Score the planned blocks from a provider calibration snapshot (no credits, no token).

IQM calibration exports list per-qubit readout metrics (metrics.ssro.measure.constant.QB<k>.*,
QB<k> = layout index k-1 + 1). This prints, for every planned block, the mean and maximum
readout error (1 - fidelity, the quantity scripts/pick_layout.py ranks on) and each qubit's
P(0|1), and flags blocks above the guard's 0.04 limit. It is a planning aid only: the guard in
scripts/run_guarded.py re-checks the live calibration set at submission.

    python scripts/score_calibration_snapshot.py data/calibration/garnet_2026-12-23T02_55Z.json garnet
"""
import json
import re
import sys

import numpy as np

BLOCKS = {"garnet": {"E": [5, 10, 15, 6, 11, 16]},
          "emerald": {"A": [40, 41, 46, 47, 50, 51], "B": [11, 12, 19, 20, 27, 28],
                      "C": [8, 9, 10, 16, 17, 18], "D": [23, 24, 31, 32, 39, 40]}}

path, dev = sys.argv[1], sys.argv[2]
d = json.load(open(path))
q = {}
for o in d["observations"]:
    m = re.match(r"metrics\.ssro\.measure\.constant\.QB(\d+)\.(fidelity|error_1_to_0|error_0_to_1)$", o["dut_field"])
    if m:
        q.setdefault(int(m.group(1)), {})[m.group(2)] = o["value"]
out = {"snapshot": path, "calibration_set": d.get("describes_id"), "created": d.get("created_timestamp"), "blocks": {}}
for name, lay in BLOCKS[dev].items():
    qs = [i + 1 for i in lay]
    err = [1 - q[k]["fidelity"] if k in q and "fidelity" in q[k] else np.nan for k in qs]
    p01 = [q.get(k, {}).get("error_1_to_0", np.nan) for k in qs]
    mean = float(np.nanmean(err)) if not np.all(np.isnan(err)) else None
    out["blocks"][name] = {"qubits": qs, "readout_err_mean": mean, "readout_err_max": float(np.nanmax(err)),
                           "P01": [round(float(x), 4) for x in p01],
                           "below_guard_limit": bool(mean is not None and mean <= 0.04 and not np.any(np.isnan(err)))}
print(json.dumps(out, indent=1))
