import sys
from pathlib import Path
import numpy as np
from scipy.stats import fisher_exact
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from repeated_test_baseline import fisher  # noqa: E402


def test_fisher_matches_scipy():
    r = np.random.default_rng(1); k = r.integers(0, 60, 60); kr = r.integers(0, 90, 60)
    want = [fisher_exact([[a, 400 - a], [b, 800 - b]])[1] for a, b in zip(k, kr)]
    assert np.allclose(fisher(k, 400, kr, 800), want, atol=1e-12)
