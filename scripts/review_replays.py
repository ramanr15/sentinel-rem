"""Post hoc replays of the recorded IQM sessions, added after an external review of the paper.

Nothing here is confirmatory: every analysis was chosen after the data were known. Every arm is
replayed on the same recorded counts with the frozen classes of sentinel_rem.policies; the pooled
arm is the certified configuration with split_circuits=False (Proposition 2', threshold log(2n/0.024)).

  sessions   post-change errors per session (unmitigated, static, TREX where run, certified split and
             pooled, bank without alarm), per-batch metric, session-averaged metric (mean signed error
             of each observable over the post-change batches, then mean absolute value) and the metric
             with every estimate clipped to [-1, 1]
  alarms     split and pooled certified alarms in every IQM session with a hidden change
  shares     the sixteen confirmatory sessions with sentinel and calibration shots thinned at random
  drift      carried calibration under natural drift, divided by whether the certified detector
             alarmed before the induced change, and the rule "recalibrate when it alarms"
  evidence   e-process on the signs of the session differences (win probability uniform on [1/2, 1])

    python scripts/review_replays.py [sessions alarms shares drift evidence]
Output: results/review/*.csv, *.json
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.integrate import quad

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.bits import thin_counts  # noqa: E402
from sentinel_rem.evaluate import evaluate_session  # noqa: E402
from sentinel_rem.stats import exact_signflip_p  # noqa: E402

OUT = ROOT / "results" / "review"
CONF = [f"garnet_e1_s{k:02d}" for k in range(9, 17)] + [f"emerald_em_s{k:02d}" for k in range(1, 9)]
P2 = [f"garnet_p2_g{k:02d}" for k in range(1, 5)] + [f"emerald_p2_m{k:02d}" for k in range(1, 5)]
TREX = ["garnet_e1_s03", "garnet_e1_s04", "garnet_e1_s13", "garnet_e1_s14"]
CERT, POOL = "sentinel_certified", "sentinel_certified_pooled"
VAR = {"sentinel_variants": [{"name": POOL, "kwargs": dict(detector="exact", reset_mode="fresh", split_circuits=False,
                                                            alpha_run=0.024, bank_restart="shrink:0.5")}]}
UNAUDITED = {"garnet_e10_s01", "garnet_e10_s02", "emerald_p2_m01", "emerald_p2_m02", "emerald_p2_m03", "emerald_p2_m04"}


def cfg(*pols):
    return {"policy": {"only_policies": list(pols), "extra_baselines": VAR}}


def tau_of(run):
    return json.loads((ROOT / "runs" / run / "injection_sealed.json").read_text())["change_batch"]


def save(name, obj):
    OUT.mkdir(parents=True, exist_ok=True)
    if isinstance(obj, pd.DataFrame):
        obj.to_csv(OUT / f"{name}.csv", index=False)
    else:
        (OUT / f"{name}.json").write_text(json.dumps(obj, indent=1, default=float) + "\n")
        print(json.dumps(obj, indent=1, default=float))


def metrics(df, tau):
    p = df[(df.t >= tau) & (df.kind == "product")].copy()
    p["e"] = p.est - p.ideal
    p["ec"] = p.est.clip(-1, 1) - p.ideal
    out = {}
    for pol, g in p.groupby("policy"):
        out[pol] = {"batch": g.e.abs().groupby(g.t).mean().mean(),
                    "session_avg": g.groupby(["workload", "S"]).e.mean().abs().mean(),
                    "clipped": g.ec.abs().groupby(g.t).mean().mean()}
    return out


def sessions():
    rows = []
    for r in sorted(set(CONF + P2 + TREX)):
        d, recs = load_records(ROOT / "runs" / r)
        df, _ = evaluate_session(d, recs, cfg=cfg("unmitigated", "static", "sentinel", "sentinel_noreset", CERT, POOL), R=4, seed=0)
        for pol, m in metrics(df, tau_of(r)).items():
            rows.append({"run": r, "policy": pol, **m})
    s = pd.DataFrame(rows)
    save("sessions", s)
    k = {m: s.pivot(index="run", columns="policy", values=m) for m in ("batch", "session_avg", "clipped")}
    res = {}
    for m, t in k.items():
        c = t.loc[CONF]
        res[f"confirmatory, {m}"] = {**{p: round(c[p].mean(), 4) for p in c.columns if p != "trex"},
            "certified_wins": int((c.static > c[CERT]).sum()), "pooled_wins": int((c.static > c[POOL]).sum()),
            "mean_relative_reduction": round(float((1 - c[CERT] / c.static).mean()), 3)}
        q = t.loc[P2]
        res[f"second period, {m}"] = {"wins": int((q.static > q[CERT]).sum()), "p": exact_signflip_p((q.static - q[CERT]).values),
                                      "differences": (q.static - q[CERT]).round(4).to_dict()}
    c = k["batch"].loc[CONF]
    res["static worse than unmitigated"] = {r: round(float(v), 4) for r, v in (c.static - c.unmitigated).items() if v > 0}
    q = k["batch"].loc["emerald_p2_m01"]; res["p2_m01 mean errors"] = q.round(1).to_dict()
    t = k["batch"].loc[TREX, ["unmitigated", "static", "trex", CERT, POOL]]
    res["TREX sessions"] = {**t.round(4).T.to_dict(), "mean": t.mean().round(4).to_dict()}
    save("sessions_summary", res)


def alarms():
    rows = []
    for run in sorted((ROOT / "runs").iterdir()):
        r = run.name
        if not r.startswith(("garnet_", "emerald_")) or not (run / "injection_sealed.json").exists() or not (run / "records.jsonl").exists():
            continue
        d, recs = load_records(run); tau = tau_of(r)
        if tau is None or tau > max(x["t"] for x in recs) or "sent:0" not in recs[0]["counts"]:
            continue
        d = dict(d, thetas=[], bell=False, ghz=False, mirror_targets={}, twirl=[])
        _, det = evaluate_session(d, recs, cfg=cfg(CERT, POOL), R=2, seed=0)
        row = {"run": r, "tau": tau}
        for pol, lab in ((CERT, "split"), (POOL, "pooled")):
            al = det[(det.policy == pol) & (det.alarm == True)].t.tolist()  # noqa: E712
            post = [t for t in al if t >= tau]
            row |= {f"{lab}_alarms": str(al), f"{lab}_early": any(t < tau for t in al), f"{lab}_delay": post[0] - tau if post else None}
        rows.append(row)
    s = pd.DataFrame(rows); save("alarms", s); c = s[s.run.isin(CONF)]
    save("alarms_summary", {"sessions": len(s), **{f"{l}: {q}": v for l in ("split", "pooled") for q, v in
         {"early": s[s[f"{l}_early"]].run.tolist(), "missed": s[s[f"{l}_delay"].isna()].run.tolist(),
          "change batch, confirmatory": int((c[f"{l}_delay"] == 0).sum())}.items()}})


def shares(draws=20):
    rows = []
    for shots in (200, 100, 50, 25):
        for rep in range(1 if shots == 200 else draws):
            for i, r in enumerate(CONF):
                d, recs = load_records(ROOT / "runs" / r); rng = np.random.default_rng([rep, shots, i])
                d = dict(d, twirl=[], bell=False, sentinel_shots=shots)
                new = [dict(x, counts={k: (thin_counts(v, sum(v.values()) * shots // 200, rng) if k.startswith("sent:") and shots < 200 else v)
                                        for k, v in x["counts"].items()}) for x in recs]
                tau = tau_of(r)
                df, det = evaluate_session(d, new, cfg=cfg("static", CERT, POOL), R=2, seed=0)
                m = metrics(df, tau)
                rows.append({"shots": shots, "share": round(4 * shots / (4 * shots + 600), 3), "draw": rep, "run": r,
                             **{p: m[p]["batch"] for p in m},
                             **{f"missed_{p}": not ((det.policy == p) & (det.alarm == True) & (det.t >= tau)).any() for p in (CERT, POOL)}})  # noqa: E712
        print(shots, flush=True)
    s = pd.DataFrame(rows); save("shares", s); res = {}
    for sh, g in s.groupby("share"):
        e = g.groupby("run")[["static", CERT, POOL]].mean(); per = g.groupby("draw")
        res[f"{100 * sh:.0f}%"] = {**e.mean().round(4).to_dict(), "wins_of_16_mean_over_draws": per.apply(lambda x: (x.static > x[CERT]).sum()).mean(),
              "wins_range": [int(per.apply(lambda x: (x.static > x[CERT]).sum()).min()), int(per.apply(lambda x: (x.static > x[CERT]).sum()).max())],
              "missed_split": per[f"missed_{CERT}"].sum().mean(), "missed_pooled": per[f"missed_{POOL}"].sum().mean()}
    save("shares_summary", res)


def drift():
    sess = []
    for run in sorted((ROOT / "runs").iterdir()):   # pairing rule of scripts/carried_calibration.py
        if not (run / "injection_sealed.json").exists() or not (run / "records.jsonl").exists():
            continue
        d = json.loads((run / "design.json").read_text()); first = json.loads((run / "records.jsonl").open().readline())
        if first.get("t") != 0 or "sent:0" not in first["counts"]:
            continue
        cal = [x for x in json.loads((run / "calibration_ids.json").read_text()).values() if x] if (run / "calibration_ids.json").exists() else []
        sess.append({"run": run.name, "device": run.name.split("_")[0], "layout": str(d["layout"]), "sent": str(d["sentinels"]),
                     "time": first.get("time_start"), "cal": cal[0][:8] if cal else "", "tau": tau_of(run.name)})
    S = pd.DataFrame(sess).dropna(subset=["time"]).sort_values("time"); summ = {}
    for lab, pool in (("as first analysed", S), ("audited sessions only", S[~S.run.isin(UNAUDITED)])):
        rows = []
        for b in pool.itertuples():
            prev = pool[(pool.device == b.device) & (pool.layout == b.layout) & (pool.sent == b.sent) & (pool.time < b.time) & (pool.cal != b.cal)]
            if b.tau < 4 or prev.empty:
                continue
            a = prev.iloc[-1]
            dB, rB = load_records(ROOT / "runs" / b.run); _, rA = load_records(ROOT / "runs" / a.run)
            dB = dict(dB, twirl=[]); pre = [x for x in rB[1:] if x["t"] < b.tau]; e = {}
            for l, r0 in (("carried", rA[0]), ("fresh", rB[0])):
                df, det = evaluate_session(dB, [r0] + pre, cfg=cfg("static", "sentinel_noreset", CERT, POOL), R=2, seed=0)
                e[l] = df[df.kind == "product"].groupby(["policy", "t"]).abs_err.mean().unstack(0)
                if l == "carried":
                    al = {p: det[(det.policy == p) & (det.alarm == True)].t.tolist() for p in (CERT, POOL)}  # noqa: E712
            c, f = e["carried"], e["fresh"].static; row = {"B": b.run, "A": a.run, "cal": b.device + ":" + b.cal, "carried": c.static.mean(), "fresh": f.mean(),
                   "certified": c[CERT].mean(), "pooled": c[POOL].mean(), "bank_no_alarm": c.sentinel_noreset.mean()}
            for p, l in ((CERT, "split"), (POOL, "pooled")):
                t1 = al[p][0] if al[p] else None
                row |= {f"alarm_{l}": t1, f"recal_after_alarm_{l}": np.where(c.index > (t1 or 99), f, c.static).mean(),
                        f"recal_if_first_batch_{l}": np.where(c.index > 1, f, c.static).mean() if t1 == 1 else c.static.mean()}
            rows.append(row)
        P = pd.DataFrame(rows); P["excess"] = P.carried - P.fresh
        save("drift_" + ("all" if lab.startswith("as") else "audited"), P)
        rng = np.random.default_rng(0); res = {"pairs": len(P), "pairs_using_replaced_session": int((P.A.isin(UNAUDITED) | P.B.isin(UNAUDITED)).sum()), "calibration_sets": P.cal.nunique(),
            "means": P.drop(columns=["B", "A", "cal", "alarm_split", "alarm_pooled"]).mean().round(4).to_dict(),
            "certified_better_pairs": int((P.certified < P.carried).sum()),
            "certified_better_calsets": int((P.assign(g=P.carried - P.certified).groupby("cal").g.mean() > 0).sum())}
        for l in ("split", "pooled"):
            res[f"{l}: alarm in first batch"] = int((P[f"alarm_{l}"] == 1).sum())
            for n, g in (("alarm", P[P[f"alarm_{l}"].notna()]), ("no alarm", P[P[f"alarm_{l}"].isna()])):
                bs = [g.excess.values[rng.integers(len(g), size=len(g))].mean() for _ in range(10000)]
                cl = [x.excess.values for _, x in g.groupby("cal")]
                bc = [np.concatenate([cl[i] for i in rng.integers(len(cl), size=len(cl))]).mean() for _ in range(10000)]
                res[f"{l}: {n}"] = {"pairs": len(g), "calsets": len(cl), "excess": round(g.excess.mean(), 4), "ci95_pairs": np.quantile(bs, [.025, .975]).round(4).tolist(),
                                    "ci95_calset_bootstrap": np.quantile(bc, [.025, .975]).round(4).tolist()}
        summ[lab] = res
    save("drift_summary", summ)


def evidence():
    def e(w, n):
        return quad(lambda p: 2 * (2 * p) ** w * (2 * (1 - p)) ** (n - w), 0.5, 1)[0]
    save("sign_eprocess", {"16 confirmatory sessions, 16 wins": e(16, 16), "24 frozen sessions, 23 wins": e(23, 24),
                           "5 blocks, first period": e(5, 5), "5 calibration sets, 4 wins (faulty session's set a loss)": e(4, 5)})


if __name__ == "__main__":
    for part in sys.argv[1:] or ["sessions", "alarms", "shares", "drift", "evidence"]:
        globals()[part]()
