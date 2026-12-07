"""The two facts the false-alarm proofs rest on, checked exactly on the implementation."""
import itertools
from math import comb

import numpy as np
from scipy.stats import binom

from sentinel_rem.monitor import ExactChangeDetector, SRDetector, _log_jeffreys, _log_mle


def test_exact_mixture_is_a_probability():
    # Prop. 2: the full change-point mixture Q sums to one over all count sequences, and
    # the code's numerator (change points j <= t only) to t / (t + 1).
    for m in (1, 2):
        for t in (1, 2, 3):
            full = code = 0.0
            for ks in itertools.product(range(m + 1), repeat=t + 1):
                d = ExactChangeDetector(1)
                d.k_hist = [np.array([[k, 0.0]]) for k in ks]
                d.m_hist = [np.array([[m, 1.0]]) for _ in ks]
                K, M = float(sum(ks)), float(m * (t + 1))
                lc = d.log_stat()[0, 0] + _log_mle(np.array(K), np.array(M))
                lf = np.logaddexp(lc, -np.log(t + 1.0) + _log_jeffreys(np.array(K), np.array(M)))
                c = np.prod([comb(m, k) for k in ks])
                full += c * np.exp(lf)
                code += c * np.exp(lc)
            assert abs(full - 1) < 1e-10
            assert abs(code - t / (t + 1)) < 1e-10


def test_sr_evalue_has_mean_one_for_known_rate():
    # Prop. 1: with the true rate as reference, E[E_t] = 1, including when s * p0 is clipped.
    for p0 in (0.002, 0.03, 0.3):
        m = 200
        det = SRDetector(1)
        big = 10**12
        det.anchor = np.array([[[(1 - p0) * big, p0 * big], [0.5 * big, 0.5 * big]]])
        ks = np.arange(m + 1)
        L = np.zeros((m + 1, 2, 2))
        L[:, 0, 1], L[:, 0, 0], L[:, 1, 1] = ks, m - ks, m
        ev = np.exp([det.log_evalues(L[i:i + 1])[0, 0] for i in range(m + 1)])
        assert abs(np.sum(binom.pmf(ks, m, p0) * ev) - 1) < 1e-8


def test_fresh_restart_drops_the_alarm_batch():
    d = ExactChangeDetector(1, alpha_run=0.5, reset_mode="fresh")
    d.seed(np.array([[[990, 10], [990, 10]]], float))
    big = np.array([[[700, 300], [700, 300]]], float)
    assert d.update(big)["alarm"]
    assert d.k_hist == [] and d.m_hist == []


def test_thresholds_match_the_paper():
    # Table "Detector thresholds": n = 6, four sentinel circuits
    import math
    from sentinel_rem.model import SentinelStats
    from sentinel_rem.policies import Sentinel, default_policies
    n, ns = 6, 4
    loc = np.zeros((n, 2, 2)); loc[:, :, 0] = 400; loc[:, 0, 1] = 4; loc[:, 1, 0] = 8
    circ = np.zeros((ns, n, 2, 2)); circ[:, :, 0, :] = loc[None, :, 0, :] / 2
    st = SentinelStats(loc, np.zeros((0, 4, 4)), circ)
    pols = {p.name: p for p in default_policies(n, [], {"policy": {}})}
    for p in pols.values():
        p.start(st, st)
    assert math.isclose(pols["sentinel"].det.log_threshold, math.log(2 * n / 0.002))
    assert math.isclose(pols["sentinel_certified"].det.log_threshold, math.log(ns * n / 0.024))
    pooled = Sentinel(n, [], detector="exact")
    pooled.start(st, st)
    assert math.isclose(pooled.det.log_threshold, math.log(2 * n / 0.024))


def test_empty_split_channels_never_alarm():
    d = ExactChangeDetector(1, alpha_run=0.999)
    d.seed(np.zeros((1, 2, 2)))
    for _ in range(30):
        assert not d.update(np.zeros((1, 2, 2)))["alarm"]
