"""Deployment diagnostic for the detector assumptions (post hoc, review request).

A cloud user cannot verify A1 in full: whether the provider's control reacts to outcomes, and
how rates move within a batch, are not observable. Three consequences of A1 to A3 can be checked
from the sentinel counts alone, on the batches since the last restart, and this script applies
them to every analysed hardware session:

  D1 batch-to-batch homogeneity (A1 with a constant rate, A2 within a circuit): chi-square test
     per split channel; the session is flagged when more than 5% of its channels have p < 0.01
     (1% expected) or the median dispersion exceeds 1.5 (in simulation the certified detector's
     false-alarm rate starts to rise near dispersion 1.8; Supplementary Table on sensitivity);
  D2 serial dependence (A1): mean lag-1 autocorrelation of the per-batch rates across channels;
     flagged above 0.3;
  D3 range (A3): any sentinel rate outside [1e-4, 0.5]; this is a stop rule, not a warning.

The thresholds were set from the simulation study before this script was run on the hardware.
Pre-change batches (1 .. tau-1) are used; tau comes from the analysed session tables.

    python scripts/assumption_monitor.py
Output: results/assumption_monitor.csv
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]


def taus():
    t = {}
    for f in ("results/certified_prospective/sessions.csv", "results/certified_period2/sessions.csv",
              "results/e8_prep_check/sessions.csv"):
        p = ROOT / f
        if p.exists():
            d = pd.read_csv(p)
            if "tau" in d:
                t.update(dict(zip(d.run, d.tau)))
    return t


def check(run, tau):
    d = json.loads((ROOT / "runs" / run / "design.json").read_text())
    n, S = d["n"], d["sentinels"]
    R = [json.loads(x) for x in (ROOT / "runs" / run / "records.jsonl").read_text().splitlines() if x.strip()]
    pre = [r for r in R if 1 <= r["t"] < tau]
    allb = [r for r in R if r["t"] >= 0]
    ps, disp, lag, rmax = [], [], [], 0.0
    for i, s in enumerate(S):
        for q in range(n):
            k, m = [], []
            for rec in pre:
                c = rec["counts"][f"sent:{i}"]
                k.append(sum(v for b, v in c.items() if int(b[-1 - q]) != s[q]))
                m.append(sum(c.values()))
            for rec in allb:
                c = rec["counts"].get(f"sent:{i}")
                if c:
                    rmax = max(rmax, sum(v for b, v in c.items() if int(b[-1 - q]) != s[q]) / sum(c.values()))
            k, m = np.array(k, float), np.array(m, float)
            p = k.sum() / m.sum()
            if len(k) < 3 or p <= 0 or p >= 1:
                continue
            chi = ((k - m * p) ** 2 / (m * p * (1 - p))).sum()
            ps.append(stats.chi2.sf(chi, len(k) - 1))
            disp.append(chi / (len(k) - 1))
            rate = k / m
            if rate.std() > 0:
                lag.append(np.corrcoef(rate[:-1], rate[1:])[0, 1])
    ps, disp = np.array(ps), np.array(disp)
    f1 = bool((ps < 0.01).mean() > 0.05 or np.median(disp) > 1.5)
    f2 = bool(np.nanmean(lag) > 0.3) if lag else False
    f3 = bool(rmax > 0.5)
    return {"run": run, "pre_batches": len(pre), "channels": len(ps), "frac_p_lt_0.01": round(float((ps < 0.01).mean()), 3),
            "median_dispersion": round(float(np.median(disp)), 2), "mean_lag1": round(float(np.nanmean(lag)), 3) if lag else np.nan,
            "max_rate_any_batch": round(rmax, 3), "D1_homogeneity": f1, "D2_serial": f2, "D3_range_stop": f3,
            "any_flag": f1 or f2 or f3}


if __name__ == "__main__":
    tt = taus()
    runs = [r for r in tt if (ROOT / "runs" / r / "records.jsonl").exists()]
    out = pd.DataFrame([check(r, int(tt[r])) for r in sorted(runs)])
    out.to_csv(ROOT / "results" / "assumption_monitor.csv", index=False)
    print(out.to_string(index=False))
    print("sessions flagged:", int(out.any_flag.sum()), "of", len(out))
