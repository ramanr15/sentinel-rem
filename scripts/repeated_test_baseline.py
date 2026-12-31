"""An ordinary two-sample test repeated after every batch, against the pooled certified test (post hoc, simulation).

Fisher's exact test (two-sided) of each batch against a reference, Bonferroni over the 2n pooled channels. Reference:
the calibration block, or all earlier counts. Level per batch: 0.01, or 0.024/24 so that a session of 24 batches keeps
the 2.4% bound of the certified test. "shrinking" is the certified test with the first-segment level 6 alpha / pi^2
of the corollary on one budget per session. Base rate 0.03, 200 shots per circuit; the change hits one qubit at batch 9.
Detection: first alarm in batches 9 to 15, among sessions without an earlier alarm.

    python scripts/repeated_test_baseline.py
Output: results/review/repeated_test_baseline.csv
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import hypergeom
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "scripts"))
from pooled_design import draw, pool, alarms_cert, step_rates, ALPHA

T, TAU, M_SHOTS, BASE = 24, 9, 200, 0.03


def fisher(k, m, kr, mr):
    """Two-sided exact p-values for k of m against kr of mr (arrays k, kr; scalar m, mr)."""
    tot = k + kr; p = np.empty(k.shape)
    for s in np.unique(tot):
        x = np.arange(max(0, s - mr), min(s, m) + 1); pm = hypergeom.pmf(x, m + mr, s, m); o = np.argsort(pm); c = np.cumsum(pm[o])
        table = c[np.searchsorted(pm[o], pm * (1 + 1e-7), side="right") - 1]
        i = tot == s; p[i] = table[k[i] - x[0]]
    return p


def repeated(K, M, level, running):
    al = np.zeros(K.shape[:2], bool); kr, mr = K[:, 0].copy(), int(M[0])
    for t in range(1, K.shape[1]):
        al[:, t] = (fisher(K[:, t], int(M[t]), kr, mr) <= level / K.shape[2]).any(1)
        if running:
            kr, mr = kr + K[:, t], mr + int(M[t])
    return al


def main():
    rows = []
    for n, N in ((6, 2000), (54, 1000)):
        C = 2 * n
        rules = {"pooled certified": lambda K, M: alarms_cert(K, M, np.log(C / ALPHA)),
                 "pooled certified, shrinking (first segment)": lambda K, M: alarms_cert(K, M, np.log(C / ALPHA * np.pi ** 2 / 6))}
        for lab, lev in (("1% per batch", 0.01), ("2.4% per session", ALPHA / T)):
            for ref, run in (("calibration block", False), ("all earlier counts", True)):
                rules[f"repeated Fisher, {ref}, {lab}"] = lambda K, M, lev=lev, run=run: repeated(K, M, lev, run)
        for delta in (0.0, 0.02, 0.04, 0.08):
            R = step_rates(np.full(4 * n, BASE), 0 if delta else None, delta, T, TAU)
            K, M = draw(np.random.default_rng([31, n, int(1000 * delta)]), R, M_SHOTS, N); K, M = pool(K), 2 * M
            for name, f in rules.items():
                al = f(K, M)
                if not delta:
                    v = al.any(1).mean(); den = N
                else:
                    quiet = ~al[:, :TAU].any(1); den = int(quiet.sum()); v = al[quiet][:, TAU:TAU + 7].any(1).mean()
                rows.append({"n": n, "rule": name, "delta": delta, "share": round(float(v), 4), "sessions": den})
    d = pd.DataFrame(rows); out = ROOT / "results/review/repeated_test_baseline.csv"; d.to_csv(out, index=False)
    print(d.pivot_table(index=["rule"], columns=["n", "delta"], values="share", sort=False).to_string())


if __name__ == "__main__":
    main()
