"""Checks of the inference code and of the budget/injection rules the paper relies on."""
import itertools
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sentinel_rem.acquisition import Design, hidden_change_batch  # noqa: E402
from sentinel_rem.bits import thin_counts  # noqa: E402
from sentinel_rem.model import stats_from_counts  # noqa: E402
from sentinel_rem.stats import exact_signflip_p, holm, pooled_signflip_p  # noqa: E402

EDGES = [(0, 1), (0, 2), (1, 3), (2, 3), (2, 4), (2, 5)]


def test_exact_signflip_matches_brute_force():
    x = np.array([0.02, 0.01, -0.005, 0.03, 0.015])
    obs = x.mean()
    cnt = 0
    for s in itertools.product([-1, 1], repeat=len(x)):
        cnt += (np.array(s) * np.abs(x)).mean() >= obs - 1e-15
    assert abs(exact_signflip_p(x) - cnt / 2 ** len(x)) < 1e-12


def test_exact_signflip_minimum_p():
    for k in (4, 5, 8):
        assert abs(exact_signflip_p(np.ones(k)) - 2.0 ** -k) < 1e-12
    assert exact_signflip_p(np.ones(5)) < 0.05 < exact_signflip_p(np.ones(4))


def test_holm_known_values():
    p = np.array([0.01, 0.04, 0.03, 0.005])
    # sorted 0.005,0.01,0.03,0.04 -> 0.02,0.03,0.06,0.06 (step-down, monotone)
    assert np.allclose(holm(p), [0.03, 0.06, 0.06, 0.02])


def test_pooled_equals_exact_for_small_k():
    d = [np.array([0.01, 0.02]), np.array([0.03, -0.01, 0.02])]
    assert abs(pooled_signflip_p(d) - exact_signflip_p(np.concatenate(d))) < 1e-12


def test_pooled_null_is_uniformish():
    rng = np.random.default_rng(3)
    ps = [pooled_signflip_p([rng.normal(0, 1, 12) for _ in range(3)], rng, 2000) for _ in range(300)]
    assert 0.02 < np.mean(np.array(ps) < 0.05) < 0.09


def test_change_batch_rule_leaves_five_post_batches():
    for seed in range(200):
        d = Design(n=6, edges=EDGES, T=12, shots=150, n_product=2, mirror_depths=[], bell=True,
                   ghz=False, twirl_masks=0, seed=seed,
                   inject={"enabled": True, "mode": "delay", "delay_us": 4.0, "change_batch": None}).build()
        tau = hidden_change_batch(d)
        assert 5 <= tau <= 8
        assert d.T - tau + 1 >= 5


def test_every_policy_spends_the_same_calibration_shots():
    d = Design(n=6, edges=EDGES, T=12, shots=150, n_product=2, mirror_depths=[], bell=True,
               ghz=False, twirl_masks=0, seed=1).build()
    S = np.array(d.sentinels)
    n = 6
    # build exact-size fake counts
    t0 = {r: {"000000": d.t0_shots_per_sentinel} for r in range(len(S))}
    full = stats_from_counts(t0, S, d.pairs, n)
    sub = stats_from_counts({r: thin_counts(c, d.c0_blocks * d.sentinel_shots, np.random.default_rng(0))
                             for r, c in t0.items()}, S, d.pairs, n)
    per_batch = stats_from_counts({r: {"000000": d.sentinel_shots} for r in range(len(S))}, S, d.pairs, n)
    static_total = full.local[0].sum()
    adaptive_total = sub.local[0].sum() + d.T * per_batch.local[0].sum()
    assert static_total == adaptive_total
    assert static_total == d.sentinel_shots * (d.c0_blocks + d.T) * len(S)
