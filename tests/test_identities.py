"""Unit tests for the mathematical identities the paper relies on (review request 4.9).

    python -m pytest tests/test_identities.py -q
"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.local_restart import ChannelLocalDetector  # noqa: E402
from sentinel_rem.monitor import ExactChangeDetector, _log_jeffreys, _log_mle  # noqa: E402


def loc(k, m):
    x = np.zeros((1, 2, 2)); x[0, 1, 0], x[0, 1, 1], x[0, 0, 0] = k, m - k, 1
    return x


def test_threshold_is_log_C_over_alpha():
    for C in (24, 216, 800):
        d = ExactChangeDetector(n=1, alpha_run=0.024, reset_mode="fresh", channels=C)
        assert abs(d.log_threshold - np.log(C / 0.024)) < 1e-12


def test_kt_regret_bound_used_in_prop7():
    # log J(k, M) >= log Lhat(k, M) - (1/2) log M - log 2 for all k, M
    for M in list(range(1, 300)) + [1000, 5000, 20000]:
        k = np.arange(M + 1, dtype=float)
        gap = _log_jeffreys(k, float(M)) - _log_mle(k, float(M)) + 0.5 * np.log(M) + np.log(2)
        assert gap.min() >= -1e-9


def test_prop7_sufficient_condition_pathwise():
    # whenever the Prop. 7 condition holds for the true change row, the statistic is above threshold
    rng = np.random.default_rng(0)
    C, alpha, ch = 24, 0.024, 7
    held = 0
    for _ in range(200):
        d = ExactChangeDetector(n=1, alpha_run=alpha, reset_mode="fresh", channels=C)
        k0 = rng.binomial(400, 0.03); d.seed(loc(k0, 400))
        K0, M0, K1, M1 = k0, 400, 0, 0
        for t in range(1, 13):
            k = rng.binomial(200, 0.03 + (0.08 if t >= ch else 0.0))
            d.k_hist.append(np.array([[0.0, k]])); d.m_hist.append(np.array([[1.0, 200.0]]))
            if t < ch:
                K0, M0 = K0 + k, M0 + 200
            else:
                K1, M1 = K1 + k, M1 + 200
                G = _log_mle(K0, M0) + _log_mle(K1, M1) - _log_mle(K0 + K1, M0 + M1)
                bound = G - np.log(ch * (ch + 1)) - 0.5 * np.log(M0 * M1) - 2 * np.log(2)
                stat = float(d.log_stat()[0, 1])
                assert stat >= bound - 1e-9
                held += 1
    assert held > 0


def test_channel_local_equals_frozen_detector_before_restart():
    rng = np.random.default_rng(1)
    R = 12
    def batch(m):
        x = np.zeros((R, 2, 2)); k = rng.binomial(m, 0.03, size=R)
        x[:, 1, 0], x[:, 1, 1] = k, m - k
        return x
    s = batch(400)
    a = ExactChangeDetector(n=R, alpha_run=0.024, reset_mode="fresh", channels=R)
    b = ChannelLocalDetector(0.024, R)
    a.seed(s); b.seed(s)
    for _ in range(6):
        x = batch(200)
        assert abs(a.update(x)["max_logR"] - b.update(x)["max_logR"]) < 1e-9


def test_false_alarm_rate_below_bound_null():
    # Prop. 2 / 3: change-free sessions, fresh restarts; empirical rate of any alarm <= alpha_run
    rng = np.random.default_rng(2)
    alarms, N = 0, 400
    for _ in range(N):
        d = ExactChangeDetector(n=1, alpha_run=0.024, reset_mode="fresh", channels=1)
        d.seed(loc(rng.binomial(400, 0.03), 400))
        for _t in range(12):
            if d.update(loc(rng.binomial(200, 0.03), 200))["alarm"]:
                alarms += 1
                break
    assert alarms / N <= 0.024 + 3 * np.sqrt(0.024 * 0.976 / N)
