"""Operating state of every monitored hardware session (review request 4.2, 4.8).

Statistical axis from results/assumption_monitor.csv (checks D1-D3 on pre-change batches);
model axis from the neighbourhood effects in the session's calibration block (record 0), by
src/sentinel_rem/operating_state.py. Neither depends on a session's mitigation result.

    python scripts/assumption_monitor.py && python scripts/operating_states.py
Output: results/operating_states.csv
"""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.operating_state import model_state, statistical_state  # noqa: E402
from sentinel_rem.sentinels import crosstalk_estimates  # noqa: E402

mon = pd.read_csv(ROOT / "results" / "assumption_monitor.csv")
rows = []
for r in mon.itertuples():
    d, recs = load_records(ROOT / "runs" / r.run)
    S, E = d["sentinels"], [tuple(e) for e in d["edges"]]
    c = {k: dict(recs[0]["counts"][f"sent:{k}"]) for k in range(len(S))}
    eff = crosstalk_estimates(c, S, E, d["n"])
    ms, flagged = model_state(eff)
    rows.append({"run": r.run, "statistical_state": statistical_state(r.D1_homogeneity, r.D2_serial, r.D3_range_stop),
                 "model_state": ms, "flagged_qubits": " ".join(map(str, flagged)),
                 "max_effect": round(max(abs(e["x"]) for e in eff), 4),
                 "max_se": round(max(e["se"] for e in eff), 4)})
out = pd.DataFrame(rows)
out.to_csv(ROOT / "results" / "operating_states.csv", index=False)
print(out.to_string(index=False))
print(pd.crosstab(out.statistical_state, out.model_state, margins=True))
