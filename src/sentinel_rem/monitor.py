"""Sequential e-value drift monitor for readout channels.

For every (qubit, prepared bit) channel we test, batch by batch, whether the flip
rate seen on the interleaved sentinels is still the rate estimated since the last
reset. Each batch yields a mixture likelihood-ratio e-value

    E_t = mean_s  Bin(k_t; m_t, s*p0) / Bin(k_t; m_t, p0),   s in SHIFTS,

which has expectation <= 1 under "no change" (for a known p0). The e-values feed a
Shiryaev-Roberts e-detector R_t = (R_{t-1} + 1) E_t; an alarm is raised when any
channel exceeds C / alpha (C = number of channels), which bounds the false-alarm
rate per batch by roughly alpha whatever the stopping rule (Shin, Ramdas &
Rinaldo, "E-detectors", 2024). p0 is a plug-in estimate from all sentinel data
since the last reset; a warm-up period keeps its error small. The guarantee is
exact only for a known p0. With the plug-in it is approximate, so we do not call
the detector "anytime-valid" without qualification: its false-alarm rate is
verified empirically (no-drift simulations at several sizes, and the pre-change
batches of every hardware session).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.special import logsumexp

SHIFTS = (0.4, 0.6, 1.6, 2.2, 3.0)


@dataclass
class SRDetector:
    n: int
    alpha: float = 0.002
    warmup: int = 2
    shifts: tuple = SHIFTS
    prior: float = 0.5
    anchor: np.ndarray = field(default=None)   # (n, 2, 2) counts since reset
    logR: np.ndarray = field(default=None)     # (n, 2)
    since_reset: int = 0
    history: list = field(default_factory=list)

    def __post_init__(self):
        self.anchor = np.zeros((self.n, 2, 2)) if self.anchor is None else self.anchor
        self.logR = np.full((self.n, 2), -np.inf)

    @property
    def log_threshold(self) -> float:
        return float(np.log(2 * self.n / self.alpha))

    def seed(self, local_counts: np.ndarray):
        """Initialise the anchor from an initial calibration block."""
        self.anchor = self.anchor + local_counts
        self.since_reset = max(self.since_reset, self.warmup)

    def reset(self, local_counts: np.ndarray | None = None):
        self.anchor = np.zeros((self.n, 2, 2)) if local_counts is None else local_counts.copy()
        self.logR = np.full((self.n, 2), -np.inf)
        self.since_reset = 1 if local_counts is not None else 0

    def log_evalues(self, local_add: np.ndarray) -> np.ndarray:
        flips = np.stack([local_add[:, 0, 1], local_add[:, 1, 0]], axis=1)    # (n, 2)
        tot = local_add.sum(-1)                                                  # (n, 2)
        af = np.stack([self.anchor[:, 0, 1], self.anchor[:, 1, 0]], axis=1)
        at = self.anchor.sum(-1)
        p0 = np.clip((af + self.prior) / (at + 2 * self.prior), 1e-4, 0.5)
        terms = []
        for s in self.shifts:
            p1 = np.clip(s * p0, 1e-4, 0.5)
            terms.append(flips * (np.log(p1) - np.log(p0)) + (tot - flips) * (np.log1p(-p1) - np.log1p(-p0)))
        return logsumexp(np.stack(terms), axis=0) - np.log(len(self.shifts))

    def update(self, local_add: np.ndarray) -> dict:
        """Process one batch. Returns a record; record['alarm'] is True on detection."""
        rec = {"monitoring": self.since_reset >= self.warmup, "alarm": False,
               "max_logR": float("nan"), "log_threshold": self.log_threshold}
        if rec["monitoring"]:
            logE = self.log_evalues(local_add)
            self.logR = np.logaddexp(self.logR, 0.0) + logE
            rec["max_logR"] = float(self.logR.max())
            argmax = np.unravel_index(int(np.argmax(self.logR)), self.logR.shape)
            rec["channel"] = [int(argmax[0]), int(argmax[1])]
            if self.logR.max() >= self.log_threshold:
                rec["alarm"] = True
                self.reset(local_add)
                self.history.append(rec)
                return rec
        self.anchor = self.anchor + local_add
        self.since_reset += 1
        self.history.append(rec)
        return rec


def _log_jeffreys(k, m):
    """Log marginal likelihood of a Bernoulli sequence with k ones in m trials under Beta(1/2, 1/2)."""
    from scipy.special import betaln
    return betaln(k + 0.5, m - k + 0.5) - betaln(0.5, 0.5)


def _log_mle(k, m):
    with np.errstate(divide="ignore", invalid="ignore"):
        a = np.where(k > 0, k * np.log(np.where(k > 0, k / np.maximum(m, 1), 1.0)), 0.0)
        b = np.where(m - k > 0, (m - k) * np.log(np.where(m - k > 0, (m - k) / np.maximum(m, 1), 1.0)), 0.0)
    return a + b


@dataclass
class ExactChangeDetector:
    """Change detector with an exact, plug-in-free false-alarm guarantee.

    For every channel and every candidate change batch j the numerator is the
    two-segment Jeffreys (Beta-binomial) marginal likelihood of the data, one
    segment before j and one from j on, mixed over j with weights 1/(j(j+1)).
    The denominator is the maximised likelihood of the "rate never changed"
    null. For any constant true rate p the ratio is bounded by a non-negative
    martingale with mean one (universal inference: Wasserman, Ramdas &
    Balakrishnan, PNAS 2020), so by Ville's inequality

        P_p( any alarm in the run ) <= alpha_run       for every p,

    with a union bound over the 2n channels. There is no plug-in estimate of the
    reference rate and no asymptotics. The price is a larger evidence
    requirement (roughly log M extra nats for M shots), i.e. a little power.
    """
    n: int
    alpha_run: float = 0.024
    k_hist: list = field(default_factory=list)    # per-batch flip counts (n, 2); index 0 = seed
    m_hist: list = field(default_factory=list)
    history: list = field(default_factory=list)
    warmup: int = 0

    @property
    def log_threshold(self) -> float:
        return float(np.log(2 * self.n / self.alpha_run))

    @staticmethod
    def _split(local):
        k = np.stack([local[:, 0, 1], local[:, 1, 0]], axis=1).astype(float)
        m = local.sum(-1).astype(float)
        return k, m

    def seed(self, local_counts):
        k, m = self._split(local_counts)
        self.k_hist, self.m_hist = [k], [m]

    def reset(self, local_counts=None):
        if local_counts is None:
            self.k_hist, self.m_hist = [], []
        else:
            self.seed(local_counts)

    def log_stat(self) -> np.ndarray:
        K = np.cumsum(np.stack(self.k_hist), axis=0)   # (L, n, 2)
        M = np.cumsum(np.stack(self.m_hist), axis=0)
        L = K.shape[0]
        if L < 2:
            return np.full(K.shape[1:], -np.inf)
        Kt, Mt = K[-1], M[-1]
        terms = []
        for j in range(1, L):                           # change at history index j (j >= 1)
            kp, mp = K[j - 1], M[j - 1]
            lw = -np.log(j * (j + 1.0))
            terms.append(lw + _log_jeffreys(kp, mp) + _log_jeffreys(Kt - kp, Mt - mp))
        return logsumexp(np.stack(terms), axis=0) - _log_mle(Kt, Mt)

    def update(self, local_add) -> dict:
        k, m = self._split(local_add)
        self.k_hist.append(k)
        self.m_hist.append(m)
        s = self.log_stat()
        rec = {"monitoring": True, "alarm": bool(s.max() >= self.log_threshold),
               "max_logR": float(s.max()), "log_threshold": self.log_threshold}
        if rec["alarm"]:
            self.reset(local_add)
        self.history.append(rec)
        return rec
