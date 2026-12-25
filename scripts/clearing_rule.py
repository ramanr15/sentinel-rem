"""When should an alarm of the pooled certified test clear the calibration bank? (simulation, post hoc)

The test restarts on every alarm under every rule. Rules for the bank:
  clear     clear it on every alarm (the frozen controller's rule)
  three     clear it if at least three pooled channels are over the threshold at the alarm
  quarter   clear it if at least a quarter of the qubits' prepare-1 or prepare-0 channels are, i.e.
            n/2 of the 2n pooled channels (three on six qubits)
  never     treat the alarm as a warning only

  sessions  the hardware session shape and the production classes, scenarios of integrated_error.py
            (six qubits, where "three" and "quarter" coincide)
  devices   whole devices at the provider's measured rates (as pooled_design.py), 200 shots, with a rise
            of P(0|1) on one qubit, on a quarter of the qubits, or on all; pooled test, split-channel bank

    python scripts/clearing_rule.py sessions
    python scripts/clearing_rule.py devices --garnet FILE --emerald FILE
Without the exports, which are not distributed, `devices` draws rates from the committed quantiles.
Output: results/clearing_rule/{sessions.csv, devices.csv}
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
import integrated_error as ie  # noqa: E402
import pooled_design as pdn  # noqa: E402
import scaling_heterogeneous as sh  # noqa: E402
from sentinel_rem.policies import Sentinel, StaticMatched  # noqa: E402
from warning_baselines import ClearIfMany  # noqa: E402

OUT = ROOT / "results" / "clearing_rule"


def sessions(a):
    def pols(tau):
        kw = dict(detector="exact", reset_mode="fresh", split_circuits=False, bank_restart="shrink:0.5")
        c = Sentinel(ie.N, [], **kw); c.name = "clear"
        m = ClearIfMany(ie.N, [], 3); m.name = "three"
        w = Sentinel(ie.N, [], reset_on_alarm=False); w.name = "never"
        return [StaticMatched(ie.N, []), c, m, w]
    ie.policies = pols; ie.alarm_of = lambda p: bool(getattr(p, "last", {}).get("alarm", False)); rows = []
    for k, scen in enumerate(ie.SCEN):
        rng = np.random.default_rng([20261225, k])
        for i in range(a.reps):
            rows += [{**r, "session": i} for r in ie.run_one(scen, rng)]
    d = pd.DataFrame(rows); g = d.groupby(["scenario", "policy"], sort=False).post_err
    t = pd.DataFrame({"post_err_x1e3": 1e3 * g.mean(), "se_x1e3": 1e3 * g.sem()}).reset_index()
    p = d.pivot_table(index=["scenario", "session"], columns="policy", values="post_err")
    for r in ("clear", "three"):
        x = 1e3 * (p[r] - p["never"]).groupby("scenario").agg(["mean", "sem"])
        t.loc[t.policy == r, "minus_never"] = t[t.policy == r].scenario.map(x["mean"]); t.loc[t.policy == r, "minus_never_se"] = t[t.policy == r].scenario.map(x["sem"])
    t.to_csv(OUT / "sessions.csv", index=False); print(t.round(2).to_string(index=False))


def alarms_and_crossings(K, M, h):
    """Alarm batches of the pooled test and the number of channels over the threshold at each."""
    al = pdn.alarms_cert(pdn.pool(K), 2 * M, h); cr = np.zeros(al.shape, int); P = pdn.pool(K)
    for i, t in zip(*np.nonzero(al)):
        prev = np.flatnonzero(al[i, :t]); s = prev[-1] + 1 if len(prev) else 0
        k, m = P[i, s:t + 1], (2 * M)[s:t + 1]; ck, cm = k.cumsum(0), m.cumsum(); L = len(m); acc = np.full(k.shape[1], -np.inf)
        for j in range(1, L):
            acc = np.logaddexp(acc, -np.log(j * (j + 1.0)) + pdn.lj(ck[j - 1], np.full(k.shape[1], cm[j - 1])) + pdn.lj(ck[-1] - ck[j - 1], np.full(k.shape[1], cm[-1] - cm[j - 1])))
        mle = pdn.XL[ck[-1]] + pdn.XL[cm[-1] - ck[-1]] - pdn.XL[cm[-1]]
        cr[i, t] = int((acc - mle >= h).sum())
    assert (cr[al] >= 1).all()
    return al, cr


def devices(a):
    if a.garnet and a.emerald:
        g, e = sh.from_export(a.garnet), sh.from_export(a.emerald)
    else:
        import json
        q = json.loads((sh.OUT / "rate_quantiles.json").read_text()); r0 = np.random.default_rng(11)
        g, e = sh.from_quantiles(q["garnet"], 20, r0), sh.from_quantiles(q["emerald"], 54, r0)
    T, tau, m, rows = 24, 9, 200, []
    for name, r, qs in (("Garnet block E", g, [q for q in sh.BLOCK_E if q in g]), ("Garnet", g, sorted(g)), ("Emerald", e, sorted(e))):
        base, _ = sh.device_rates(r, qs); n = base.size // 4; h = np.log(2 * n / pdn.ALPHA)
        for ext, cnt in (("one", 1), ("quarter", int(np.ceil(n / 4))), ("all", n)):
            for delta in (0.02, 0.04, 0.08):
                rng = np.random.default_rng([9, n, cnt, int(100 * delta)]); loss = {k: [] for k in ("clear", "three", "quarter", "never")}; first = []
                for _ in range(a.reps // 50):
                    q = rng.choice(n, cnt, replace=False); R = np.tile(base, (T + 1, 1))
                    R[np.ix_(range(tau, T + 1), np.r_[2 * q + 1, 2 * (q + n) + 1])] += delta
                    K, M = pdn.draw(rng, R, m, 50); al, cr = alarms_and_crossings(K, M, h)
                    f = pdn.first(al, tau); ok = f < 10 ** 6; first += cr[np.flatnonzero(ok), f[ok]].tolist()
                    for k, mask in {"clear": al, "three": al & (cr >= 3), "quarter": al & (cr >= n / 2), "never": np.zeros_like(al)}.items():
                        loss[k] += (1e3 * pdn.bank_loss(K, M, R, mask)).tolist()
                w = np.array(loss["never"])
                rows.append({"device": name, "n": n, "changed": ext, "delta": delta, **{k: np.mean(v) for k, v in loss.items()},
                             **{f"{k}_minus_never_se": np.std(np.array(v) - w) / np.sqrt(len(w)) for k, v in loss.items() if k != "never"},
                             "alarmed": len(first) / len(w), "crossed_median": np.median(first) if first else np.nan,
                             "share_three": np.mean(np.array(first) >= 3) if first else np.nan, "share_quarter": np.mean(np.array(first) >= n / 2) if first else np.nan})
                print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in rows[-1].items()}, flush=True)
    pd.DataFrame(rows).to_csv(OUT / "devices.csv", index=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("part"); ap.add_argument("--reps", type=int, default=400); ap.add_argument("--garnet"); ap.add_argument("--emerald"); a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True); globals()[a.part](a)
