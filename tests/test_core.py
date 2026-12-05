import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sentinel_rem.bits import bits_to_key, counts_to_arrays, key_to_bits, marginal_counts, thin_counts  # noqa: E402
from sentinel_rem.drift import Trajectory, true_matrices  # noqa: E402
from sentinel_rem.mitigate import Prepared, augment, estimate, mitigated_parity  # noqa: E402
from sentinel_rem.model import ModelView, ReadoutPosterior, SentinelStats, stats_from_counts  # noqa: E402
from sentinel_rem.monitor import SRDetector  # noqa: E402
from sentinel_rem.sentinels import check_cover, covering_sentinels, disjoint_matching  # noqa: E402

GRID = [(0, 1), (1, 2), (2, 3), (4, 5), (5, 6), (6, 7), (0, 4), (1, 5), (2, 6), (3, 7)]


def test_bit_roundtrip():
    b = np.array([1, 0, 0, 1, 1], dtype=np.int8)
    assert (key_to_bits(bits_to_key(b), 5) == b).all()
    assert key_to_bits("01", 2).tolist() == [1, 0]  # right-most char is qubit 0


def test_covering_array_small_and_balanced():
    S = covering_sentinels(8, GRID, seed=3)
    assert check_cover(S, GRID)
    assert len(S) <= 8
    assert (S.sum(0) == len(S) // 2).all()  # every qubit prepared 0 and 1 equally


def _exact_counts(p_prep, L, P, pairs, n, shots=10**7):
    """Expected counts (no sampling noise) for the composite channel."""
    from itertools import product
    full = {}
    for x in product([0, 1], repeat=n):
        px = p_prep.get(x, 0.0)
        if px == 0:
            continue
        # build output distribution: pairs blocks then singles
        dist = {(): 1.0}
        # process qubits in order, pairs as blocks
        blocks, used = [], set()
        for k, (i, j) in enumerate(pairs):
            blocks.append(("p", k, i, j))
            used |= {i, j}
        for q in range(n):
            if q not in used:
                blocks.append(("l", q))
        outs = [({}, px)]
        for blk in blocks:
            new = []
            for o, w in outs:
                if blk[0] == "l":
                    q = blk[1]
                    for b in (0, 1):
                        new.append(({**o, q: b}, w * L[q, x[q], b]))
                else:
                    _, k, i, j = blk
                    for ob in range(4):
                        new.append(({**o, i: ob // 2, j: ob % 2}, w * P[k, 2 * x[i] + x[j], ob]))
            outs = new
        for o, w in outs:
            key = bits_to_key([o[q] for q in range(n)])
            full[key] = full.get(key, 0.0) + w * shots
    return full


def test_mitigation_exact_inverse_with_pairs():
    n = 4
    pairs = [(0, 1), (2, 3)]
    tr = Trajectory(np.array([[0.02, 0.03, 0.01, 0.04]]), np.array([[0.05, 0.04, 0.06, 0.03]]),
                    np.array([[0.02, 0.01]]), [], "x")
    L, P = true_matrices(tr, 0, pairs)
    assert np.allclose(L.sum(-1), 1) and np.allclose(P.sum(-1), 1)
    rng = np.random.default_rng(0)
    th = rng.uniform(0.3, 2.5, n)
    from itertools import product
    p_prep = {x: float(np.prod([np.cos(th[q] / 2) ** 2 if x[q] == 0 else np.sin(th[q] / 2) ** 2
                                for q in range(n)])) for x in product([0, 1], repeat=n)}
    counts = _exact_counts(p_prep, L, P, pairs, n)
    bits, w = counts_to_arrays(counts, n)
    for S in [(0,), (1,), (0, 1), (1, 2), (0, 1, 2, 3)]:
        Sa = augment(S, pairs)
        m = marginal_counts(bits, w, Sa)
        est = mitigated_parity(m, Sa, L, P, pairs, n_obs=len(S))
        assert abs(est - np.prod(np.cos(th[list(S)]))) < 1e-6


def test_posterior_and_interval_cover_truth():
    n, pairs = 2, [(0, 1)]
    S = np.array([[0, 0], [1, 1], [0, 1], [1, 0]], dtype=np.int8)
    rng = np.random.default_rng(1)
    e0, e1 = 0.03, 0.06
    sc = {}
    for r, s in enumerate(S):
        c = {}
        for _ in range(4000):
            o = [b ^ (rng.random() < (e0 if b == 0 else e1)) for b in s]
            k = bits_to_key(o)
            c[k] = c.get(k, 0) + 1
        sc[r] = c
    st = stats_from_counts(sc, S, pairs, n)
    post = ReadoutPosterior(n, pairs)
    post.add(st)
    Lm = post.mean_local()
    assert abs(Lm[0, 0, 1] - e0) < 0.01 and abs(Lm[0, 1, 0] - e1) < 0.012
    view = ModelView([post], np.ones(1))
    prep = Prepared(view, rng, R=300)
    # target: |1> on qubit 0 -> <Z0> = -1
    # qubit 1 prepared 0: marginal over (0, 1) with axis 0 = qubit 0
    m = np.array([[e1 * (1 - e0), e1 * e0], [(1 - e1) * (1 - e0), (1 - e1) * e0]]) * 4000
    pt, lo, hi = estimate(m, augment((0,), pairs), prep, rng, n_obs=1)
    assert lo <= -1 + 0.03 and hi >= -1 - 0.03


def test_thin_counts_exact_size():
    rng = np.random.default_rng(0)
    c = {"00": 500, "01": 300, "11": 200}
    t = thin_counts(c, 400, rng)
    assert sum(t.values()) == 400


def test_detector_quiet_under_null_and_fires_on_shift():
    rng = np.random.default_rng(7)
    n, m = 6, 600
    e = np.full((n, 2), 0.03)

    def block(rate):
        L = np.zeros((n, 2, 2))
        for q in range(n):
            for b in range(2):
                f = rng.binomial(m, rate[q, b])
                L[q, b, 1 - b] = f
                L[q, b, b] = m - f
        return L

    false = 0
    for rep in range(40):
        det = SRDetector(n, alpha=0.01, warmup=2)
        det.seed(block(e) * 3)
        false += sum(det.update(block(e))["alarm"] for _ in range(20))
    assert false / (40 * 20) < 0.02
    det = SRDetector(n, alpha=0.01, warmup=2)
    det.seed(block(e) * 3)
    for _ in range(5):
        det.update(block(e))
    e2 = e.copy()
    e2[:, 1] += 0.05
    fired = [det.update(block(e2))["alarm"] for _ in range(3)]
    assert any(fired)


def test_matching_disjoint():
    M = disjoint_matching(GRID, 8)
    used = [q for p in M for q in p]
    assert len(used) == len(set(used))


def test_bell_ideal_and_statevector():
    from qiskit.quantum_info import Statevector
    from sentinel_rem.circuits import bell_circuit, bell_ideal
    n, pairs = 5, [(0, 1), (2, 3)]
    qc = bell_circuit(n, pairs).remove_final_measurements(inplace=False)
    qc.remove_final_measurements()
    sv = Statevector(qc)
    from qiskit.quantum_info import SparsePauliOp
    for S in [(0,), (0, 1), (1, 2), (2, 3), (4,), (0, 1, 4), (0, 2)]:
        label = "".join("Z" if q in S else "I" for q in reversed(range(n)))
        val = float(np.real(sv.expectation_value(SparsePauliOp(label))))
        assert abs(val - bell_ideal(n, pairs, S)) < 1e-9


def test_sentinel_overhead_flat_on_square_lattice():
    from sentinel_rem.sentinels import check_cover, covering_sentinels
    sizes = []
    for r, c in [(2, 3), (3, 4), (4, 4), (6, 9)]:
        e = [(i * c + j, i * c + j + 1) for i in range(r) for j in range(c - 1)] + \
            [(i * c + j, (i + 1) * c + j) for i in range(r - 1) for j in range(c)]
        S = covering_sentinels(r * c, e, seed=1)
        assert check_cover(S, e)
        sizes.append(len(S))
    assert max(sizes) <= 8
