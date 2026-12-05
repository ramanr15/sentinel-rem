"""Sensitivity of the plug-in Shiryaev-Roberts e-value to error in the reference rate.

For a batch with m shots on a channel whose true rate is p0, the plug-in e-value
E = mean_s Bin(k; m, s*ph)/Bin(k; m, ph) has conditional expectation

    E_p0[E | ph] = mean_s (1 + (s-1) * d)^m,     d = (p0 - ph)/(1 - ph),

exactly (binomial moment generating function). It equals 1 iff ph = p0 and grows
with m|d|. We evaluate it for the hardware operating point and average it over
the sampling distribution of ph after N reference shots.

    python scripts/plugin_sensitivity.py
"""
import numpy as np
from scipy.stats import binom

SHIFTS = np.array([0.4, 0.6, 1.6, 2.2, 3.0])


def cond_mean(p0, ph, m):
    d = (p0 - ph) / (1 - ph)
    return np.mean([(1 + (s - 1) * d) ** m for s in SHIFTS], axis=0)


def check(p0=0.013, ph=0.011, m=400):
    """Exact expectation by summing over the binomial distribution of k."""
    k = np.arange(m + 1)
    e = np.mean([np.exp(k * np.log(s) + (m - k) * (np.log1p(-s * ph) - np.log1p(-ph))) for s in SHIFTS], 0)
    return float(np.sum(binom.pmf(k, m, p0) * e)), cond_mean(p0, ph, m)


def main():
    mc, fm = check()
    print(f"Direct summation check: {mc:.4f} vs formula {fm:.4f}")
    m = 400
    print("p0      N      mean inflation  median   P(inflation>2)   relative SE of ph")
    for p0 in (0.009, 0.013, 0.05):
        for N in (800, 1600, 4000, 8000):
            K = np.arange(0, N + 1)
            w = binom.pmf(K, N, p0)
            ph = np.clip((K + 0.5) / (N + 1), 1e-4, 0.5)
            f = cond_mean(p0, ph, m)
            order = np.argsort(f)
            cdf = np.cumsum(w[order])
            med = f[order][np.searchsorted(cdf, 0.5)]
            print(f"{p0:<7} {N:<6} {np.sum(w * f):12.3g} {med:9.3f} {np.sum(w[f > 2]):10.3f} "
                  f"{np.sqrt(p0 * (1 - p0) / N) / p0:14.2f}")


if __name__ == "__main__":
    main()
