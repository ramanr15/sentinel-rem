"""Hardware-aware workloads with exactly known ideal observables.

All circuits are shallow and use only nearest-neighbour two-qubit gates on the
chosen layout, so on IQM (native gates: r = PRX, cz) they transpile without SWAPs.

* sentinel  : X on chosen qubits, measure.                     depth 1
* product   : Ry(theta_q) on every qubit, measure.             depth 1
              <Z_q> = cos theta_q, <Z_i Z_j> = cos theta_i cos theta_j
* mirror    : d layers (random 1q + CZ on a matching) then the exact inverse and
              an X mask; ideal outcome is the mask bitstring.  2d CZ layers
              <Z_S> = (-1)^{|mask_S|}. Tests mitigation under realistic gate activity.
* ghz       : GHZ on a BFS spanning tree of the layout (secondary workload).

Readout twirling (for the TREX-style baseline) inserts X on a random mask just
before measurement; the mask is undone classically.

Drift injection (hardware): a delay before every measurement, switched on at a
hidden batch, shifts the effective assignment map through T1 decay of |1>. This
gives a real, physical change point with known timing.
"""
from __future__ import annotations

from collections import deque

import numpy as np
from qiskit import QuantumCircuit


def _finish(qc: QuantumCircuit, n: int, inject: dict | None, mask=None):
    qc.barrier()
    if inject and inject.get("on"):
        mode = inject.get("mode", "delay")
        if mode == "delay":
            qs = inject.get("qubits") or list(range(n))
            for q in qs:
                qc.delay(float(inject.get("delay_us", 4.0)), int(q), unit="us")
        elif mode == "flip":
            # localized synthetic change: an X on chosen qubits just before readout,
            # applied only to the "#flip" copy of a circuit (a fixed fraction of its shots)
            for q in inject.get("qubits", []):
                qc.x(int(q))
        elif mode == "xx":
            for _ in range(int(inject.get("pairs", 8))):
                qc.x(range(n))
                qc.barrier()
                qc.x(range(n))
                qc.barrier()
        qc.barrier()
    if mask is not None:
        for q in range(n):
            if mask[q]:
                qc.x(q)
        qc.barrier()
    qc.measure(range(n), range(n))
    return qc


def sentinel_circuit(bits, inject=None, name="sent"):
    n = len(bits)
    qc = QuantumCircuit(n, n, name=name)
    for q in range(n):
        if bits[q]:
            qc.x(q)
    return _finish(qc, n, inject)


def product_circuit(thetas, inject=None, mask=None, name="prod"):
    n = len(thetas)
    qc = QuantumCircuit(n, n, name=name)
    for q, th in enumerate(thetas):
        qc.ry(float(th), q)
    return _finish(qc, n, inject, mask)


def product_ideal(thetas, S) -> float:
    return float(np.prod([np.cos(thetas[q]) for q in S]))


def matchings(edges, n):
    """Split the edge set into matchings (layers of commuting CZs)."""
    rem = [tuple(sorted(e)) for e in edges]
    layers = []
    while rem:
        used, layer, left = set(), [], []
        for i, j in rem:
            if i in used or j in used:
                left.append((i, j))
            else:
                layer.append((i, j))
                used |= {i, j}
        layers.append(layer)
        rem = left
    return layers


def mirror_circuit(n, edges, depth, rng, inject=None, twirl_mask=None, name="mirror"):
    """Random layers U then U^dagger, then X on a random target mask."""
    layers = matchings(edges, n)
    fwd = QuantumCircuit(n)
    for d in range(depth):
        for q in range(n):
            fwd.u(*rng.uniform(0, 2 * np.pi, 3), q)
        for i, j in layers[d % len(layers)]:
            fwd.cz(i, j)
    target = rng.integers(0, 2, n).astype(np.int8)
    qc = QuantumCircuit(n, n, name=name)
    qc.compose(fwd, inplace=True)
    qc.barrier()
    qc.compose(fwd.inverse(), inplace=True)
    for q in range(n):
        if target[q]:
            qc.x(q)
    return _finish(qc, n, inject, twirl_mask), target


def mirror_ideal(target, S) -> float:
    return float((-1) ** int(sum(int(target[q]) for q in S)))


def ghz_circuit(n, edges, inject=None, mask=None, name="ghz"):
    adj = {q: [] for q in range(n)}
    for i, j in edges:
        adj[i].append(j)
        adj[j].append(i)
    qc = QuantumCircuit(n, n, name=name)
    qc.h(0)
    seen, dq = {0}, deque([0])
    while dq:
        u = dq.popleft()
        for v in sorted(adj[u]):
            if v not in seen:
                qc.cx(u, v)
                seen.add(v)
                dq.append(v)
    return _finish(qc, n, inject, mask)


def ghz_ideal(n, S) -> float:
    k = len(S)
    return 1.0 if k % 2 == 0 else 0.0


def bell_circuit(n, pairs, inject=None, mask=None, name="bell"):
    """Bell pairs (|00>+|11>)/sqrt2 on disjoint coupled pairs; unpaired qubits stay |0>.

    One CZ layer, so gate error is small, but the outcomes are maximally correlated
    within each pair, which is where pair-level (crosstalk) readout structure matters.
    """
    qc = QuantumCircuit(n, n, name=name)
    for i, j in pairs:
        qc.h(i)
        qc.cx(i, j)
    return _finish(qc, n, inject, mask)


def bell_ideal(n, pairs, S) -> float:
    """Exact <Z_S> for bell_circuit: product over pairs/singles restricted to S."""
    S = set(S)
    for i, j in pairs:
        if len(S & {i, j}) == 1:
            return 0.0    # a lone Z on half of a Bell pair averages to 0
    return 1.0            # whole pairs give ZZ = +1, unpaired qubits are |0> (Z = +1)


def logical_edges(layout, coupling_edges):
    pos = {p: a for a, p in enumerate(layout)}
    out = set()
    for a, b in coupling_edges:
        if a in pos and b in pos:
            out.add(tuple(sorted((pos[a], pos[b]))))
    return sorted(out)


def pick_layout(coupling_edges, n, start=None, avoid=()):
    """Connected n-qubit region grown by BFS (low-degree growth keeps it compact)."""
    adj = {}
    for a, b in coupling_edges:
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    nodes = [q for q in sorted(adj) if q not in avoid]
    start = nodes[0] if start is None else start
    seen, order, dq = {start}, [start], deque([start])
    while dq and len(order) < n:
        u = dq.popleft()
        for v in sorted(adj[u]):
            if v not in seen and v not in avoid:
                seen.add(v)
                order.append(v)
                dq.append(v)
                if len(order) == n:
                    break
    if len(order) < n:
        raise ValueError("could not find a connected region of that size")
    return order
