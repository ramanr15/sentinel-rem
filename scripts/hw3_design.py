"""Session design for programme 3 (docs/PLAN_HW3.md): E15, a mid-circuit measurement stimulus.

Extends Design2 (scripts/hw2_design.py) without changing it.

E15 (inject.mode = "mcm"). From the hidden batch on, every circuit measures one hidden
spectator qubit u an extra time, just before the final readout of all qubits, into a
separate one-bit classical register "mid". All our observables are Z-type, so a Z
measurement of u does not change their ideal values. What it can change is physical: driving
u's readout resonator can cause measurement-induced transitions on u and readout crosstalk
on its neighbours, and every qubit idles for the length of u's readout, which adds some
relaxation. The analysis separates these by pattern: relaxation from idling raises P(0|1) on
all qubits alike, while measurement-induced effects concentrate on u and its neighbours and
can raise P(1|0), which relaxation cannot.

The frozen bit parser (src/sentinel_rem/bits.py) keeps the last n characters of a count key,
which are the main register's bits, so the extra "mid" bit is ignored by every frozen analysis.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from qiskit import ClassicalRegister, QuantumCircuit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from hw2_design import Design2, sealed_record2  # noqa: E402


def hidden_spectator(design) -> int:
    rng = np.random.default_rng(design.seed + 107)
    return int(rng.integers(design.n))


def with_mid_measurement(qc: QuantumCircuit, u: int) -> QuantumCircuit:
    mid = ClassicalRegister(1, "mid")
    out = QuantumCircuit(*qc.qregs, *qc.cregs, mid, name=qc.name + "m")
    meas = []
    for ins in qc.data:
        if ins.operation.name == "measure":
            meas.append(ins)
        else:
            out.append(ins)
    out.barrier()
    out.measure(u, mid[0])
    out.barrier()
    for ins in meas:
        out.append(ins)
    return out


def sealed_record3(design, tau) -> dict:
    rec = sealed_record2(design, tau)
    if design.inject.get("mode") == "mcm":
        rec["spectator"] = hidden_spectator(design)
    return rec


@dataclass
class Design3(Design2):
    def batch_jobs(self, inject_on):
        if self.inject.get("enabled") and self.inject.get("mode") == "mcm" and inject_on:
            u = hidden_spectator(self)
            return [(lab, with_mid_measurement(qc, u), sh) for lab, qc, sh in Design2.batch_jobs(self, False)]
        return Design2.batch_jobs(self, inject_on)
