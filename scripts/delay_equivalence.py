"""Does the injected pre-measurement delay act only as a classical readout channel?

How much does T2 dephasing during the 4 us delay affect the phase-sensitive Bell
workload? We evaluate exactly (density matrices) the outcome
distribution of every hardware workload with the delay modelled as
thermal relaxation (T1, T2) on every qubit plus residual ZZ coupling on the
coupled pairs, and compare it with the delay-free distribution pushed through a
classical per-qubit decay matrix A = [[1, 0], [g, 1-g]], g = 1 - exp(-t/T1).

    python scripts/delay_equivalence.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from qiskit import QuantumCircuit
from qiskit.quantum_info import DensityMatrix, Operator, SuperOp
from qiskit_aer.noise import thermal_relaxation_error

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

N = 6
EDGES = [(0, 1), (1, 2), (3, 4), (4, 5), (0, 3), (1, 4), (2, 5)]   # 2x3 block
PAIRS = [(0, 3), (1, 4), (2, 5)]


def workloads(rng):
    th = rng.uniform(0.15 * np.pi, 0.85 * np.pi, N)
    prod = QuantumCircuit(N)
    for q in range(N):
        prod.ry(th[q], q)
    bell = QuantumCircuit(N)
    for i, j in PAIRS:
        bell.h(i)
        bell.cx(i, j)
    ghz = QuantumCircuit(N)
    ghz.h(0)
    for a, b in [(0, 1), (1, 2), (0, 3), (1, 4), (2, 5)]:
        ghz.cx(a, b)
    return {"product": prod, "bell": bell, "ghz": ghz}


def probs_after(qc, T1, T2, t, zz_khz):
    rho = DensityMatrix(qc)
    if t > 0:
        ch = SuperOp(thermal_relaxation_error(T1, T2, t).to_quantumchannel())
        for q in range(N):
            rho = rho.evolve(ch, qargs=[q])
        if zz_khz:
            phi = 2 * np.pi * zz_khz * 1e3 * t * 1e-6       # ZZ phase accumulated during the delay
            zz = QuantumCircuit(2)
            zz.rzz(phi, 0, 1)
            U = Operator(zz)
            for a, b in EDGES:
                rho = rho.evolve(U, qargs=[a, b])
    return np.real(np.diag(rho.data))


def classical_push(p, g):
    A = np.array([[1.0, g], [0.0, 1 - g]])        # column = true bit, row = observed bit
    P = p.reshape([2] * N)
    for ax in range(N):
        P = np.moveaxis(np.tensordot(A, P, axes=([1], [ax])), 0, ax)
    return P.reshape(-1)


def zz_expect(p, i, j):
    idx = np.arange(2 ** N)
    s = (1 - 2 * ((idx >> i) & 1)) * (1 - 2 * ((idx >> j) & 1))
    return float((s * p).sum())


def main():
    rng = np.random.default_rng(7)
    wl = workloads(rng)
    t = 4.0
    print("T1(us) T2(us) ZZ(kHz) | max |P_delay - A.P_0| over outcomes per workload | Bell <ZZ> change")
    for T1, T2, zz in [(30, 20, 0), (30, 5, 0), (21.5, 10, 0), (30, 20, 100), (21.5, 3, 300)]:
        g = 1 - np.exp(-t / T1)
        out = []
        for name, qc in wl.items():
            p0 = probs_after(qc, T1, T2, 0, 0)
            pd_ = probs_after(qc, T1, T2, t, zz)
            out.append(f"{name}={np.abs(pd_ - classical_push(p0, g)).max():.1e}")
            if name == "bell":
                dzz = zz_expect(pd_, 0, 3) - zz_expect(p0, 0, 3)
                pred = zz_expect(classical_push(p0, g), 0, 3) - zz_expect(p0, 0, 3)
        print(f"{T1:5} {T2:5} {zz:6} | {'  '.join(out)} | dZZ={dzz:+.4f} (classical {pred:+.4f})")


if __name__ == "__main__":
    main()
