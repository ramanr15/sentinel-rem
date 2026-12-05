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
