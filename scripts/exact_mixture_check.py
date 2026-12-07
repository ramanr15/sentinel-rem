"""Exact (enumeration) check that the numerator of the plug-in-free statistic is a proper,
consistent sequential probability, as Proposition 2 requires.

For small m and t we enumerate every count sequence (k_0, ..., k_t), weight each by its
binomial coefficients, and sum the full mixture Q (all change points, including j > t) and
the code's numerator (j <= t only). The full Q must sum to exactly one at every t, which
is consistency; the code's numerator must sum to at most one.

    python scripts/exact_mixture_check.py
"""
import itertools
import sys
from math import comb
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.monitor import ExactChangeDetector, _log_jeffreys, _log_mle  # noqa: E402

for m in (1, 2, 3):
    for t in (1, 2, 3, 4):
        tot_full = tot_code = 0.0
        for ks in itertools.product(range(m + 1), repeat=t + 1):
            d = ExactChangeDetector(1)
            d.k_hist = [np.array([[k, 0.0]]) for k in ks]
            d.m_hist = [np.array([[m, 1.0]]) for _ in ks]
            K, M = sum(ks), m * (t + 1)
            code = d.log_stat()[0, 0] + _log_mle(np.array(float(K)), np.array(float(M)))
            full = np.logaddexp(code, -np.log(t + 1.0) + _log_jeffreys(np.array(float(K)), np.array(float(M))))
            coef = np.prod([comb(m, k) for k in ks])
            tot_full += coef * np.exp(full)
            tot_code += coef * np.exp(code)
        print(f"m={m} t={t}: sum of full Q = {tot_full:.12f}, sum of code numerator = {tot_code:.6f}")

# Proposition 1: with a known reference rate, the code's batch e-value has expectation one.
from scipy.stats import binom  # noqa: E402
from sentinel_rem.monitor import SRDetector  # noqa: E402

for p0 in (0.001, 0.013, 0.05, 0.3, 0.49):
    for m in (50, 400):
        det = SRDetector(1)
        big = 10**12
        det.anchor = np.array([[[(1 - p0) * big, p0 * big], [0.5 * big, 0.5 * big]]])
        ks = np.arange(m + 1)
        L = np.zeros((m + 1, 2, 2))
        L[:, 0, 1], L[:, 0, 0] = ks, m - ks
        L[:, 1, 1] = m
        ev = np.array([np.exp(det.log_evalues(L[i:i + 1])[0, 0]) for i in range(m + 1)])
        print(f"SR e-value, p0={p0}, m={m}: E[E_t] = {np.sum(binom.pmf(ks, m, p0) * ev):.10f}")
