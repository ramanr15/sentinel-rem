"""Frozen analyses of the second hardware programme (docs/PLAN_HW2.md).

    python scripts/analyze_hw2.py e8 --runs runs/garnet_e8_s01 ... --configs configs/e8_s01.json ...
    python scripts/analyze_hw2.py e9 --runs runs/garnet_e9_s01 runs/garnet_e9_s02 --configs ...
    python scripts/analyze_hw2.py period2 --runs runs/garnet_p2_g01 ... runs/emerald_p2_m04

Every policy is evaluated before a session's sealed change batch is opened.

E8 (preparation check), per session:
  * the check statistic in every batch: for each qubit, z of P(1|chk:xx) - P(1|chk:zero)
    (two-proportion, pooled variance); the check fires in a batch if the largest z over the
    six qubits exceeds Z_CRIT (one-sided 0.01, Bonferroni over six qubits);
  * C1: in preparation sessions, does it fire in the change batch or the next one?
  * C2: in readout sessions, does it fire in any post-change batch? And pre-change batches
    of all sessions: how many fire (false-positive rate per batch)?
  * C3: does the certified detector alarm at or after the change in both kinds of session?
  * D1 (descriptive): post-change product-probe error, static vs certified, by kind of session.
E9 (QAOA), per session and copy: post-change mean |error| of the cut value
  C = sum over edges (1 - <ZZ>)/2 and of the 13 one- and two-qubit observables, for
  unmitigated, static and certified; the approximation ratio C / max cut.
local (E10, E11, E12): per session, the certified and plug-in alarms and their delay, and the
  post-change error of static, certified and the pair-model controller, on the observables that
  touch the hidden qubit, pair or coupling and on the rest (product probes and Bell pairs).
period2: the frozen analyze_certified.py on the eight new sessions, then the
  clustering analysis fixed in the plan, together with results/certified_prospective.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import sentinel_rem.evaluate as ev  # noqa: E402
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.bits import counts_to_arrays  # noqa: E402
from sentinel_rem.stats import exact_signflip_p  # noqa: E402

Z_CRIT = float(norm.ppf(1 - 0.01 / 6))
PRIMARY = "sentinel_certified"


def sealed_tau(run):
    return json.loads((Path(run) / "injection_sealed.json").read_text())["change_batch"]


def p1(counts, n):
    """P(1) on each qubit from a counts dict (qiskit bit order handled by counts_to_arrays)."""
    bits, w = counts_to_arrays(counts, n)
    return (bits * w[:, None]).sum(0) / w.sum(), int(w.sum())


def check_series(recs, n):
    rows = []
    for r in recs[1:]:
        c = r["counts"]
        if "chk:zero" not in c:
            continue
        pz, mz = p1(c["chk:zero"], n)
        px, mx = p1(c["chk:xx"], n)
        pp = (pz * mz + px * mx) / (mz + mx)
        se = np.sqrt(np.maximum(pp * (1 - pp), 1e-12) * (1 / mz + 1 / mx))
        z = (px - pz) / se
        rows.append({"t": r["t"], "max_z": float(z.max()), "fires": bool(z.max() > Z_CRIT),
                     "D_mean": float((px - pz).mean()), "D_max": float((px - pz).max())})
    return pd.DataFrame(rows)


def e8(a):
    out, sess = Path(a.out or "results/e8_prep_check"), []
    for run, cp in zip(a.runs, a.configs):
        cfg = json.loads(Path(cp).read_text())
        design, recs = load_records(Path(run))
        df, det = ev.evaluate_session(design, recs, cfg=cfg, R=400, seed=0)
        chk = check_series(recs, design["n"])
        kind = design["inject"]["mode"]
        tau = sealed_tau(run)                                   # opened only now
        post = df[(df.t >= tau) & (df.kind == "product")]
        err = {p: float(post[post.policy == p].groupby("t").abs_err.mean().mean())
               for p in ("unmitigated", "static", PRIMARY)}
        al = det[(det.policy == PRIMARY) & (det.alarm == True)].t.tolist()  # noqa: E712
        fire = chk[chk.fires].t.tolist()
        sess.append({"run": Path(run).name, "kind": "preparation" if kind == "prep" else "readout", "tau": tau,
                     "check_fires": fire,
                     "C1_fires_at_tau_or_next": bool(any(t in (tau, tau + 1) for t in fire)),
                     "C2_fires_after_change": bool(any(t >= tau for t in fire)),
                     "pre_change_batches": int((chk.t < tau).sum()),
                     "pre_change_fires": int(((chk.t < tau) & chk.fires).sum()),
                     "D_pre_mean": float(chk[chk.t < tau].D_mean.mean()),
                     "D_post_mean": float(chk[chk.t >= tau].D_mean.mean()),
                     "certified_alarms": al,
                     "C3_alarm_at_or_after_change": bool(any(t >= tau for t in al)),
                     "early_alarm": bool(any(t < tau for t in al)),
                     **{f"post_product_{k}": v for k, v in err.items()}})
        print(Path(run).name, flush=True)
    s = pd.DataFrame(sess)
    res = {"z_crit": Z_CRIT,
           "C1_preparation_sessions_detected": f"{int(s[s.kind == 'preparation'].C1_fires_at_tau_or_next.sum())} of "
                                              f"{int((s.kind == 'preparation').sum())}",
           "C2_readout_sessions_with_a_fire_after_change": f"{int(s[s.kind == 'readout'].C2_fires_after_change.sum())} of "
                                                          f"{int((s.kind == 'readout').sum())}",
           "false_fires_pre_change": f"{int(s.pre_change_fires.sum())} of {int(s.pre_change_batches.sum())} batches",
           "C3_certified_alarm_after_change": f"{int(s.C3_alarm_at_or_after_change.sum())} of {len(s)}",
           "early_alarms": int(s.early_alarm.sum()),
           "D1_post_change_product_error": {k: {c: round(float(g[c].mean()), 4) for c in
                                                ("post_product_static", f"post_product_{PRIMARY}")}
                                            for k, g in s.groupby("kind")}}
    out.mkdir(parents=True, exist_ok=True)
    s.to_csv(out / "sessions.csv", index=False)
    (out / "summary.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


def e9(a):
    out, rows = Path(a.out or "results/e9_qaoa"), []
    for run, cp in zip(a.runs, a.configs):
        cfg = json.loads(Path(cp).read_text())
        design, recs = load_records(Path(run))
        ideal = design["qaoa_ideal"]
        labs = sorted(k for k in recs[1]["counts"] if k.startswith("qaoa:"))
        orig = ev._workloads
        ev._workloads = lambda d, orig=orig: orig(d) + [(lab, "qaoa", lambda S: ideal[str(tuple(int(s) for s in S))])
                                                         for lab in labs]
        df, _ = ev.evaluate_session(design, recs, cfg=cfg, R=400, seed=0)
        ev._workloads = orig
        tau = sealed_tau(run)
        q = df[(df.kind == "qaoa") & (df.t >= tau)]
        edges = [str(tuple(e)) for e in design["edges"]]
        c_ideal = sum((1 - ideal[e]) / 2 for e in edges)
        for pol in ("unmitigated", "static", PRIMARY):
            g = q[q.policy == pol]
            cut = g[g.S.isin(edges)].groupby(["t", "workload"]).est.apply(lambda x: float(((1 - x) / 2).sum()))
            rows.append({"run": Path(run).name, "tau": tau, "policy": pol,
                         "post_obs_mean_abs_err": float(g.groupby("t").abs_err.mean().mean()),
                         "post_cut_mean_abs_err": float((cut - c_ideal).abs().mean()),
                         "post_cut_mean": float(cut.mean()), "cut_ideal": c_ideal,
                         "approx_ratio_mean": float(cut.mean() / design["qaoa_maxcut"]),
                         "approx_ratio_ideal": c_ideal / design["qaoa_maxcut"],
                         "post_coverage": float(g.covered.mean())})
        print(Path(run).name, flush=True)
    s = pd.DataFrame(rows)
    out.mkdir(parents=True, exist_ok=True)
    s.to_csv(out / "sessions.csv", index=False)
    piv = s.pivot(index="run", columns="policy", values="post_cut_mean_abs_err")
    res = {"Q1_certified_beats_static_on_cut_value": f"{int((piv['static'] > piv[PRIMARY]).sum())} of {len(piv)}",
           "per_session": s.round(4).to_dict(orient="records")}
    (out / "summary.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


def local(a):
    import ast
    out, rows = Path(a.out or "results/local_changes"), []
    for run, cp in zip(a.runs, a.configs):
        cfg = json.loads(Path(cp).read_text())
        design, recs = load_records(Path(run))
        df, det = ev.evaluate_session(design, recs, cfg=cfg, R=400, seed=0)
        sealed = json.loads((Path(run) / "injection_sealed.json").read_text())   # opened only now
        tau = sealed["change_batch"]
        hid = set(sealed.get("pair") or sealed.get("coupling") or [sealed.get("qubit")])
        df = df[(df.t >= tau) & df.kind.isin(["product", "bell"])].copy()
        df["touch"] = df.S.map(lambda x: bool(hid & set(ast.literal_eval(x) if isinstance(x, str) else x)))
        r = {"run": Path(run).name, "change": design["inject"]["mode"] + ("-pair" if design["inject"].get("pair") else ""),
             "tau": tau, "hidden": sorted(hid),
             "hidden_pair_in_fixed_matching": bool(len(hid) == 2 and any(set(p) == hid for p in design.get("pairs", [])))}
        for pol in ("sentinel_certified", "sentinel"):
            al = det[(det.policy == pol) & (det.alarm == True)].t.tolist()  # noqa: E712
            post = [t for t in al if t >= tau]
            r[f"{pol}_delay"] = (post[0] - tau) if post else None
            r[f"{pol}_early"] = any(t < tau for t in al)
        for kind in ("product", "bell"):
            for touch in (True, False):
                g = df[(df.kind == kind) & (df.touch == touch)]
                for pol in ("static", "sentinel_certified", "sentinel_pair", "unmitigated"):
                    h = g[g.policy == pol]
                    r[f"{kind}_{'touch' if touch else 'rest'}_{pol}"] = float(h.groupby("t").abs_err.mean().mean()) if len(h) else None
        rows.append(r)
        print(Path(run).name, flush=True)
    s = pd.DataFrame(rows)
    out.mkdir(parents=True, exist_ok=True)
    s.to_csv(out / "sessions.csv", index=False)
    res = {}
    for ch, g in s.groupby("change"):
        res[ch] = {
            "sessions": len(g),
            "L1_certified_detected_within_6": f"{int((g.sentinel_certified_delay.notna() & (g.sentinel_certified_delay <= 6)).sum())} of {len(g)}",
            "certified_delays": g.sentinel_certified_delay.tolist(), "plugin_delays": g.sentinel_delay.tolist(),
            "early_alarms_certified": int(g.sentinel_certified_early.sum()),
            "L2_certified_beats_static_touching_product": f"{int((g.product_touch_static > g.product_touch_sentinel_certified).sum())} of {len(g)}",
            "certified_beats_static_rest_product": f"{int((g.product_rest_static > g.product_rest_sentinel_certified).sum())} of {len(g)}",
            "pair_model_beats_local_touching_product": f"{int((g.product_touch_sentinel_certified > g.product_touch_sentinel_pair).sum())} of {len(g)}",
            "pair_model_beats_local_touching_bell": f"{int((g.bell_touch_sentinel_certified > g.bell_touch_sentinel_pair).sum())} of {len(g)}",
            "mean_errors": {c: round(float(g[c].mean()), 4) for c in g.columns if c.startswith(("product_", "bell_")) and g[c].notna().any()},
        }
    (out / "summary.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps(res, indent=1, default=str))


def period2(a):
    out = Path(a.out or "results/certified_period2")
    cmd = [sys.executable, str(ROOT / "scripts" / "analyze_certified.py"), "--runs", *a.runs,
           "--config", str(ROOT / "configs" / "e1_s09.json"), "--out", str(out)]
    subprocess.run(cmd, check=True, cwd=ROOT)
    new = pd.read_csv(out / "sessions.csv").assign(period=2)
    old = pd.read_csv(ROOT / "results" / "certified_prospective" / "sessions.csv").assign(period=1)
    s = pd.concat([old, new], ignore_index=True)
    s["d"] = s.product_static - s[f"product_{PRIMARY}"]
    lay = {}
    for r in s.run:   # garnet_e1_s09 -> configs/e1_s09.json, emerald_p2_m01 -> configs/p2_m01.json
        cp = ROOT / "configs" / (r.split("_", 1)[1] + ".json")
        lay[r] = tuple(json.loads(cp.read_text())["hardware"]["layout"])
    s["block"] = s.run.map(lambda r: f"{r.split('_')[0]}:{sorted(lay[r])}")

    def calset(r):
        f = ROOT / "runs" / r / "calibration_ids.json"
        ids = sorted(set(json.loads(f.read_text()).values())) if f.exists() else []
        return ids[0][:8] if len(ids) == 1 else ("missing" if not ids else "mixed")

    s["calset"] = s.run.map(calset)
    early = {"garnet": "71340e4b", "emerald": "b578d9a8"}
    s["excluded"] = (s.period == 2) & s.apply(lambda r: r.calset in ("missing", "mixed", early[r.device]), axis=1)
    s.to_csv(out / "all_sessions.csv", index=False)
    c = s[~s.excluded]
    s["cluster"] = s.device + ":" + s.calset
    c = c.assign(cluster=c.device + ":" + c.calset)
    cl = c.groupby("cluster").d.mean()
    bl = c.groupby(["block", "period"]).d.mean().unstack()
    res = {
        "new_period_sessions_favouring_certified": f"{int((new.product_static > new[f'product_{PRIMARY}']).sum())} of {len(new)}",
        "new_period_signflip_p": exact_signflip_p((new.product_static - new[f'product_{PRIMARY}']).values),
        "all_sessions_favouring": f"{int((s.d > 0).sum())} of {len(s)}",
        "all_sessions_signflip_p_if_independent": exact_signflip_p(s.d.values),
        "excluded_new_sessions (earlier, mixed or missing calibration set)": s[s.excluded].run.tolist(),
        "calibration_set_clusters": {k: round(float(v), 4) for k, v in cl.items()},
        "clusters_favouring": f"{int((cl > 0).sum())} of {len(cl)}",
        "cluster_signflip_p": exact_signflip_p(cl.values),
        "blocks_favouring_in_both_periods": int(((bl > 0).all(axis=1)).sum()),
        "blocks": {k: {str(p): round(float(v), 4) for p, v in r.items() if pd.notna(v)} for k, r in bl.iterrows()},
        "note": "clusters are (device, provider calibration set) from each run's calibration_ids.json; "
                "run scripts/fetch_calibration_ids.py on the new runs first",
    }
    (out / "clusters.json").write_text(json.dumps(res, indent=1, default=float) + "\n")
    print(json.dumps(res, indent=1, default=float))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["e8", "e9", "local", "period2"])
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--configs", nargs="+")
    ap.add_argument("--out")
    a = ap.parse_args()
    {"e8": e8, "e9": e9, "local": local, "period2": period2}[a.what](a)


if __name__ == "__main__":
    main()
