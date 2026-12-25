"""How good is the alarm as a warning, and should it clear the calibration bank? (post hoc, second review)

warning   the natural-drift pairs of scripts/review_replays.py (drift) with four alarm rules on the same
          counts: certified (frozen), certified pooled, plug-in, and a one-shot test: Fisher's exact test of
          the carried calibration against the first batch, twelve pooled channels, Bonferroni at 0.024.
          Reports the extra error of the carried calibration in flagged and unflagged pairs, their
          difference with a bootstrap over calibration sets, and the range with one set left out.
clearing  what the pooled certified alarm should do with the bank: clear it (as frozen), never clear it, or
          clear it only when at least MANY of the twelve pooled channels cross the threshold together.
          Recorded sessions by kind of change, and the natural-drift pairs.

    python scripts/warning_baselines.py
Output: results/review/warning_*.csv, warning_summary.json, clearing.csv, clearing_summary.json
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
import review_replays as rr  # noqa: E402
import sentinel_rem.evaluate as ev  # noqa: E402
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.model import ModelView, stats_from_counts  # noqa: E402
from sentinel_rem.policies import Sentinel  # noqa: E402

MANY = (3, 6)


class ClearIfMany(Sentinel):
    """Pooled certified detector; the bank is cleared only if `many` channels cross together."""

    def __init__(self, n, pairs, many):
        super().__init__(n, pairs, detector="exact", reset_mode="fresh", split_circuits=False, bank_restart="shrink:0.5")
        self.many = many; self.name = f"sentinel_many{many}"

    def step(self, t, st):
        k, m = self.det._split(self._det_counts(st))
        self.det.k_hist.append(k); self.det.m_hist.append(m)
        crossed = int((self.det.log_stat() >= self.det.log_threshold).sum())
        self.det.k_hist.pop(); self.det.m_hist.pop()
        self.reset_on_alarm = crossed >= self.many
        v = super().step(t, st); self.last["crossed"] = crossed
        return v


_def = ev.default_policies
ev.default_policies = lambda n, pairs, cfg, truth_fn=None: _def(n, pairs, cfg, truth_fn) + [ClearIfMany(n, [], k) for k in MANY]
rr.evaluate_session = ev.evaluate_session


def warning():
    out = {}
    for lab in ("all", "audited"):
        P = pd.read_csv(ROOT / f"results/review/drift_{lab}.csv"); rows = []
        for b in P.itertuples():
            dB, rB = load_records(ROOT / "runs" / b.B); dA, rA = load_records(ROOT / "runs" / b.A); tau = rr.tau_of(b.B)
            pre = [x for x in rB[1:] if x["t"] < tau]; dB = dict(dB, twirl=[]); e = {}
            for l, r0 in (("carried", rA[0]), ("fresh", rB[0])):
                df, det = ev.evaluate_session(dB, [r0] + pre, cfg=rr.cfg("static", "sentinel", rr.CERT, rr.POOL), R=2, seed=0)
                e[l] = df[(df.kind == "product") & (df.policy == "static")].groupby("t").abs_err.mean()
                if l == "carried":
                    a = {p: det[(det.policy == p) & (det.alarm == True)].t.tolist() for p in (rr.CERT, rr.POOL, "sentinel")}  # noqa: E712
            S = np.array(dB["sentinels"], np.int8); n = dB["n"]
            c = lambda rec: stats_from_counts({r: rec["counts"][f"sent:{r}"] for r in range(len(S))}, S, [], n).local
            x, y = c(rA[0]), c(pre[0])
            p = min(fisher_exact([[x[q, s, 1 - s], x[q, s, s]], [y[q, s, 1 - s], y[q, s, s]]])[1] for q in range(n) for s in (0, 1))
            row = {"B": b.B, "cal": b.cal, "excess": e["carried"].mean() - e["fresh"].mean()}
            for k, t1 in {"certified": (a[rr.CERT] or [None])[0], "pooled": (a[rr.POOL] or [None])[0], "plugin": (a["sentinel"] or [None])[0], "fisher": 1 if p < 0.024 / (2 * n) else None}.items():
                row[k] = t1; row["err_" + k] = np.where(e["carried"].index > (t1 or 99), e["fresh"], e["carried"]).mean()
            rows.append(row)
        d = pd.DataFrame(rows); d.to_csv(ROOT / f"results/review/warning_{lab}.csv", index=False); rng = np.random.default_rng(0); out[lab] = {}
        for k in ("certified", "pooled", "plugin", "fisher"):
            f = d[k].notna(); diff = lambda z: z.excess[z[k].notna()].mean() - z.excess[z[k].isna()].mean()
            sets = [g for _, g in d.groupby("cal")]
            bs = [diff(pd.concat([sets[i] for i in rng.integers(len(sets), size=len(sets))])) for _ in range(4000)]
            loo = [diff(d[d.cal != c_]) for c_ in d.cal.unique()]; w = d[f].excess.sort_values()
            out[lab][k] = {"flagged": int(f.sum()), "excess_flagged": round(d.excess[f].mean(), 4), "excess_not": round(d.excess[~f].mean(), 4), "worst_missed": round(d.excess[~f].max(), 4),
                           "error_if_recalibrated": round(d["err_" + k].mean(), 4), "difference": round(diff(d), 4), "ci95": np.nanquantile(bs, [.025, .975]).round(4).tolist(),
                           "leave_one_set_out": [round(min(loo), 4), round(max(loo), 4)], "largest_pair": round(w.iloc[-1], 4), "flagged_mean_without_it": round(w.iloc[:-1].mean(), 4)}
    rr.save("warning_summary", out)


def clearing():
    grp = {"all qubits (16 confirmatory)": rr.CONF, "all qubits (second period, 7)": [r for r in rr.P2 if r != "emerald_p2_m01"],
           "one qubit (flip; 6)": ["garnet_e2_s01", "garnet_e2_s02", "garnet_e2_s03", "garnet_e10_s01r", "garnet_e10_s02r", "garnet_e10_s03"]}
    names = {rr.POOL: "clear", "sentinel_noreset": "never", **{f"sentinel_many{k}": f"many{k}" for k in MANY}}; rows = []
    for g, runs in grp.items():
        for r in runs:
            d, recs = load_records(ROOT / "runs" / r); tau = rr.tau_of(r)
            df, det = ev.evaluate_session(d, recs, cfg=rr.cfg("static", "sentinel_noreset", rr.POOL), R=2, seed=0); m = rr.metrics(df, tau)
            al = det[(det.policy == "sentinel_many3") & (det.alarm == True)]  # noqa: E712
            rows += [{"group": g, "run": r, "rule": v, "crossed": al.crossed.tolist(), **m[k]} for k, v in names.items()]
    P = pd.read_csv(ROOT / "results/review/drift_all.csv")
    for b in P.itertuples():
        dB, rB = load_records(ROOT / "runs" / b.B); _, rA = load_records(ROOT / "runs" / b.A); tau = rr.tau_of(b.B)
        df, det = ev.evaluate_session(dict(dB, twirl=[]), [rA[0]] + [x for x in rB[1:] if x["t"] < tau], cfg=rr.cfg("sentinel_noreset", rr.POOL), R=2, seed=0)
        m = rr.metrics(df, 1); al = det[(det.policy == "sentinel_many3") & (det.alarm == True)]  # noqa: E712
        rows += [{"group": "natural drift (41 pairs)", "run": b.B, "rule": v, "crossed": al.crossed.tolist(), **m[k]} for k, v in names.items()]
    s = pd.DataFrame(rows); rr.save("clearing", s)
    print(s.groupby(["group", "rule"])[["batch", "session_avg"]].mean().round(4).unstack().to_string())
    print(s[s.rule == "clear"].groupby("group").crossed.agg(list).to_string())


if __name__ == "__main__":
    pd.set_option("display.max_colwidth", 400); warning(); clearing()
