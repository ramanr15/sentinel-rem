"""Several six-qubit SENTINEL blocks in shared circuits on a square-lattice device.

Used for the second-provider replication (docs/PLAN_R1.md). Nothing here changes a frozen
module: each block keeps its own frozen ``Design`` (seed, probe angles, hidden change batch)
and is written out as an ordinary run folder, so the frozen analysis reads it unchanged.

Induced change. The routes to this device give no documented delay, so the change is a
rotation by ``eps`` just before measurement. For the circuits used here its outcome
distribution is EXACTLY that of independent symmetric bit flips with probability
p = sin^2(eps/2) on every qubit of the block:
  * basis states: Rx(eps) flips with probability p;
  * Ry(theta)|0>: <Y> = 0, so Rx(eps) maps <Z> to cos(eps) <Z>;
  * Bell pair: Rx on one half and Ry on the other. <ZZ> becomes cos^2(eps) and the cross
    terms <YX>, <YZ>, <ZX> vanish. (Rx on both halves would give cos(2 eps), not a flip.)
It costs no extra shots or tasks and lets every block change at its own hidden batch.
"""
from __future__ import annotations

import json
import math
import time
from itertools import product

import numpy as np
from qiskit import QuantumCircuit, transpile

from .acquisition import Design, hidden_change_batch, sealed_record
from .circuits import logical_edges


def eps_of(p):
    return 2 * math.asin(math.sqrt(p))


# ------------------------------------------------------------------ blocks on the lattice
def find_blocks(edges, qubits=None):
    """All 2x3 blocks as [a,b,c,d,e,f] with rows a-b-c, d-e-f and rungs a-d, b-e, c-f."""
    ok = None if qubits is None else set(qubits)
    adj = {}
    for a, b in edges:
        if ok is None or (a in ok and b in ok):
            adj.setdefault(a, set()).add(b)
            adj.setdefault(b, set()).add(a)
    seen, out = set(), []
    for b in sorted(adj):
        for a, c in product(sorted(adj[b]), repeat=2):
            if a >= c:
                continue
            for e in sorted(adj[b] - {a, c}):
                for d in sorted((adj[e] & adj[a]) - {b}):
                    for f in sorted((adj[e] & adj[c]) - {b, d}):
                        blk = [a, b, c, d, e, f]
                        key = frozenset(blk)
                        if len(key) == 6 and key not in seen and len(logical_edges(blk, edges)) == 7:
                            seen.add(key)
                            out.append(blk)
    return out


def choose_blocks(edges, err, per_session=6, sessions=2, max_err=0.12, max_mean=0.06, tries=4000, seed=0):
    """Disjoint blocks for all sessions; blocks of one session never touch each other.

    ``err[q]`` is the measured mean readout error of physical qubit q. A block is usable if no
    qubit exceeds ``max_err`` and its mean is at most ``max_mean``. Randomised greedy search:
    most blocks first, then lowest total error. Deterministic given its inputs.
    """
    adj = {}
    for a, b in edges:
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    cand = []
    for blk in find_blocks(edges, [q for q in err]):
        e = [err[q] for q in blk]
        if max(e) <= max_err and np.mean(e) <= max_mean:
            cand.append((float(np.mean(e)), blk))
    cand.sort()
    rng = np.random.default_rng(seed)
    best, best_key = None, None
    for k in range(tries):
        order = list(range(len(cand)))
        if k:
            order = list(np.argsort([c[0] + rng.exponential(0.02) for c in cand]))
        used, sess, cost = set(), [[] for _ in range(sessions)], 0.0
        halo = [set() for _ in range(sessions)]
        for i in order:
            e, blk = cand[i]
            B = set(blk)
            if B & used:
                continue
            free = [s for s in range(sessions) if len(sess[s]) < per_session and not B & halo[s]]
            if not free:
                continue
            s = min(free, key=lambda s: len(sess[s]))
            sess[s].append(blk)
            used |= B
            halo[s] |= B | set().union(*(adj[q] for q in blk))
            cost += e
        n = [len(x) for x in sess]
        key = (-min(n), -sum(n), cost)
        if best_key is None or key < best_key:
            best, best_key = sess, key
    return best


# ------------------------------------------------------------------ one block
def block_design(dz, layout, coupling, seed, change):
    d = Design(edges=logical_edges(layout, coupling), layout=list(layout),
               **{**dz, "seed": seed, "inject": {"enabled": bool(change), "mode": "rotation",
                                                 "p": dz["inject"]["p"], "change_batch": None}}).build()
    if d.n_sent != 4:
        raise RuntimeError("expected four sentinel circuits on a 2x3 block")
    return d


def block_ops(d, label, eps):
    """List of (gate, angle, qubits) for one block and one workload label."""
    ops = []
    kind = label.split(":")[0]
    if kind == "sent":
        ops += [("x", None, (q,)) for q, b in enumerate(d.sentinels[int(label.split(":")[1])]) if b]
    elif kind == "prod":
        ops += [("ry", float(th), (q,)) for q, th in enumerate(d.thetas[int(label.split(":")[1])])]
    elif kind == "bell":
        for i, j in d.pairs:
            ops += [("h", None, (i,)), ("cx", None, (i, j))]
    else:
        raise ValueError(label)
    if eps:
        second = {j for _, j in d.pairs} if kind == "bell" else set()
        ops += [("ry" if q in second else "rx", eps, (q,)) for q in range(d.n)]
    return ops


def joint_circuit(designs, label, eps_on, eps):
    """All blocks in one circuit; block b occupies logical qubits 6b .. 6b+5."""
    n = sum(d.n for d in designs)
    qc = QuantumCircuit(n, n)
    off = 0
    for d, on in zip(designs, eps_on):
        for g, ang, qs in block_ops(d, label, eps if on else 0.0):
            args = [] if ang is None else [ang]
            getattr(qc, g)(*args, *[off + q for q in qs])
        off += d.n
    qc.measure(range(n), range(n))
    return qc


def split_counts(counts, sizes):
    """Marginal counts per block from joint counts (Qiskit order: right-most = bit 0)."""
    n = sum(sizes)
    out = [dict() for _ in sizes]
    for key, v in counts.items():
        k = key.replace(" ", "")
        if len(k) != n:
            raise ValueError(f"outcome of length {len(k)}, expected {n}")
        hi = n
        for b, m in enumerate(sizes):
            sub = k[hi - m:hi]
            out[b][sub] = out[b].get(sub, 0) + int(v)
            hi -= m
    return out


def to_qasm(qc, phys):
    """OpenQASM 3 on explicit physical qubits, in the native gates rx(+-pi/2, pi), rz, cz."""
    t = transpile(qc, basis_gates=["rz", "sx", "x", "cz"], optimization_level=1, seed_transpiler=11,
                  layout_method="trivial", routing_method="none")
    L = ["OPENQASM 3.0;", 'include "stdgates.inc";', f"bit[{qc.num_clbits}] c;"]
    meas = []
    for ins in t.data:
        q = [phys[t.find_bit(b).index] for b in ins.qubits]
        nm = ins.operation.name
        if nm == "rz":
            L.append(f"rz({float(ins.operation.params[0]):.12f}) ${q[0]};")
        elif nm == "sx":
            L.append(f"rx({math.pi / 2:.12f}) ${q[0]};")
        elif nm == "x":
            L.append(f"rx({math.pi:.12f}) ${q[0]};")
        elif nm == "cz":
            L.append(f"cz ${q[0]}, ${q[1]};")
        elif nm == "measure":
            meas.append(f"c[{t.find_bit(ins.clbits[0]).index}] = measure ${q[0]};")
        elif nm != "barrier":
            raise RuntimeError(f"unexpected gate {nm}")
    return "\n".join(L + meas) + "\n"


# ------------------------------------------------------------------ session
def session_blocks(cfg, coupling, layouts):
    """Designs of one session: the first ``n_change`` blocks change, the rest are shams."""
    dz, r = cfg["design"], cfg["rigetti"]
    n_sham = min(r["n_sham"], len(layouts) - r["min_change"])
    if n_sham < r["min_sham"]:
        raise RuntimeError("not enough usable blocks for the planned session")
    n_change = len(layouts) - n_sham
    order = np.random.default_rng(dz["seed"] + 7).permutation(len(layouts))   # which blocks change
    change = {int(b) for b in order[:n_change]}
    return [block_design(dz, lay, coupling, dz["seed"] * 100 + b, b in change)
            for b, lay in enumerate(layouts)]


def session_tasks(designs, p):
    """Every task of the session in time order: (t, label, circuit, shots)."""
    eps = eps_of(p)
    taus = [hidden_change_batch(d) for d in designs]
    d0 = designs[0]
    out = [(0, lab, joint_circuit(designs, lab, [False] * len(designs), eps), sh) for lab, _, sh in d0.t0_jobs()]
    labels = [(f"sent:{r}", d0.sentinel_shots) for r in range(d0.n_sent)] + \
             [(f"prod:{k}", d0.shots) for k in range(d0.n_product)] + [("bell", d0.shots)]
    for t in range(1, d0.T + 1):
        on = [tau is not None and t >= tau for tau in taus]
        out += [(t, lab, joint_circuit(designs, lab, on, eps), sh) for lab, sh in labels]
    return out


def write_block_runs(root, name, designs, tasks, counts, stamps, meta):
    """One ordinary run folder per block. ``counts[i]`` belongs to ``tasks[i]``."""
    sizes = [d.n for d in designs]
    recs = [dict() for _ in designs]
    when = {}
    for (t, lab, _, _), c, (a, b) in zip(tasks, counts, stamps):
        lo, hi = when.get(t, (a, b))
        when[t] = (min(lo, a), max(hi, b))
        for k, part in enumerate(split_counts(c, sizes)):
            recs[k].setdefault(t, {})[lab] = part
    dirs = []
    for k, d in enumerate(designs):
        out = root / f"{name}_b{k}"
        out.mkdir(parents=True, exist_ok=True)
        (out / "design.json").write_text(json.dumps(d.to_json(), indent=1))
        tau = hidden_change_batch(d)
        (out / "injection_sealed.json").write_text(json.dumps(sealed_record(d, tau)))
        with (out / "records.jsonl").open("w") as fh:
            for t in sorted(recs[k]):
                # the change flag is sealed too, so it is not written into the records
                fh.write(json.dumps({"t": t, "inject_on": None, "time_start": when[t][0], "time_end": when[t][1],
                                     "counts": recs[k][t], "meta": {**meta, "layout": d.layout, "block": k}}) + "\n")
        dirs.append(out)
    return dirs


# ------------------------------------------------------------------ simulated device
class SimDevice:
    """Independent readout errors per physical qubit plus depolarised CZs; for dry runs."""

    def __init__(self, edges, err01, err10, cz_err=0.013, seed=0, drift=0.0):
        self.edges, self.e01, self.e10 = edges, dict(err01), dict(err10)   # P(1|0), P(0|1)
        self.cz, self.rng = cz_err, np.random.default_rng(seed)

    def run(self, qc, phys, shots):
        """Exact sampling component by component (each at most a Bell pair)."""
        n = qc.num_qubits
        group = {q: [q] for q in range(n)}
        ops = {q: [] for q in range(n)}
        for ins in qc.data:
            if ins.operation.name == "measure":
                continue
            qs = [qc.find_bit(b).index for b in ins.qubits]
            if len(qs) == 2 and group[qs[0]] is not group[qs[1]]:
                g = group[qs[0]] + group[qs[1]]
                merged = ops[g[0]] + ops[qs[1]]
                for q in g:
                    group[q], ops[q] = g, merged
            ops[qs[0]].append((ins.operation, qs))
        bits = np.zeros((shots, n), dtype=np.int8)
        done = set()
        from qiskit.quantum_info import Statevector
        for q in range(n):
            g = group[q]
            if g[0] in done:
                continue
            done.add(g[0])
            sub = QuantumCircuit(len(g))
            ncz = 0
            for op, qs in ops[g[0]]:
                sub.append(op, [g.index(x) for x in qs])
                ncz += len(qs) == 2
            pr = Statevector(sub).probabilities()
            pr = (1 - self.cz * ncz) * pr + self.cz * ncz / len(pr)
            s = self.rng.choice(len(pr), size=shots, p=pr / pr.sum())
            for a, x in enumerate(g):
                bits[:, x] = (s >> a) & 1
        for q in range(n):
            u = self.rng.random(shots)
            b = bits[:, q]
            bits[:, q] = np.where(b == 0, u < self.e01[phys[q]], u >= self.e10[phys[q]])
        keys = ["".join(map(str, r[::-1])) for r in bits]
        out = {}
        for k in keys:
            out[k] = out.get(k, 0) + 1
        return out


def grid_device(seed=0):
    """A 9 x 12 square lattice (the published shape, twelve 3x3 chiplets) with invented errors.

    The numbering is ours, for dry runs only; the real numbering is read from the provider.
    """
    rng = np.random.default_rng(seed)
    R, C = 9, 12
    E = [(r * C + c, r * C + c + 1) for r in range(R) for c in range(C - 1)] + \
        [(r * C + c, (r + 1) * C + c) for r in range(R - 1) for c in range(C)]
    e01 = {q: float(np.clip(rng.lognormal(np.log(0.018), 0.55), .003, .3)) for q in range(R * C)}
    e10 = {q: float(np.clip(rng.lognormal(np.log(0.040), 0.55), .005, .4)) for q in range(R * C)}
    return SimDevice(E, e01, e10, seed=seed + 1)
