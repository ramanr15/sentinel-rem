"""Frozen analyses of programme 3 (docs/PLAN_HW3.md). Policies are evaluated before any sealed
change batch is opened.

    python scripts/analyze_hw3.py qaoa
    python scripts/analyze_hw3.py mcm
    python scripts/analyze_hw3.py live

qaoa (E14): post-change cut-value error, static vs certified, for the six new sessions
  (primary: one-sided exact sign-flip, smallest p 1/64) and for all eight QAOA sessions
  with E9 (secondary, smallest p 1/256); by device; approximation ratios and coverage.
mcm (E15): per session, certified alarm and delay; post-change product-probe error on the
  observables touching the spectator u and on the rest, static vs certified; and the change
  from pre to post of P(1|0) and P(0|1), from the sentinels, for u, for u's neighbours on the
  coupling graph, and for the other qubits.
live (E13): per run, mean error over all batches of unmitigated, static, certified, plug-in
  and window+alarm on product probes and Bell pairs; batches with certified below static;
  the slope of static-minus-certified error against batch index; alarms; calibration sets.
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import sentinel_rem.evaluate as ev  # noqa: E402
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.bits import counts_to_arrays  # noqa: E402
from sentinel_rem.stats import exact_signflip_p  # noqa: E402

CERT = "sentinel_certified"
R = ROOT / "runs"
C = ROOT / "configs"


def sealed(run):
    return json.loads((run / "injection_sealed.json").read_text())


def qaoa():
    import analyze_hw2 as a2

    class A:  # minimal argparse stand-in
        pass
    new = [("garnet", f"e14_g0{k}") for k in range(1, 5)] + [("emerald", f"e14_m0{k}") for k in (1, 2)]
    old = [("garnet", "e9_s01"), ("garnet", "e9_s02")]
    a = A()
    a.runs = [str(R / f"{d}_{s}") for d, s in new + old]
    a.configs = [str(C / f"{s}.json") for _, s in new + old]
    a.out = str(ROOT / "results" / "e14_qaoa")
    a2.e9(a)
    s = pd.read_csv(Path(a.out) / "sessions.csv")
    piv = s.pivot(index="run", columns="policy", values="post_cut_mean_abs_err")
    d = (piv["static"] - piv[CERT])
    newruns = [f"{dv}_{x}" for dv, x in new]
    res = {"primary_new_sessions": {"favouring": f"{int((d[newruns] > 0).sum())} of {len(newruns)}",
                                    "signflip_p": exact_signflip_p(d[newruns].values),
                                    "mean_difference": float(d[newruns].mean()),
                                    "mean_relative_reduction": float((d[newruns] / piv.loc[newruns, "static"]).mean())},
           "secondary_all_eight": {"favouring": f"{int((d > 0).sum())} of {len(d)}", "signflip_p": exact_signflip_p(d.values)},
           "by_device": {dv: f"{int((d[[r for r in d.index if r.startswith(dv)]] > 0).sum())} of "
                             f"{len([r for r in d.index if r.startswith(dv)])}" for dv in ("garnet", "emerald")}}
    (Path(a.out) / "tests.json").write_text(json.dumps(res, indent=1, default=float) + "\n")
    print(json.dumps(res, indent=1, default=float))


def rates(rec, d):
    """Per-qubit P(1|0) and P(0|1) pooled over the sentinels of one record."""
    n, S = d["n"], np.array(d["sentinels"])
    k = np.zeros((n, 2)); m = np.zeros((n, 2))
    for r, s in enumerate(S):
        b, w = counts_to_arrays(rec["counts"][f"sent:{r}"], n)
        for q in range(n):
            st = int(s[q])
            wrong = (b[:, q] != st)
            k[q, st] += float((w * wrong).sum()); m[q, st] += float(w.sum())
    return k, m


def mcm():
    rows = []
    for j in (1, 2, 3):
        run, cfg = R / f"garnet_e15_s0{j}", json.loads((C / f"e15_s0{j}.json").read_text())
        d, recs = load_records(run)
        df, det = ev.evaluate_session(d, recs, cfg=cfg, R=400, seed=0)
        sl = sealed(run); tau, u = sl["change_batch"], sl["spectator"]
        nb = {a for e in d["edges"] for a in e if u in e} - {u}
        al = det[(det.policy == CERT) & (det.alarm == True)].t.tolist()  # noqa: E712
        post = df[(df.t >= tau) & (df.kind == "product")].copy()
        post["touch"] = post.S.map(lambda x: u in (ast.literal_eval(x) if isinstance(x, str) else x))
        r = {"run": run.name, "tau": tau, "spectator": u, "neighbours": sorted(nb), "certified_alarms": al,
             "delay": next((t - tau for t in al if t >= tau), None), "early": any(t < tau for t in al)}
        for tch in (True, False):
            for pol in ("static", CERT, "unmitigated"):
                h = post[(post.touch == tch) & (post.policy == pol)]
                r[f"{'touch' if tch else 'rest'}_{pol}"] = float(h.groupby("t").abs_err.mean().mean())
        kp, mp = np.zeros((d["n"], 2)), np.zeros((d["n"], 2))
        kq, mq = np.zeros((d["n"], 2)), np.zeros((d["n"], 2))
        for rec in recs[1:]:
            k, m = rates(rec, d)
            if rec["t"] < tau:
                kp += k; mp += m
            else:
                kq += k; mq += m
        delta = kq / mq - kp / mp          # [qubit, prepared state]: change of P(1|0) (col 0) and P(0|1) (col 1)
        for name, grp in (("spectator", [u]), ("neighbours", sorted(nb)), ("others", [q for q in range(d["n"]) if q != u and q not in nb])):
            r[f"dP10_{name}"] = float(delta[grp, 0].mean()) if grp else None
            r[f"dP01_{name}"] = float(delta[grp, 1].mean()) if grp else None
        rows.append(r)
        print(run.name, flush=True)
    s = pd.DataFrame(rows)
    out = ROOT / "results" / "e15_mcm"
    out.mkdir(parents=True, exist_ok=True)
    s.to_csv(out / "sessions.csv", index=False)
    res = {"M1_detected_within_6": f"{int((s.delay.notna() & (s.delay <= 6)).sum())} of {len(s)}",
           "M2_certified_beats_static_touching": f"{int((s.touch_static > s[f'touch_{CERT}']).sum())} of {len(s)}",
           "M3_no_early_alarm": f"{int((~s.early).sum())} of {len(s)}",
           "pattern_mean_change": {c: round(float(s[c].mean()), 4) for c in s.columns if c.startswith("dP")},
           "sessions": s.round(4).to_dict(orient="records")}
    (out / "summary.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps(res, indent=1, default=str))


def live():
    out = ROOT / "results" / "e13_live"
    out.mkdir(parents=True, exist_ok=True)
    res = {}
    for lab in ("a", "b"):
        run, cfg = R / f"garnet_e13_live_{lab}", json.loads((C / f"e13_live_{lab}.json").read_text())
        d, recs = load_records(run)
        cfg["policy"].setdefault("extra_baselines", {"window_alarm": [3]})
        df, det = ev.evaluate_session(d, recs, cfg=cfg, R=400, seed=0)
        r = {}
        for kind in ("product", "bell"):
            e = df[df.kind == kind].groupby(["t", "policy"]).abs_err.mean().unstack()
            r[kind] = {p: round(float(e[p].mean()), 4) for p in e.columns}
            dd = (e["static"] - e[CERT]).dropna()
            sl = stats.linregress(dd.index.values, dd.values)
            r[kind].update({"batches_certified_below_static": f"{int((dd > 0).sum())} of {len(dd)}",
                            "slope_static_minus_certified_per_batch": round(float(sl.slope), 5),
                            "slope_p": round(float(sl.pvalue), 3)})
        r["alarms"] = {p: det[(det.policy == p) & (det.alarm == True)].t.tolist() for p in (CERT, "sentinel")}  # noqa: E712
        f = run / "calibration_ids.json"   # written by scripts/fetch_calibration_ids.py
        r["calibration_sets_seen"] = sorted({str(v)[:8] for v in json.loads(f.read_text()).values()}) if f.exists() else "run fetch_calibration_ids.py first"
        res[lab] = r
        print(run.name, flush=True)
    (out / "summary.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    {"qaoa": qaoa, "mcm": mcm, "live": live}[sys.argv[1]]()
