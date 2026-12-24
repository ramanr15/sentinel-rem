"""Stronger baselines on the 16 prospective sessions, including a change-point oracle (review request 6.6).

Every policy sees the same sentinel counts, spends the same calibration shots and uses the same
local inversion; the error is the post-change mean |error| of the product-probe observables.

  change-point oracle   knows the sealed change batch: calibrates on everything before it, and from
                        the change batch on only on sentinels taken at or after it. No circuit-only
                        controller can do better at restarting; it is a reference, not a competitor.
  window W              sliding window (interleaved calibration)
  forget L              exponentially weighted (fixed forgetting) calibration, an adaptive Bayesian
                        tracker with a fixed discount
  window W + alarm      conventional design: plug-in Shiryaev-Roberts alarm restarting the window
  bank only             the forgetting bank, never restarted (sentinel_noreset)
  certified             the frozen certified configuration

Tuning is separated from evaluation: for each family the parameter is chosen on one device's
sessions and evaluated on the other's (Garnet <-> Emerald), as in the paper's baseline protocol.
The hindsight-best parameter on the evaluated sessions is also reported, as an optimistic bound.

    python scripts/oracle_baselines.py
Output: results/oracle_baselines/{per_session.csv, summary.json}
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import sentinel_rem.evaluate as ev  # noqa: E402
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.model import ModelView  # noqa: E402
from sentinel_rem.policies import Policy  # noqa: E402
from sentinel_rem.stats import exact_signflip_p  # noqa: E402

RUNS = [f"garnet_e1_s{k:02d}" for k in range(9, 17)] + [f"emerald_em_s{k:02d}" for k in range(1, 9)]
WS, LAMS = [1, 2, 3, 4, 6, 8], [0.3, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95]
OUT = ROOT / "results" / "oracle_baselines"


class ChangePointOracle(Policy):
    name = "changepoint_oracle"

    def __init__(self, n, pairs, tau, prior=0.5):
        super().__init__(n, pairs, prior)
        self.tau = tau

    def start(self, t0_full, t0_sub):
        self.pre = self._new(); self.pre.add(t0_sub); self.post = None

    def step(self, t, st):
        if t < self.tau:
            self.pre.add(st)
            return ModelView([self.pre], np.ones(1))
        if self.post is None:
            self.post = self._new()
        self.post.add(st)
        return ModelView([self.post], np.ones(1))


_frozen = ev.default_policies
TAU = {}


def _with_oracle(n, pairs, cfg, truth_fn=None):
    pols = _frozen(n, pairs, cfg, truth_fn)
    pc = cfg.get("policy", {})
    mp = list(pairs) if pc.get("model", "local") == "pair" else []
    pols.append(ChangePointOracle(n, mp, TAU["now"]))
    return pols


ev.default_policies = _with_oracle


def main():
    cfg = json.loads((ROOT / "configs" / "e1_s09.json").read_text())
    cfg["policy"]["extra_baselines"] = {"windows": WS, "window_alarm": WS, "forgets": LAMS}
    rows = []
    for r in RUNS:
        run = ROOT / "runs" / r
        design, recs = load_records(run)
        TAU["now"] = json.loads((run / "injection_sealed.json").read_text())["change_batch"]
        df, _ = ev.evaluate_session(design, recs, cfg=cfg, R=200, seed=0)
        post = df[(df.t >= TAU["now"]) & (df.kind == "product")]
        for pol, g in post.groupby("policy"):
            rows.append({"run": r, "device": r.split("_")[0], "policy": pol,
                         "err": float(g.groupby("t").abs_err.mean().mean())})
        print(r, flush=True)
    s = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    s.to_csv(OUT / "per_session.csv", index=False)
    k = s.pivot(index="run", columns="policy", values="err")
    dev = pd.Series({r: r.split("_")[0] for r in k.index})
    fams = {"window": [f"window{w}" for w in WS], "forget": [f"forget{l:g}" for l in LAMS],
            "window_alarm": [f"window{w}_alarm" for w in WS]}
    res = {"per_policy_mean": {p: round(float(k[p].mean()), 4) for p in sorted(k.columns, key=lambda p: k[p].mean())}}
    cert = k["sentinel_certified"]
    for fam, cols in fams.items():
        cols = [c for c in cols if c in k]
        cross = pd.Series(index=k.index, dtype=float); chosen = {}
        for d_eval, d_tune in (("garnet", "emerald"), ("emerald", "garnet")):
            best = min(cols, key=lambda c: k.loc[dev == d_tune, c].mean())
            chosen[d_eval] = best
            cross[dev == d_eval] = k.loc[dev == d_eval, best]
        diff = (cross - cert).values
        hind = min(cols, key=lambda c: k[c].mean())
        res[fam] = {"cross_device_choice": chosen, "cross_device_mean_err": round(float(cross.mean()), 4),
                    "certified_better_in": int((diff > 0).sum()), "mean_diff": round(float(diff.mean()), 5),
                    "two_sided_p": round(float(min(1, 2 * min(exact_signflip_p(diff), exact_signflip_p(-diff)))), 4),
                    "hindsight_best": hind, "hindsight_mean_err": round(float(k[hind].mean()), 4)}
    for ref in ("changepoint_oracle", "sentinel_noreset", "static"):
        diff = (k[ref] - cert).values
        res[ref] = {"mean_err": round(float(k[ref].mean()), 4), "certified_better_in": int((diff > 0).sum()),
                    "mean_diff": round(float(diff.mean()), 5),
                    "two_sided_p": round(float(min(1, 2 * min(exact_signflip_p(diff), exact_signflip_p(-diff)))), 4)}
    res["certified_mean_err"] = round(float(cert.mean()), 4)
    (OUT / "summary.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({x: res[x] for x in res if x != "per_policy_mean"}, indent=1))


if __name__ == "__main__":
    main()
