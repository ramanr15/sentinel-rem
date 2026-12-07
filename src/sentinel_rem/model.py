"""Bayesian readout model: local asymmetric channels plus disjoint pair blocks.

Sufficient statistics are Dirichlet pseudo-counts, so exponential forgetting is a
one-line operation and posterior samples are cheap. Matrices are row-stochastic
``M[prepared, observed]``.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .bits import counts_to_arrays


@dataclass
class SentinelStats:
    """Counts added by one block of sentinel (basis-state) circuits."""
    local: np.ndarray  # (n, 2, 2)  [qubit, prepared bit, observed bit]
    pair: np.ndarray   # (m, 4, 4)  [pair, prepared pattern, observed pattern]
    circ: np.ndarray | None = None  # (ns, n, 2, 2) the same counts kept per sentinel circuit

    @property
    def shots(self) -> float:
        return float(self.local[0].sum()) if len(self.local) else 0.0


def stats_from_counts(sentinel_counts: dict, sentinels: np.ndarray, pairs, n: int) -> SentinelStats:
    """``sentinel_counts`` maps sentinel row index -> Qiskit counts dict."""
    local = np.zeros((n, 2, 2))
    pair = np.zeros((len(pairs), 4, 4))
    circ = np.zeros((len(sentinels), n, 2, 2))
    for r, counts in sentinel_counts.items():
        s = sentinels[int(r)]
        bits, w = counts_to_arrays(counts, n)
        if len(w) == 0:
            continue
        for q in range(n):
            c1, c0 = w[bits[:, q] == 1].sum(), w[bits[:, q] == 0].sum()
            local[q, s[q], 1] += c1
            local[q, s[q], 0] += c0
            circ[int(r), q, s[q], 1] += c1
            circ[int(r), q, s[q], 0] += c0
        for k, (i, j) in enumerate(pairs):
            obs = 2 * bits[:, i] + bits[:, j]
            pair[k, 2 * s[i] + s[j]] += np.bincount(obs, weights=w, minlength=4)
    return SentinelStats(local, pair, circ)


@dataclass
class ReadoutPosterior:
    n: int
    pairs: list
    prior: float = 0.5
    local: np.ndarray = field(default=None)
    pair: np.ndarray = field(default=None)

    def __post_init__(self):
        if self.local is None:
            self.local = np.full((self.n, 2, 2), self.prior)
        if self.pair is None:
            self.pair = np.full((len(self.pairs), 4, 4), self.prior)

    def copy(self) -> "ReadoutPosterior":
        return ReadoutPosterior(self.n, list(self.pairs), self.prior, self.local.copy(), self.pair.copy())

    def reset(self):
        self.local[:] = self.prior
        self.pair[:] = self.prior

    def decay(self, lam: float):
        """Exponential forgetting towards the prior."""
        self.local = self.prior + lam * (self.local - self.prior)
        self.pair = self.prior + lam * (self.pair - self.prior)

    def add(self, st: SentinelStats, weight: float = 1.0):
        self.local = self.local + weight * st.local
        if len(self.pairs):          # a local-only model ignores the pair statistics
            self.pair = self.pair + weight * st.pair

    # ----- point estimates -------------------------------------------------
    def mean_local(self) -> np.ndarray:
        return self.local / self.local.sum(-1, keepdims=True)

    def mean_pair(self) -> np.ndarray:
        return self.pair / self.pair.sum(-1, keepdims=True)

    # ----- posterior samples ----------------------------------------------
    def sample(self, rng: np.random.Generator, R: int):
        gl = rng.gamma(np.broadcast_to(self.local, (R,) + self.local.shape))
        gp = rng.gamma(np.broadcast_to(self.pair, (R,) + self.pair.shape))
        return gl / gl.sum(-1, keepdims=True), gp / np.maximum(gp.sum(-1, keepdims=True), 1e-300)

    # ----- predictive score of new data (Dirichlet-multinomial, local channels)
    def log_predictive(self, st: SentinelStats) -> float:
        from scipy.special import gammaln
        a, x = self.local, st.local
        return float(np.sum(gammaln(a.sum(-1)) - gammaln(a.sum(-1) + x.sum(-1))
                            + np.sum(gammaln(a + x) - gammaln(a), -1)))


@dataclass
class ModelView:
    """What a policy hands to the mitigator for one batch: a mixture of posteriors."""
    components: list  # list[ReadoutPosterior]
    weights: np.ndarray
    pairs: list = field(default_factory=list)
    identity: bool = False
    fixed: tuple | None = None  # (local, pair) exact matrices, e.g. oracle

    def __post_init__(self):
        if not self.pairs and self.components:
            self.pairs = list(self.components[0].pairs)

    def mean(self):
        if self.fixed is not None:
            return self.fixed
        L = sum(w * c.mean_local() for w, c in zip(self.weights, self.components))
        P = sum(w * c.mean_pair() for w, c in zip(self.weights, self.components))
        return L, P

    def sample(self, rng, R):
        if self.fixed is not None:
            L, P = self.fixed
            return np.broadcast_to(L, (R,) + L.shape), np.broadcast_to(P, (R,) + P.shape)
        k = rng.choice(len(self.components), size=R, p=self.weights)
        Ls, Ps = [], []
        for c in range(len(self.components)):
            r = int(np.sum(k == c))
            if r:
                l, p = self.components[c].sample(rng, r)
                Ls.append(l)
                Ps.append(p)
        return np.concatenate(Ls), np.concatenate(Ps)
