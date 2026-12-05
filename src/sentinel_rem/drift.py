"""Time-varying readout noise for simulation studies.

Readout noise is applied *natively* by Qiskit Aer (per-qubit asymmetric
``ReadoutError`` rebuilt for every batch) together with depolarizing gate noise.
Aer applies multi-qubit readout errors only to multi-qubit measure instructions,
so correlated crosstalk on the matched pairs is added as an explicit shot-level
layer after Aer sampling: qubit i is flipped with probability delta_t when its
partner's (pre-crosstalk) readout is 1, and vice versa. The exact composite
pair matrix is available to the oracle policy.

Scenarios (time index 0 = initial calibration block, 1..T = batches)
  static     : constant rates                                (null / false-alarm check)
  ou         : slow log-rate Ornstein-Uhlenbeck wander
  telegraph  : two-level-system switching of e1 on ~25% of qubits
  step       : abrupt degradation at a hidden change point (e1 x1.8, e0 x1.3)
  step_xt    : step plus a crosstalk jump on the matched pairs
  step_strong: e1 += 0.08, e0 += 0.005 at a hidden change point; mimics the hardware
               injection (a few-microsecond delay before measurement, T1 ~ 30-50 us)
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SCENARIOS = ("static", "ou", "telegraph", "step", "step_xt", "step_strong", "step_one", "step_ramp")


@dataclass
class Trajectory:
    e0: np.ndarray       # (T+1, n) P(read 1 | prep 0)
    e1: np.ndarray       # (T+1, n) P(read 0 | prep 1)
    xt: np.ndarray       # (T+1, m) crosstalk flip probability per matched pair
    change_points: list
    scenario: str


def make_trajectory(n, m, T, scenario, rng) -> Trajectory:
    e0 = rng.uniform(0.005, 0.03, n)
    e1 = rng.uniform(0.015, 0.06, n)
    E0 = np.tile(e0, (T + 1, 1))
    E1 = np.tile(e1, (T + 1, 1))
    XT = np.full((T + 1, m), 0.004)
    cps = []
    if scenario == "ou":
        x = np.zeros((2, n))
        for t in range(1, T + 1):
            x = 0.85 * x + rng.normal(0, 0.18, (2, n))
            E0[t] = e0 * np.exp(x[0])
            E1[t] = e1 * np.exp(x[1])
    elif scenario == "telegraph":
        tls = rng.random(n) < 0.25
        if not tls.any():
            tls[rng.integers(n)] = True
        state = np.zeros(n, bool)
        for t in range(1, T + 1):
            flip = tls & (rng.random(n) < 0.15)
            if flip.any():
                cps.append(t)
            state ^= flip
            E1[t] = np.where(state, e1 * 2.5, e1)
    elif scenario == "step_strong":
        tau = int(rng.integers(T // 3, 2 * T // 3 + 1))
        cps.append(tau)
        E0[tau:] += 0.005
        E1[tau:] += 0.08
    elif scenario in ("step", "step_xt"):
        tau = int(rng.integers(T // 3, 2 * T // 3 + 1))
        cps.append(tau)
        E0[tau:] *= 1.3
        E1[tau:] *= 1.8
        if scenario == "step_xt":
            XT[tau:] = 0.02
    elif scenario == "step_one":
        # localized TLS-like jump: e1 of a single qubit rises by 0.05 at a hidden batch
        tau = int(rng.integers(T // 3, 2 * T // 3 + 1))
        q = int(rng.integers(n))
        cps.append(tau)
        E1[tau:, q] += 0.05
    elif scenario == "step_ramp":
        # gradual drift: e1 of every qubit rises linearly from a hidden batch to +0.08 at T
        tau = int(rng.integers(T // 3, 2 * T // 3 + 1))
        cps.append(tau)
        for t in range(tau, T + 1):
            E1[t] += 0.08 * (t - tau + 1) / (T - tau + 1)
    elif scenario.startswith("inject"):
        # "inject:<de1>:<tau>" mirrors the hardware delay injection at a known batch
        _, de1, tau = scenario.split(":")
        tau = int(tau)
        cps.append(tau)
        E0[tau:] += 0.005
        E1[tau:] += float(de1)
    elif scenario != "static":
        raise ValueError(scenario)
    return Trajectory(np.clip(E0, 1e-4, 0.3), np.clip(E1, 1e-4, 0.3), XT, cps, scenario)


def true_matrices(traj: Trajectory, t: int, pairs):
    e0, e1 = traj.e0[t], traj.e1[t]
    n = len(e0)
    L = np.stack([np.array([[1 - e0[q], e0[q]], [e1[q], 1 - e1[q]]]) for q in range(n)])
    P = np.zeros((len(pairs), 4, 4))
    for k, (i, j) in enumerate(pairs):
        d = traj.xt[t, k]
        for bi in range(2):
            for bj in range(2):
                for li in range(2):
                    for lj in range(2):
                        pl = L[i, bi, li] * L[j, bj, lj]
                        for fi in range(2):
                            for fj in range(2):
                                pi = (d if fi else 1 - d) if lj == 1 else (1.0 if fi == 0 else 0.0)
                                pj = (d if fj else 1 - d) if li == 1 else (1.0 if fj == 0 else 0.0)
                                P[k, 2 * bi + bj, 2 * (li ^ fi) + (lj ^ fj)] += pl * pi * pj
    return L, P


class AerDriftBackend:
    """Executes circuits under the batch-t noise of a Trajectory."""

    def __init__(self, traj: Trajectory, pairs, seed=0, p1=5e-4, p2=8e-3):
        from qiskit_aer import AerSimulator  # noqa: F401
        self.traj, self.pairs, self.p1, self.p2 = traj, list(pairs), p1, p2
        self.rng = np.random.default_rng(seed)
        self.seed = seed
        self.name = f"aer-drift[{traj.scenario}]"

    def _noise(self, t):
        from qiskit_aer.noise import NoiseModel, ReadoutError, depolarizing_error
        nm = NoiseModel()
        nm.add_all_qubit_quantum_error(depolarizing_error(self.p1, 1), ["x", "ry", "u", "h", "sx", "rz"])
        nm.add_all_qubit_quantum_error(depolarizing_error(self.p2, 2), ["cz", "cx"])
        for q in range(self.traj.e0.shape[1]):
            a, b = self.traj.e0[t, q], self.traj.e1[t, q]
            nm.add_readout_error(ReadoutError([[1 - a, a], [b, 1 - b]]), [q])
        return nm

    def run(self, jobs, t: int):
        from qiskit_aer import AerSimulator
        n = self.traj.e0.shape[1]
        # Our workloads are weakly entangled (product, Bell, GHZ, shallow mirror), so the
        # matrix-product-state method gives the same physics far faster for n > 10.
        method = "matrix_product_state" if n > 10 else "automatic"
        sim = AerSimulator(method=method, noise_model=self._noise(t),
                           seed_simulator=int(self.rng.integers(2**31)),
                           max_parallel_threads=1, max_parallel_experiments=1, max_parallel_shots=1)
        out = {}
        by_shots = {}
        for label, qc, shots in jobs:
            by_shots.setdefault(int(shots), []).append((label, qc))
        for shots, items in by_shots.items():
            res = sim.run([qc for _, qc in items], shots=shots, memory=True).result()
            for k, (label, qc) in enumerate(items):
                out[label] = self._crosstalk(res.get_memory(k), qc.num_qubits, t)
        return out, {"backend": self.name, "t": t}

    def _crosstalk(self, memory, n, t):
        bits = np.array([[int(s[-1 - i]) for i in range(n)] for s in memory], dtype=np.int8)
        new = bits.copy()
        for k, (i, j) in enumerate(self.pairs):
            d = self.traj.xt[t, k]
            new[:, i] ^= (bits[:, j] == 1) & (self.rng.random(len(bits)) < d)
            new[:, j] ^= (bits[:, i] == 1) & (self.rng.random(len(bits)) < d)
        keys, cnt = np.unique(new, axis=0, return_counts=True)
        return {"".join(str(b) for b in reversed(r)): int(c) for r, c in zip(keys, cnt)}
