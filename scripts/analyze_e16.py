"""Frozen analysis for E16, channel-local restarts on a one-qubit change (docs/PLAN_E16.md).

Each session: an induced 4 us pre-measurement delay on ONE qubit, drawn from the seed and sealed,
from a hidden batch. The same sentinel and target counts are replayed through
  static                     equal-budget static calibration
  sentinel_certified         the certified controller with block restarts (as frozen)
  sentinel_certified_local   the same with channel-local restarts (src/sentinel_rem/local_restart.py)
The local arm is added by wrapping sentinel_rem.evaluate.default_policies at run time, so no
frozen file is changed.

Endpoints (session is the unit):
  L1  (confirmatory, identification) number of sessions whose first channel-local alarm at or
      after the change names exactly one qubit and it is the sealed one; one-sided exact binomial
      test against 1/6, the probability of naming the right qubit of six at random.
  L2  (secondary, correction) one-sided exact sign-flip test of static minus channel-local
      certified post-change mean |error| of the product-probe observables.
  L3  (descriptive) block-restart minus channel-local certified error: mean and range; channel-
      local restarts are not expected to change accuracy much after a single change.
  L4  alarms before the change for each certified arm (false alarms), delays, missed changes.

    python scripts/analyze_e16.py --runs runs/garnet_e16_s01 ... --config configs/e16_s01.json --out results/e16
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import beta, binom

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import sentinel_rem.evaluate as ev  # noqa: E402
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.local_restart import LocalCertifiedSentinel  # noqa: E402
from sentinel_rem.stats import exact_signflip_p  # noqa: E402

BLOCK, LOCAL = "sentinel_certified", "sentinel_certified_local"
_frozen = ev.default_policies


def _with_local(n, pairs, cfg, truth_fn=None):
    pols = _frozen(n, pairs, cfg, truth_fn)
    pc = cfg.get("policy", {})
    mp = list(pairs) if pc.get("model", "local") == "pair" else []
    pols.append(LocalCertifiedSentinel(n, mp, alpha_run=pc.get("alpha_run", 0.024),
                                       lambdas=pc.get("lambdas", (1.0, 0.9, 0.7, 0.4)),
                                       share=pc.get("share", 0.05), alpha=pc.get("alpha", 0.002),
                                       warmup=pc.get("warmup", 2)))
    keep = pc.get("only_policies")
    return [p for p in pols if keep is None or p.name in keep]


ev.default_policies = _with_local


def clopper(k, n):
    lo = 0.0 if k == 0 else beta.ppf(0.025, k, n - k + 1)
    hi = 1.0 if k == n else beta.ppf(0.975, k + 1, n - k)
    return float(lo), float(hi)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    cfg["policy"]["only_policies"] = ["static", BLOCK, LOCAL]
    rows = []
    for r in a.runs:
        run = Path(r)
        design, recs = load_records(run)
        sealed = json.loads((run / "injection_sealed.json").read_text())
        tau, qubit = sealed["change_batch"], sealed.get("qubit")
        df, det = ev.evaluate_session(design, recs, cfg=cfg, R=400, seed=0)
        post = df[(df.t >= tau) & (df.kind == "product")]
        row = {"run": run.name, "device": run.name.split("_")[0], "tau": tau, "qubit": qubit}
        for pol in ("static", BLOCK, LOCAL):
            row[f"product_{pol}"] = post[post.policy == pol].groupby("t").abs_err.mean().mean()
        for pol in (BLOCK, LOCAL):
            al = det[(det.policy == pol) & (det.alarm == True)].t.tolist()  # noqa: E712
            row[f"alarms_{pol}"] = al
            row[f"early_{pol}"] = any(t < tau for t in al)
            after = [t for t in al if t >= tau]
            row[f"delay_{pol}"] = (after[0] - tau) if after else np.nan
        loc = det[(det.policy == LOCAL) & (det.alarm == True) & (det.t >= tau)]  # noqa: E712
        named = None
        if len(loc) and "alarmed_qubits" in loc.columns:
            named = loc.iloc[0]["alarmed_qubits"]
        row["first_local_alarm_qubits"] = named
        row["identified"] = bool(named is not None and qubit is not None and qubit in named and len(named) == 1)
        rows.append(row)
        print(run.name, flush=True)
    s = pd.DataFrame(rows)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    s.to_csv(out / "sessions.csv", index=False)
    d1 = (s[f"product_{BLOCK}"] - s[f"product_{LOCAL}"]).values
    d2 = (s["product_static"] - s[f"product_{LOCAL}"]).values
    k = int(s.identified.sum())
    res = {"L1 identification": {"identified": k, "n": len(s), "ci95": clopper(k, len(s)),
                                 "p_vs_one_in_six": float(binom.sf(k - 1, len(s), 1 / 6))},
           "L2 static minus local": {"wins": int((d2 > 0).sum()), "n": len(d2), "mean": float(d2.mean()), "p": exact_signflip_p(d2)},
           "L3 block minus local": {"mean": float(d1.mean()), "min": float(d1.min()), "max": float(d1.max())},
           "L4": {pol: {"sessions_with_early_alarm": int(s[f"early_{pol}"].sum()),
                        "mean_delay": float(s[f"delay_{pol}"].mean()), "missed": int(s[f"delay_{pol}"].isna().sum())}
                  for pol in (BLOCK, LOCAL)}}
    (out / "tests.json").write_text(json.dumps(res, indent=1, default=float))
    print(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main()
