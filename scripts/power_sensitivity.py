"""Sensitivity of the session-level sign-flip test to a smaller effect and to more
heterogeneity between sessions (review request). Session differences are simulated as
D_i = mu + u_i + e_i, u_i ~ N(0, tau^2) between sessions, e_i ~ N(0, se_i^2) within, with
se_i resampled from the eight E1 sessions. Reports the power of the one-sided exact
sign-flip test on the mean at alpha = 0.05 and 0.01, for 8 and 16 sessions.

    python scripts/power_sensitivity.py --out results/power_sensitivity
"""
import argparse, itertools
from pathlib import Path
import numpy as np, pandas as pd

ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--sims", type=int, default=4000)
a = ap.parse_args()
d = pd.read_csv("results/e1/per_session.csv")
d = d[(d.kind == "product") & (d.baseline == "static")]
D = d.mean_diff.values; se = ((d.ci_hi - d.ci_lo) / 3.92).values
mu0 = D.mean(); tau0 = np.sqrt(max(D.var(ddof=1) - (se ** 2).mean(), 1e-12))
rng = np.random.default_rng(0)
signs = {n: np.array(list(itertools.product([1, -1], repeat=n))) for n in (8, 16)}
rows = []
for n in (8, 16):
    S = signs[n]
    for fm in (1.0, 0.5, 0.25, 0.1):
        for ft in (1.0, 2.0, 4.0):
            mu, tau = fm * mu0, ft * tau0
            x = mu + rng.normal(0, tau, (a.sims, n)) + rng.normal(0, 1, (a.sims, n)) * rng.choice(se, (a.sims, n))
            obs = x.mean(1)
            null = x @ S.T / n                        # sims x 2^n
            p = (null >= obs[:, None] - 1e-15).mean(1)
            rows.append({"sessions": n, "effect_frac": fm, "effect": mu, "tau_frac": ft, "tau": tau,
                         "power_0.05": (p <= 0.05).mean(), "power_0.01": (p <= 0.01).mean()})
r = pd.DataFrame(rows); Path(a.out).mkdir(parents=True, exist_ok=True)
r.to_csv(Path(a.out) / "power_sensitivity.csv", index=False)
print(f"observed mean difference {mu0:.4f}, between-session SD {tau0:.4f}, mean within-session SE {se.mean():.4f}")
print(r.round(3).to_string(index=False))
