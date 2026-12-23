"""Dependence sensitivity for the preregistered first-period comparison (review request 5.2).

The 16 first-period sessions (docs/PLAN_CERTIFIED.md, endpoint P1: session is the unit) are
reanalysed with their dependence made explicit:

1. Estimands, each with its own 95% interval:
   session-weighted mean of static - certified error (the P1 estimand);
   block-weighted mean (each of the five qubit blocks counts once);
   device-weighted mean (Garnet and Emerald count once each);
   random-effects mean with a block random intercept (REML).
2. Exact sign-flip p-values at every level: sessions (P1, independence assumed), blocks,
   provider calibration sets, devices.
3. Intra-block correlation sensitivity: for an assumed correlation rho between sessions of one
   block, the variance of the session-weighted mean is s^2/N^2 * sum_b n_b (1 + (n_b - 1) rho);
   the 95% interval (t with the number of blocks minus one degrees of freedom, the conservative
   choice) and the tipping-point rho at which the interval first reaches zero. The REML
   estimate of rho is reported beside it.

    python scripts/dependence_sensitivity.py
Output: results/dependence_sensitivity.json
"""
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
s = pd.read_csv(ROOT / "results/certified_prospective/sessions.csv")
s["d"] = s.product_static - s.product_sentinel_certified
NAMES = {(5, 6, 10, 11, 15, 16): "E", (40, 41, 46, 47, 50, 51): "A", (11, 12, 19, 20, 27, 28): "B",
         (8, 9, 10, 16, 17, 18): "C", (23, 24, 31, 32, 39, 40): "D"}
lay = lambda r: tuple(sorted(json.loads((ROOT / "configs" / (r.split("_", 1)[1] + ".json")).read_text())["hardware"]["layout"]))
s["blk"] = [NAMES[lay(r)] for r in s.run]
s["calset"] = [d + ":" + next(iter(set(json.loads((ROOT / "runs" / r / "calibration_ids.json").read_text()).values())))[:8]
               for d, r in zip(s.device, s.run)]


def signflip(x):
    x = np.asarray(x); obs = x.mean(); k = len(x)
    sims = [np.mean(x * np.array(sg)) for sg in itertools.product((1, -1), repeat=k)]
    return float(np.mean(np.array(sims) >= obs - 1e-15))


def tci(x):
    x = np.asarray(x); k = len(x)
    if k < 2:
        return [float("nan")] * 2
    h = stats.t.ppf(0.975, k - 1) * x.std(ddof=1) / np.sqrt(k)
    return [float(x.mean() - h), float(x.mean() + h)]


def reml_block(d, g):
    """One-way random effects by REML (grid over the between-block SD)."""
    groups = [d[g == u] for u in np.unique(g)]
    best = None
    for tau in np.linspace(0, 0.03, 601):
        for sig in np.linspace(0.005, 0.05, 181):
            V_inv_sum, wsum, wy, ll = 0.0, 0.0, 0.0, 0.0
            parts = []
            for y in groups:
                n = len(y); V = sig ** 2 * np.eye(n) + tau ** 2 * np.ones((n, n))
                Vi = np.linalg.inv(V); one = np.ones(n)
                parts.append((y, V, Vi, one))
                wsum += one @ Vi @ one; wy += one @ Vi @ y
            mu = wy / wsum
            for y, V, Vi, one in parts:
                r = y - mu
                ll += -0.5 * (np.linalg.slogdet(V)[1] + r @ Vi @ r)
            ll += -0.5 * np.log(wsum)
            if best is None or ll > best[0]:
                best = (ll, tau, sig, mu, 1 / np.sqrt(wsum))
    _, tau, sig, mu, se = best
    k = len(groups)
    h = stats.t.ppf(0.975, k - 1) * se
    return {"mean": float(mu), "se": float(se), "ci95_t_blocks_minus_1": [float(mu - h), float(mu + h)],
            "between_block_sd": float(tau), "within_block_sd": float(sig), "icc": float(tau ** 2 / (tau ** 2 + sig ** 2))}


d = s.d.values
blk_means = s.groupby("blk").d.mean()
dev_means = s.groupby("device").d.mean()
cal_means = s.groupby("calset").d.mean()
out = {
    "sessions": int(len(s)), "blocks": {k: int(v) for k, v in s.blk.value_counts().items()},
    "estimands": {
        "session_weighted (P1)": {"mean": float(d.mean()), "ci95_t": tci(d)},
        "block_weighted": {"mean": float(blk_means.mean()), "ci95_t": tci(blk_means.values)},
        "device_weighted": {"mean": float(dev_means.mean()), "values": {k: float(v) for k, v in dev_means.items()}},
        "random_effects_block": reml_block(d, s.blk.values),
    },
    "exact_signflip": {
        "sessions (P1, preregistered)": {"units": len(d), "favouring": int((d > 0).sum()), "p": signflip(d)},
        "blocks": {"units": len(blk_means), "favouring": int((blk_means > 0).sum()), "p": signflip(blk_means.values)},
        "calibration_sets": {"units": len(cal_means), "favouring": int((cal_means > 0).sum()), "p": signflip(cal_means.values)},
        "devices": {"units": len(dev_means), "favouring": int((dev_means > 0).sum()), "p": signflip(dev_means.values)},
    },
}
# intra-block correlation sensitivity
N, sd = len(d), d.std(ddof=1)
nb = s.blk.value_counts().values
kdf = len(nb) - 1
rows = []
for rho in (0.0, 0.1, 0.25, 0.5, 0.75, 1.0):
    se = sd / N * np.sqrt(np.sum(nb * (1 + (nb - 1) * rho)))
    h = stats.t.ppf(0.975, kdf) * se
    rows.append({"rho": rho, "se": float(se), "ci95": [float(d.mean() - h), float(d.mean() + h)],
                 "one_sided_p_t": float(stats.t.sf(d.mean() / se, kdf))})
out["icc_sensitivity"] = rows
# tipping point
lo = lambda r: d.mean() - stats.t.ppf(0.975, kdf) * sd / N * np.sqrt(np.sum(nb * (1 + (nb - 1) * r)))
grid = np.linspace(0, 1, 10001)
tip = next((float(r) for r in grid if lo(r) <= 0), None)
out["tipping_point_rho"] = tip
(ROOT / "results" / "dependence_sensitivity.json").write_text(json.dumps(out, indent=2))
print(json.dumps(out, indent=1))
