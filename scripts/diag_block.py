"""Why does a block fail to compile today? Lists, for each qubit of a config's layout, whether
the backend can measure it and run gates on it, plus the live calibration set. No credits.

    python scripts/diag_block.py --config configs/p2_m01.json

"HighLevelSynthesis is unable to synthesize measure" means at least one layout qubit has
no measurement in today's calibration; this names it.
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("--config", required=True)
a = ap.parse_args()
if not os.environ.get("IQM_TOKEN"):
    sys.exit("Set IQM_TOKEN first (in this cmd window only).")
cfg = json.loads(Path(a.config).read_text())
hw = cfg["hardware"]
from iqm.qiskit_iqm import IQMProvider  # noqa: E402

be = IQMProvider(hw.get("url", "https://resonance.meetiqm.com"), quantum_computer=hw["quantum_computer"]).get_backend()
client = getattr(be, "client", None) or getattr(be, "_client", None)
try:
    print("calibration set:", client.get_dynamic_quantum_architecture().calibration_set_id)
except Exception as e:
    print("calibration set: unknown", type(e).__name__)
tg = be.target
print("backend qubits:", tg.num_qubits)
bad = []
for i in hw["layout"]:
    name = be.index_to_qubit_name(i) if hasattr(be, "index_to_qubit_name") else f"index {i}"
    m = tg.instruction_supported("measure", (i,))
    g = any(tg.instruction_supported(op, (i,)) for op in tg.operation_names if op not in ("measure", "barrier", "delay", "reset", "cz", "move", "id"))
    print(f"  layout index {i:2d} ({name}): measure={m}  1q gate={g}")
    if not (m and g):
        bad.append(name)
print("\nAll six qubits usable today." if not bad else f"\nNot usable today: {', '.join(map(str, bad))}. Paste this to Claude.")
