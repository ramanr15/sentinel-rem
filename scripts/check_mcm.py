"""Does the device run mid-circuit measurements the way E15 needs? (docs/PLAN_HW3.md)

Step 1 (free): compile a test circuit for block E and show whether it keeps two
measurements of the spectator.
Step 2 (about 1 credit, only with --run): run it with 500 shots. The circuit prepares the
first qubit of block E in |1>, measures it into the extra "mid" bit, applies X, and measures
all qubits. If mid-circuit measurement works, the result has mid = 1 and a final 0 on that
qubit in most shots (about 90% or more); if the mid-circuit measurement were dropped, the
key would have no mid bit or mid would not track the state.

    python scripts/check_mcm.py --device garnet
    python scripts/check_mcm.py --device garnet --run
"""
import argparse
import json
import os
import sys
from pathlib import Path

from qiskit import ClassicalRegister, QuantumCircuit, QuantumRegister, transpile

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("--device", default="garnet", choices=["garnet", "emerald", "fake-garnet"])
ap.add_argument("--run", action="store_true")
a = ap.parse_args()
layout = json.loads((ROOT / "configs" / "e15_s01.json").read_text())["hardware"]["layout"]

q = QuantumRegister(6, "q")
c = ClassicalRegister(6, "c")
mid = ClassicalRegister(1, "mid")
qc = QuantumCircuit(q, c, mid)
qc.x(0)
qc.barrier()
qc.measure(0, mid[0])
qc.barrier()
qc.x(0)
qc.barrier()
qc.measure(range(6), range(6))

if a.device == "fake-garnet":
    from iqm.qiskit_iqm import IQMFakeGarnet
    be = IQMFakeGarnet()
else:
    if not os.environ.get("IQM_TOKEN"):
        sys.exit("Set IQM_TOKEN first (in this cmd window only).")
    from iqm.qiskit_iqm import IQMProvider
    be = IQMProvider("https://resonance.meetiqm.com", quantum_computer=a.device).get_backend()
tq = transpile(qc, be, initial_layout=layout, optimization_level=1, seed_transpiler=11)
ops = tq.count_ops()
print("compiled operations:", dict(ops))
print("measurements in compiled circuit:", ops.get("measure", 0), "(7 expected: 1 mid-circuit + 6 final)")
if ops.get("measure", 0) != 7:
    sys.exit("The compiler did not keep the mid-circuit measurement. E15 cannot run; paste this output.")
if not a.run:
    print("Compile check passed. Add --run to spend about 1 credit on the 500-shot test.")
    sys.exit(0)
job = be.run(tq, shots=500)
counts = job.result().get_counts()
good = sum(v for k, v in counts.items() if k.split(" ")[0] == "1" and k.replace(" ", "")[-1] == "0")
tot = sum(counts.values())
print("counts (mid bit first):", dict(sorted(counts.items(), key=lambda kv: -kv[1])[:8]))
print(f"mid = 1 and final qubit 0 = 0 in {good} of {tot} shots ({good / tot:.1%})")
print("PASS: mid-circuit measurement works." if good / tot > 0.8 else "FAIL: E15 cannot run as designed. Paste this output.")
