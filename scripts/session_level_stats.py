"""Session-level hardware statistics.

The session is the unit of replication. For each injected session: mean post-change
difference (baseline - SENTINEL) with a 95% interval, exact one-sided sign-flip p,
lag-1 autocorrelation of the per-batch differences, and the relative reduction with
a 95% interval. Across sessions: number of sessions favouring SENTINEL and Fisher's
combination of the per-session p-values. Coverage is reported with its denominator
and a 95% interval from a batch-cluster bootstrap.

    python scripts/session_level_stats.py --runs runs/garnet_s1 runs/garnet_s2 runs/garnet_s3 --out results/session_level
"""
from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.stats import exact_signflip_p  # noqa: E402

B = 20000


def boot_mean_ci(d, rng):
    """Moving-block bootstrap (block 2) interval for the mean of a short series."""
    d = np.asarray(d, float)
    k = len(d)
    L = 2 if k >= 4 else 1
    starts = np.arange(k - L + 1)
    nb = int(np.ceil(k / L))
    idx = rng.choice(starts, size=(B, nb))
    samp = np.concatenate([d[idx + j][:, :, None] for j in range(L)], axis=2).reshape(B, -1)[:, :k]
    m = samp.mean(1)
    return np.percentile(m, [2.5, 97.5])


def ratio_ci(a, b, rng):
    """Interval for 1 - mean(b)/mean(a) by resampling batches jointly."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    k = len(a)
    idx = rng.integers(0, k, size=(B, k))
    r = 1 - b[idx].mean(1) / a[idx].mean(1)
    return np.percentile(r, [2.5, 97.5])


def lag1(d):
    d = np.asarray(d, float) - np.mean(d)
    return float((d[:-1] * d[1:]).sum() / (d * d).sum()) if len(d) > 2 and (d * d).sum() > 0 else np.nan


def coverage_ci(obs, rng):
    """Coverage with a batch-cluster bootstrap interval."""
    g = obs.groupby("t").covered.agg(["sum", "count"])
    s, c = g["sum"].values, g["count"].values
    idx = rng.integers(0, len(s), size=(B, len(s)))
    cov = s[idx].sum(1) / c[idx].sum(1)
    return float(s.sum() / c.sum()), int(c.sum()), np.percentile(cov, [2.5, 97.5])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--baselines", nargs="+", default=["static", "unmitigated", "periodic4", "window3", "forget0.8"])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rng = np.random.default_rng(20261206)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows, covrows = [], []
    for r in a.runs:
        run = Path(r)
        sealed = json.loads((run / "injection_sealed.json").read_text())
        tau = sealed["change_batch"]
        obs = pd.read_csv(run / "analysis" / "observables.csv")
        kinds = ["product", "bell"]
        if "qubit" in sealed:
            q = int(sealed["qubit"])
            touch = obs.S.apply(lambda s: q in ast.literal_eval(s))
            obs_aff = obs[touch].copy()
            obs_aff["kind"] = obs_aff.kind + "_affected"
            obs = pd.concat([obs, obs_aff])
            kinds = ["product_affected", "bell_affected"] + kinds
        for kind in kinds:
            sub = obs[obs.kind == kind]
            pb = sub.groupby(["t", "policy"]).abs_err.mean().unstack()
            post = pb[pb.index >= tau]
            for bl in a.baselines:
                d = (post[bl] - post["sentinel"]).values
                lo, hi = boot_mean_ci(d, rng)
                rlo, rhi = ratio_ci(post[bl].values, post["sentinel"].values, rng)
                rows.append({"run": run.name, "kind": kind, "baseline": bl, "k_post": len(d),
                             "baseline_err": post[bl].mean(), "sentinel_err": post["sentinel"].mean(),
                             "mean_diff": d.mean(), "ci_lo": lo, "ci_hi": hi,
                             "rel_reduction": 1 - post["sentinel"].mean() / post[bl].mean(),
                             "rel_lo": rlo, "rel_hi": rhi, "wins": int((d > 0).sum()),
                             "p_exact": exact_signflip_p(d), "lag1_autocorr": lag1(d)})
            sp = sub[sub.t >= tau]
            for pol in ("sentinel", "static"):
                c, nobs, (clo, chi) = coverage_ci(sp[sp.policy == pol], rng)
                covrows.append({"run": run.name, "kind": kind, "policy": pol, "coverage": c,
                                "n_intervals": nobs, "n_batches": sp.t.nunique(), "ci_lo": clo, "ci_hi": chi})
    df = pd.DataFrame(rows)
    cov = pd.DataFrame(covrows)
    df.to_csv(out / "per_session.csv", index=False)
    cov.to_csv(out / "coverage.csv", index=False)
    comb = []
    for (kind, bl), g in df.groupby(["kind", "baseline"]):
        X = -2 * np.log(g.p_exact.values).sum()
        comb.append({"kind": kind, "baseline": bl, "sessions": len(g), "sessions_favouring_sentinel": int((g.mean_diff > 0).sum()),
                     "fisher_chi2": X, "fisher_df": 2 * len(g), "fisher_p": float(stats.chi2.sf(X, 2 * len(g))),
                     "mean_of_session_diffs": g.mean_diff.mean(), "min_session_diff": g.mean_diff.min(),
                     "mean_rel_reduction": g.rel_reduction.mean()})
    comb = pd.DataFrame(comb)
    comb.to_csv(out / "across_sessions.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(df.round(4).to_string(index=False))
        print(comb.round(5).to_string(index=False))
        print(cov.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
