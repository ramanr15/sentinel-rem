"""Bit-string utilities.

Convention used everywhere in this package
------------------------------------------
* Logical qubit ``q`` is measured into classical bit ``q``.
* Qiskit count keys are little-endian: the right-most character is clbit 0.
* A *pattern* or *sentinel* is a length-n integer array ``s`` with ``s[q]`` the
  bit prepared on logical qubit ``q``.
* Assignment matrices are row-stochastic: ``M[prepared, observed]``.
"""
from __future__ import annotations

import numpy as np


def key_to_bits(key: str, n: int) -> np.ndarray:
    k = key.replace(" ", "")
    return np.array([int(k[-1 - i]) for i in range(n)], dtype=np.int8)


def bits_to_key(bits) -> str:
    return "".join(str(int(b)) for b in reversed(list(bits)))


def counts_to_arrays(counts: dict, n: int):
    """Return (bits[K, n], weights[K]) for a counts dictionary."""
    if not counts:
        return np.zeros((0, n), dtype=np.int8), np.zeros(0)
    keys = list(counts)
    bits = np.stack([key_to_bits(k, n) for k in keys])
    w = np.array([counts[k] for k in keys], dtype=float)
    return bits, w


def marginal_counts(bits: np.ndarray, w: np.ndarray, S) -> np.ndarray:
    """Counts tensor of shape (2,)*len(S); axis k is qubit S[k]."""
    S = list(S)
    idx = np.zeros(len(w), dtype=np.int64)
    for q in S:
        idx = idx * 2 + bits[:, q]
    out = np.bincount(idx, weights=w, minlength=2 ** len(S))
    return out.reshape((2,) * len(S)) if S else out.reshape(())


def parity_signs(k: int) -> np.ndarray:
    """Tensor of (-1)^(sum of bits) with shape (2,)*k."""
    s = np.ones((2,) * k)
    for a in range(k):
        shape = [1] * k
        shape[a] = 2
        s = s * np.array([1.0, -1.0]).reshape(shape)
    return s


def flip_counts(counts: dict, mask, n: int) -> dict:
    """XOR every outcome with ``mask`` (used to undo readout twirling)."""
    out: dict = {}
    m = np.asarray(mask, dtype=np.int8)
    for k, v in counts.items():
        b = key_to_bits(k, n) ^ m
        kk = bits_to_key(b)
        out[kk] = out.get(kk, 0) + v
    return out


def thin_counts(counts: dict, keep: int, rng: np.random.Generator) -> dict:
    """Draw ``keep`` shots without replacement from a counts dictionary."""
    keys = list(counts)
    tot = int(sum(counts.values()))
    keep = min(int(keep), tot)
    if keep == tot:
        return dict(counts)
    sub = rng.multivariate_hypergeometric(np.array([counts[k] for k in keys], dtype=np.int64), keep)
    return {k: int(c) for k, c in zip(keys, sub) if c > 0}
