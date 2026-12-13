"""Session designs for the second hardware programme (docs/PLAN_HW2.md): E8 and E9.

Extends the frozen Design (src/sentinel_rem/acquisition.py) without changing it.

E8, preparation check. Every batch gains two circuits at the sentinel shot count:
  chk:zero  nothing before readout (ideally |0...0>)
  chk:xx    X, barrier, X on every qubit (ideally |0...0> too)
Both are read with the |0> error e0, so P(1|xx) - P(1|zero) is zero under any readout
change and grows with preparation error. The barrier stops the compiler from cancelling
the two X gates. A session either has the usual readout change (inject.mode = "delay") or a
preparation change (inject.mode = "prep"): from the hidden batch on, every X gate in the
sentinels and in chk:xx is followed by RX(delta), an over-rotated X, as a drifting X gate
would be. Product probes and Bell pairs contain no X gate and are unaffected, so after a
preparation change the readout channel the targets see has not changed.

E12, state-dependent readout change (inject.mode = "cflip"). From the hidden batch on, every
circuit runs as a main copy (1 - f of its shots) and a "#flip" copy (f of its shots) with a CX
from a hidden control qubit u to a hidden target q just before readout, so q's bit is XORed
with u's: q's readout error rises by f only when u is in |1>. The coupling (u -> q) is drawn
from the seed and written to injection_sealed.json. The frozen collection code merges the
"#flip" copies into their base labels, as for the frozen localized and pair changes.

E9, application workload. Every batch gains `copies` identical QAOA circuits (p = 1,
MaxCut on the block's coupling graph) with angles fixed in advance from the noiseless
optimum. The ideal values of every one- and two-qubit Z observable are stored in the design.
"""
from __future__ import annotations

import itertools
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.acquisition import Design  # noqa: E402
from sentinel_rem.acquisition import sealed_record as _frozen_sealed_record  # noqa: E402
from sentinel_rem.circuits import _finish  # noqa: E402


def prep_sentinel(bits, delta, inj=None, name="sent"):
    n = len(bits)
    qc = QuantumCircuit(n, n, name=name)
    for q in range(n):
        if bits[q]:
            qc.x(q)
            if delta:
                qc.rx(float(delta), q)
    return _finish(qc, n, inj)


def check_circuit(n, kind, delta=0.0, inj=None, name="chk"):
    qc = QuantumCircuit(n, n, name=name)
    if kind == "xx":
        for q in range(n):
            qc.x(q)
            if delta:
                qc.rx(float(delta), q)
        qc.barrier()
        for q in range(n):
            qc.x(q)
            if delta:
                qc.rx(float(delta), q)
    return _finish(qc, n, inj)


# ---------------------------------------------------------------- QAOA
def qaoa_circuit(n, edges, gamma, beta, inj=None, name="qaoa"):
    qc = QuantumCircuit(n, n, name=name)
    qc.h(range(n))
    for i, j in edges:
        qc.cx(i, j)
        qc.rz(2 * gamma, j)
        qc.cx(i, j)
    qc.rx(2 * beta, range(n))
    return _finish(qc, n, inj)


def _unitary_part(n, edges, gamma, beta):
    qc = QuantumCircuit(n)
    qc.h(range(n))
    for i, j in edges:
        qc.cx(i, j)
        qc.rz(2 * gamma, j)
        qc.cx(i, j)
    qc.rx(2 * beta, range(n))
    return qc


def z_expectations(n, edges, gamma, beta):
    """Exact <Z_S> for every single qubit and every edge (qiskit little-endian)."""
    p = np.abs(Statevector(_unitary_part(n, edges, gamma, beta)).data) ** 2
    idx = np.arange(2 ** n)
    bits = ((idx[:, None] >> np.arange(n)) & 1).astype(int)
    z = 1 - 2 * bits
    out = {}
    for S in [(q,) for q in range(n)] + [tuple(e) for e in edges]:
        out[str(tuple(int(s) for s in S))] = float(np.sum(p * np.prod(z[:, list(S)], axis=1)))
    return out


def cut_value(zz: dict, edges):
    return float(sum((1 - zz[str(tuple(int(s) for s in e))]) / 2 for e in edges))


def max_cut(n, edges):
    best = 0
    for b in itertools.product([0, 1], repeat=n):
        best = max(best, sum(b[i] != b[j] for i, j in edges))
    return best


def best_angles(n, edges, grid=61):
    g = np.linspace(0, np.pi, grid)
    bta = np.linspace(0, np.pi / 2, grid)
    best = (-1, 0, 0)
    for gamma in g:
        for beta in bta:
            c = cut_value(z_expectations(n, edges, gamma, beta), edges)
            if c > best[0]:
                best = (c, gamma, beta)
    return float(best[1]), float(best[2])


def hidden_coupling(design) -> tuple:
    """Directed coupling (control u, target q) of the state-dependent change; drawn from the seed."""
    edges = sorted(tuple(sorted(e)) for e in design.edges)
    rng = np.random.default_rng(design.seed + 103)
    a, b = edges[int(rng.integers(len(edges)))]
    return (a, b) if rng.integers(2) == 0 else (b, a)


def with_cx_before_readout(qc: QuantumCircuit, u: int, q: int) -> QuantumCircuit:
    out = QuantumCircuit(*qc.qregs, *qc.cregs, name=qc.name + "cf")
    meas = []
    for ins in qc.data:
        if ins.operation.name == "measure":
            meas.append(ins)
        else:
            out.append(ins)
    out.barrier()
    out.cx(u, q)
    out.barrier()
    for ins in meas:
        out.append(ins)
    return out


def sealed_record2(design, tau) -> dict:
    """The frozen sealed record, plus the hidden coupling of a state-dependent change."""
    rec = _frozen_sealed_record(design, tau)
    if design.inject.get("mode") == "cflip":
        rec["coupling"] = list(hidden_coupling(design))
    return rec


@dataclass
class Design2(Design):
    check: bool = False
    qaoa: dict = field(default_factory=lambda: {"enabled": False})
    qaoa_angles: list = field(default_factory=list)
    qaoa_ideal: dict = field(default_factory=dict)
    qaoa_maxcut: int = 0

    def build(self):
        super().build()
        if self.qaoa.get("enabled"):
            e = [tuple(x) for x in self.edges]
            gamma, beta = best_angles(self.n, e)
            self.qaoa_angles = [gamma, beta]
            self.qaoa_ideal = z_expectations(self.n, e, gamma, beta)
            self.qaoa_maxcut = max_cut(self.n, e)
        return self

    def _inj(self, inject_on):
        """The delay settings the frozen code would use for this batch, or None."""
        if not self.inject.get("enabled") or not inject_on or self.inject.get("mode") == "prep":
            return None
        inj = dict(self.inject, on=True)
        if isinstance(inject_on, dict):
            inj.update(inject_on)
        if not isinstance(inj.get("qubits"), list):
            inj.pop("qubits", None)
        return inj

    def batch_jobs(self, inject_on):
        if self.inject.get("enabled") and self.inject.get("mode") == "cflip" and inject_on:
            f = float(self.inject.get("fraction", 0.1))
            u, q = hidden_coupling(self)
            base = self.batch_jobs(False)
            out = [(lab, qc, int(round(sh * (1 - f)))) for lab, qc, sh in base]
            out += [(f"{lab}#flip", with_cx_before_readout(qc, u, q), int(round(sh * f))) for lab, qc, sh in base]
            return out
        prep_on = self.inject.get("enabled") and self.inject.get("mode") == "prep" and bool(inject_on)
        jobs = Design.batch_jobs(self, False if prep_on else inject_on)
        inj = self._inj(inject_on)
        delta = float(self.inject.get("delta", 0.0)) if prep_on else 0.0
        if prep_on:
            jobs = [(lab, prep_sentinel(self.sentinels[int(lab.split(":")[1])], delta, None,
                                        name=f"sent{lab.split(':')[1]}"), sh)
                    if lab.startswith("sent:") else (lab, qc, sh) for lab, qc, sh in jobs]
        if self.check:
            jobs.append(("chk:zero", check_circuit(self.n, "zero", 0.0, inj, name="chkzero"), self.sentinel_shots))
            jobs.append(("chk:xx", check_circuit(self.n, "xx", delta, inj, name="chkxx"), self.sentinel_shots))
        if self.qaoa.get("enabled"):
            gamma, beta = self.qaoa_angles
            e = [tuple(x) for x in self.edges]
            for k in range(int(self.qaoa.get("copies", 2))):
                jobs.append((f"qaoa:{k}", qaoa_circuit(self.n, e, gamma, beta, inj, name=f"qaoa{k}"), self.shots))
        return jobs
