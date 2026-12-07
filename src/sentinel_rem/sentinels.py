"""Sentinel design: a small, balanced, strength-2 covering array on the coupling graph.

Every coupled pair (i, j) is prepared in all four patterns 00, 01, 10, 11 at least
once, and every qubit is prepared in 0 and 1 equally often (each row is paired with
its complement). For hardware-like coupling graphs this needs only a handful of
basis states, independent of the register size in practice, so the sentinel block
can be interleaved with every batch of target circuits at small cost.
"""
from __future__ import annotations

import numpy as np


def _covered(row: np.ndarray, edges) -> set:
    return {(e, 2 * int(row[i]) + int(row[j])) for e, (i, j) in enumerate(edges)}


def covering_sentinels(n: int, edges, seed: int = 0, tries: int = 400) -> np.ndarray:
    rng = np.random.default_rng(seed)
    edges = [tuple(e) for e in edges]
    rows = [np.zeros(n, dtype=np.int8), np.ones(n, dtype=np.int8)]
    need = {(e, p) for e in range(len(edges)) for p in range(4)}
    for r in rows:
        need -= _covered(r, edges)
    while need:
        best, best_gain = None, -1
        for _ in range(tries):
            cand = rng.integers(0, 2, n).astype(np.int8)
            gain = len(need & (_covered(cand, edges) | _covered(1 - cand, edges)))
            if gain > best_gain:
                best, best_gain = cand, gain
        rows += [best, (1 - best).astype(np.int8)]
        need -= _covered(best, edges) | _covered(1 - best, edges)
    return np.stack(rows)


def check_cover(rows: np.ndarray, edges) -> bool:
    got = set()
    for r in rows:
        got |= _covered(r, edges)
    return all((e, p) in got for e in range(len(edges)) for p in range(4))


def disjoint_matching(edges, n: int):
    """Greedy maximal matching used for the pair blocks of the readout model."""
    used, out = set(), []
    for i, j in sorted((min(a, b), max(a, b)) for a, b in edges):
        if i not in used and j not in used:
            out.append((i, j))
            used |= {i, j}
    return out


def greedy_coloring(n: int, edges) -> np.ndarray:
    """Proper vertex colouring, largest-degree first (bipartite lattices get 2 colours)."""
    adj = [set() for _ in range(n)]
    for i, j in edges:
        adj[i].add(j)
        adj[j].add(i)
    col = -np.ones(n, dtype=int)
    # BFS 2-colouring when the graph is bipartite
    ok = True
    for s in range(n):
        if col[s] >= 0:
            continue
        col[s], queue = 0, [s]
        while queue and ok:
            u = queue.pop()
            for v in adj[u]:
                if col[v] < 0:
                    col[v] = 1 - col[u]
                    queue.append(v)
                elif col[v] == col[u]:
                    ok = False
    if ok:
        return col
    col[:] = -1
    for u in sorted(range(n), key=lambda x: -len(adj[x])):
        used = {col[v] for v in adj[u] if col[v] >= 0}
        c = 0
        while c in used:
            c += 1
        col[u] = c
    return col


def ks_rows(k: int) -> int:
    """Smallest N with C(N-1, ceil(N/2)) >= k (Kleitman-Spencer / Katona): rows of an
    optimal binary strength-2 covering array on k columns."""
    from math import ceil, comb
    N = 2
    while comb(N - 1, ceil(N / 2)) < k:
        N += 1
    return max(N, 4 if k >= 2 else 2)


def coloring_sentinels(n: int, edges) -> np.ndarray:
    """Strength-2 covering array on the coupling graph via a proper colouring.

    Qubits of one colour share a column of an optimal binary covering array on the
    colours, so every coupled pair (always two colours) sees 00, 01, 10 and 11. The
    number of sentinels is ks_rows(number of colours): 4 for any graph with at most
    three colours (square lattices and heavy-hex need two), whatever n is.
    """
    from itertools import combinations
    from math import ceil
    col = greedy_coloring(n, edges)
    k = int(col.max()) + 1
    N = ks_rows(k)
    w = ceil(N / 2)
    cols = []
    for ones in combinations(range(1, N), w):
        v = np.zeros(N, dtype=np.int8)
        v[list(ones)] = 1
        cols.append(v)
        if len(cols) == k:
            break
    M = np.stack(cols, axis=1)          # N x k
    return M[:, col]


def crosstalk_estimates(counts_by_sentinel: dict, sentinels, edges, n: int):
    """State-dependent readout crosstalk on each coupling, from sentinel counts.

    For each ordered pair (a, b) on a coupling, x[a <- b] is P(a reads 0 | a prepared 1,
    b prepared 1) minus P(a reads 0 | a prepared 1, b prepared 0), with its standard error.
    The covering array prepares every coupled pair in all four patterns, so both terms are
    always available. Returns a list of dicts.
    """
    from .bits import counts_to_arrays
    acc = {}
    for r, c in counts_by_sentinel.items():
        prep = np.asarray(sentinels[r])
        bits, w = counts_to_arrays(c, n)
        for a, b in edges:
            for x, y in ((a, b), (b, a)):
                if prep[x] != 1:
                    continue
                key = (x, y, int(prep[y]))
                k0, m0 = acc.get(key, (0.0, 0.0))
                acc[key] = (k0 + float(w[bits[:, x] == 0].sum()), m0 + float(w.sum()))
    out = []
    for a, b in edges:
        for x, y in ((a, b), (b, a)):
            if (x, y, 1) in acc and (x, y, 0) in acc:
                k1, m1 = acc[(x, y, 1)]
                k0, m0 = acc[(x, y, 0)]
                p1, p0 = k1 / m1, k0 / m0
                se = float(np.sqrt(p1 * (1 - p1) / m1 + p0 * (1 - p0) / m0))
                out.append({"qubit": x, "neighbour": y, "x": p1 - p0, "se": se})
    return out


def data_driven_pairs(xt, n: int, threshold: float = 0.02, z: float = 2.0):
    """Disjoint pairs for the pair model, chosen from crosstalk estimates: couplings whose
    estimate exceeds `threshold` by more than `z` standard errors, strongest first."""
    score = {}
    for d in xt:
        if d["x"] - z * d["se"] > threshold:
            e = tuple(sorted((d["qubit"], d["neighbour"])))
            score[e] = max(score.get(e, 0.0), d["x"])
    used, out = set(), []
    for e, _ in sorted(score.items(), key=lambda kv: -kv[1]):
        if e[0] not in used and e[1] not in used:
            out.append(e)
            used |= set(e)
    return out
