"""Readout mitigation of Z-type observables with posterior uncertainty.

For an observable Z_S the measured marginal on S is corrected by the inverse of the
model restricted to S: 4x4 pair blocks for pairs fully inside S, 2x2 local blocks
otherwise. Posterior samples of the model, combined with a Bayesian bootstrap of
the target counts, give an interval for the mitigated value that includes
calibration uncertainty, which plain inversion ignores.
"""
from __future__ import annotations

import string

import numpy as np

from .bits import parity_signs


def augment(S, pairs):
    """Add the pair partner of every qubit in S, so pair blocks are always inverted whole."""
    S = list(S)
    for i, j in pairs:
        if i in S and j not in S:
            S.append(j)
        elif j in S and i not in S:
            S.append(i)
    return S


def _signs(k_obs: int, k_tot: int) -> np.ndarray:
    s = parity_signs(k_obs)
    return s.reshape(s.shape + (1,) * (k_tot - k_obs)) * np.ones((2,) * k_tot)


def _blocks(S, pairs):
    pos = {q: a for a, q in enumerate(S)}
    used, blocks = set(), []
    for k, (i, j) in enumerate(pairs):
        if i in pos and j in pos:
            blocks.append(("pair", k, (pos[i], pos[j])))
            used |= {i, j}
    for q in S:
        if q not in used:
            blocks.append(("local", q, (pos[q],)))
    return blocks


def _apply(p: np.ndarray, blocks, Linv: np.ndarray, Pinv: np.ndarray) -> np.ndarray:
    """p has a leading batch axis R and then one axis per qubit of S."""
    k = p.ndim - 1
    letters = string.ascii_letters
    for kind, idx, axes in blocks:
        src = list(letters[: k + 1])          # 0 is the batch axis
        out = src.copy()
        if kind == "local":
            a = axes[0] + 1
            new = letters[k + 1]
            M = Linv[:, idx]                   # (R, 2, 2) [obs, prep]
            sub_m = src[0] + src[a] + new
            out[a] = new
        else:
            a, b = axes[0] + 1, axes[1] + 1
            n1, n2 = letters[k + 1], letters[k + 2]
            M = Pinv[:, idx].reshape(-1, 2, 2, 2, 2)   # [R, oi, oj, pi, pj]
            sub_m = src[0] + src[a] + src[b] + n1 + n2
            out[a], out[b] = n1, n2
        p = np.einsum("".join(src) + "," + sub_m + "->" + "".join(out), p, M)
    return p


def mitigated_parity(marg_counts: np.ndarray, S, local: np.ndarray, pair: np.ndarray, pairs,
                     n_obs: int | None = None) -> float:
    """<Z_{S[:n_obs]}> from the marginal on S (S already augmented) and fixed matrices."""
    S = list(S)
    n_obs = len(S) if n_obs is None else n_obs
    p = (marg_counts / marg_counts.sum())[None]
    Linv = np.linalg.inv(local)[None]
    Pinv = np.linalg.inv(pair)[None] if len(pairs) else np.zeros((1, 0, 4, 4))
    q = _apply(p, _blocks(S, pairs), Linv, Pinv)[0]
    return float(np.sum(q * _signs(n_obs, len(S))))


def raw_parity(marg_counts: np.ndarray, S) -> float:
    return float(np.sum(marg_counts / marg_counts.sum() * parity_signs(len(S))))


# ---------------------------------------------------------------------------
# Batched interface: draw model samples once per batch, reuse for all observables
# ---------------------------------------------------------------------------
class Prepared:
    def __init__(self, view, rng, R=200):
        self.identity, self.pairs, self.R = view.identity, list(view.pairs), R
        if self.identity:
            return
        L, P = view.mean()
        Ls, Ps = view.sample(rng, R)
        self.Linv_m = np.linalg.inv(L)[None]
        self.Linv_s = np.linalg.inv(Ls)
        if len(self.pairs):
            self.Pinv_m = np.linalg.inv(P)[None]
            self.Pinv_s = np.linalg.inv(Ps)
        else:
            self.Pinv_m = np.zeros((1, 0, 4, 4))
            self.Pinv_s = np.zeros((R, 0, 4, 4))


def estimate(marg_counts, S, prep: Prepared, rng, level=0.95, n_obs: int | None = None):
    """Interval estimate of <Z_{S[:n_obs]}>; S must already be augmented (see augment)."""
    S = list(S)
    k = len(S)
    n_obs = k if n_obs is None else n_obs
    sg = _signs(n_obs, k)
    axes = tuple(range(1, k + 1))
    ps = rng.dirichlet(marg_counts.reshape(-1) + 0.5, size=prep.R).reshape((prep.R,) + (2,) * k)
    p0 = (marg_counts / marg_counts.sum())[None]
    if prep.identity:
        point = float(np.sum(p0[0] * sg))
        vals = np.sum(ps * sg, axis=axes)
    else:
        blocks = _blocks(S, prep.pairs)
        point = float(np.sum(_apply(p0, blocks, prep.Linv_m, prep.Pinv_m)[0] * sg))
        vals = np.sum(_apply(ps, blocks, prep.Linv_s, prep.Pinv_s) * sg, axis=axes)
    a = (1 - level) / 2
    lo, hi = np.quantile(vals, [a, 1 - a])
    return point, float(lo), float(hi)
