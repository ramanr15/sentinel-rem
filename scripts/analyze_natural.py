"""Frozen analysis of the prospective natural-drift programme (docs/PLAN_NATURAL.md). Run it once.

    python scripts/analyze_natural.py                    # refuses until all 12 sessions are in
    python scripts/analyze_natural.py --final            # at the cut-off date, with the sessions that exist
    python scripts/analyze_natural.py --simulate 40      # power, on synthetic sessions (no hardware data of the programme)
    python scripts/analyze_natural.py --simulate 40 --without 092df1e6    # the same without the most extreme December set
    python scripts/analyze_natural.py --simulate 40 --null                # no drift at all

For session B and a carried calibration A (the old one, or the previous session's), every arm gets A's
calibration block as batch 0 and B's batches 1..8. Error: for each product-probe observable the signed
error is averaged over the eight batches, then the mean absolute value over observables is taken.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
import review_replays as rr  # noqa: E402
import warning_baselines as wb  # noqa: E402  (adds the rule "clear if at least three channels cross")
from natural_common import LAST, OLD, SESSIONS, calsets, done, previous  # noqa: E402
from sentinel_rem.acquisition import Design, load_records  # noqa: E402
from sentinel_rem.model import stats_from_counts  # noqa: E402
from sentinel_rem.stats import exact_signflip_p  # noqa: E402

MAIN = "sentinel_many3"                    # pooled certified test, bank cleared only if >= 3 channels cross
ARMS = {"static": "carried", MAIN: "controller", rr.POOL: "controller, clear on every alarm", "sentinel_noreset": "bank, no test", "sentinel": "plug-in controller"}
OUT = ROOT / "results" / "natural"


def reorder(dA, rA0, dB):
    """A's calibration block with its sentinel circuits in B's order (the four patterns are the same)."""
    pos = {tuple(s): i for i, s in enumerate(dA["sentinels"])}
    return dict(rA0, t=0, counts={f"sent:{i}": rA0["counts"][f"sent:{pos[tuple(s)]}"] for i, s in enumerate(dB["sentinels"])})


def channels(d, rec):
    S = np.array(d["sentinels"], np.int8)
    return stats_from_counts({r: rec["counts"][f"sent:{r}"] for r in range(len(S))}, S, [], d["n"]).local


def one(dB, rB, dA, rA0):
    """Errors per arm with A's calibration carried into B, and the first alarm of each rule."""
    a0 = reorder(dA, rA0, dB)
    df, det = wb.ev.evaluate_session(dB, [a0] + rB[1:], cfg=rr.cfg("static", "sentinel", "sentinel_noreset", rr.POOL), R=2, seed=0)
    fr, _ = wb.ev.evaluate_session(dB, rB, cfg=rr.cfg("static", "unmitigated"), R=2, seed=0)
    out = {}
    for q in ("session_avg", "batch"):
        m, f = rr.metrics(df, 1), rr.metrics(fr, 1)
        out |= {f"{v}|{q}": m[k][q] for k, v in ARMS.items()} | {f"fresh|{q}": f["static"][q], f"unmitigated|{q}": f["unmitigated"][q]}
    b = df[df.kind == "bell"].assign(e=lambda x: x.est - x.ideal).groupby(["policy", "S"]).e.mean().abs().groupby("policy").mean()
    out |= {f"{v}|bell": b[k] for k, v in ARMS.items()}
    first = lambda p: next(iter(det[(det.policy == p) & (det.alarm == True)].t.tolist()), None)  # noqa: E712
    x, y = channels(dB, a0), channels(dB, rB[1]); n = dB["n"]
    p = min(fisher_exact([[x[q, s, 1 - s], x[q, s, s]], [y[q, s, 1 - s], y[q, s, s]]])[1] for q in range(n) for s in (0, 1))
    return out | {"alarm certified": first(rr.POOL), "alarm plug-in": first("sentinel"), "alarm one-shot": 1 if p < 0.024 / (2 * n) else None}


def perm_p(x, flag, reps=20000):
    """One-sided permutation p of mean(x | flag) - mean(x | no flag)."""
    x, flag = np.asarray(x, float), np.asarray(flag, bool); k = flag.sum()
    if k in (0, len(x)):
        return None
    rng = np.random.default_rng(0); d = lambda f: x[f].mean() - x[~f].mean(); o = d(flag)
    return float((1 + sum(d(rng.permutation(flag)) >= o - 1e-15 for _ in range(reps))) / (reps + 1))


def analyse(load, runs, perms=20000):
    rows = []
    for r in runs:
        dB, rB = load(r); dev = r.split("_")[0]
        for src, a in (("old", OLD[dev]), ("previous", previous(r))):
            if a in SESSIONS[dev] and a not in runs:   # the previous session was lost: take the latest one there is
                a = next((x for x in reversed(SESSIONS[dev][:SESSIONS[dev].index(r)]) if x in runs), LAST[dev])
            dA, rA = load(a); rows.append({"run": r, "carried from": src, "A": a, **one(dB, rB, dA, rA[0])})
    d = pd.DataFrame(rows); res = {"sessions": len(runs)}
    for src in ("old", "previous"):
        x = d[d["carried from"] == src].set_index("run"); s = {}
        for q in ("session_avg", "batch", "bell"):
            c = x[f"carried|{q}"]
            for arm in list(ARMS.values())[1:] + (["fresh"] if q != "bell" else []):
                g = c - x[f"{arm}|{q}"]
                s[f"{q}: carried minus {arm}"] = {"mean": g.mean(), "wins": int((g > 0).sum()), "p_signflip": exact_signflip_p(g.values)}
        ex = x["carried|session_avg"] - x["fresh|session_avg"]
        for k in ("certified", "plug-in", "one-shot"):
            f = x[f"alarm {k}"].notna()
            s[f"alarm {k}"] = {"sessions flagged": int(f.sum()), "excess flagged": ex[f].mean(), "excess not flagged": ex[~f].mean(), "p_permutation": perm_p(ex, f, perms)}
        res[src] = s
    key = "session_avg: carried minus controller"
    p1, p2 = res["old"][key]["p_signflip"], res["previous"][key]["p_signflip"]
    res["H1, old calibration"] = {"p": p1, "passes": p1 <= 0.05}
    res["H2, previous calibration (tested only if H1 passes)"] = {"p": p2, "passes": bool(p1 <= 0.05 and p2 <= 0.05)}
    return d, res


# ------------------------------------------------------------------ simulation
def recorded_rates():
    """Flip rates per (sentinel pattern, qubit) of the block under each recorded calibration set, by device."""
    out = {}
    for dev, ref in OLD.items():
        d0, _ = load_records(ROOT / "runs" / ref); sets = {}
        for run in sorted((ROOT / "runs").iterdir()):
            if not run.name.startswith(dev) or run.name in SESSIONS[dev] or not (run / "records.jsonl").exists() or not (run / "design.json").exists():
                continue
            d = json.loads((run / "design.json").read_text())
            if d["layout"] != d0["layout"] or sorted(d["sentinels"]) != sorted(d0["sentinels"]) or not calsets(run.name):
                continue
            rec = json.loads((run / "records.jsonl").open().readline())
            if rec.get("t") != 0:
                continue
            c = stats_from_counts({r: reorder(d, rec, d0)["counts"][f"sent:{r}"] for r in range(4)}, np.array(d0["sentinels"], np.int8), [], 6).circ
            e = np.array([[(c[r, q, s[q], 1 - s[q]] + .5) / (c[r, q, s[q]].sum() + 1) for q in range(6)] for r, s in enumerate(d0["sentinels"])])
            sets.setdefault(calsets(run.name)[0], []).append((rec["time_start"], e))
        out[dev] = (d0, {k: np.mean([x[1] for x in v], 0) for k, v in sorted(sets.items(), key=lambda kv: min(str(x[0]) for x in kv[1]))})
    return out


def fake_session(d0, e, seed, rng, T=8, n_product=6):
    """Counts of one planned session at constant flip rates e[pattern, qubit]; probes use the mean over patterns."""
    dz = json.loads((ROOT / "configs/na_g01.json").read_text())["design"] | {"seed": int(seed)}
    d = Design(edges=d0["edges"], layout=d0["layout"], **dz).build().to_json(); n = 6
    S = np.array(d["sentinels"]); pos = {tuple(s): i for i, s in enumerate(d0["sentinels"])}
    P = np.array(d0["sentinels"]); m = np.array([[e[P[:, q] == s, q].mean() for s in (0, 1)] for q in range(n)])

    def cnt(bits):
        u, c = np.unique(bits, axis=0, return_counts=True)
        return {"".join(str(b) for b in x[::-1]): int(k) for x, k in zip(u, c)}

    noisy = lambda b, f: np.where(rng.random(b.shape) < f, 1 - b, b)
    sent = lambda k: {f"sent:{i}": cnt(noisy(np.tile(s, (k, 1)), e[pos[tuple(s)]][None])) for i, s in enumerate(S)}
    recs = [{"t": 0, "counts": sent(200 * (2 + T))}]
    for t in range(1, T + 1):
        c = sent(200)
        for k, th in enumerate(d["thetas"]):
            b = (rng.random((200, n)) < np.sin(np.array(th) / 2) ** 2).astype(int); c[f"prod:{k}"] = cnt(noisy(b, np.where(b, m[:, 1], m[:, 0])))
        b = np.zeros((200, n), int)
        for i, j in d["pairs"]:
            b[:, i] = b[:, j] = rng.integers(0, 2, 200)
        c["bell"] = cnt(noisy(b, np.where(b, m[:, 1], m[:, 0]))); recs.append({"t": t, "counts": c})
    return d, recs


def simulate(reps, null=False, without=None):
    R = recorded_rates()
    for d0, sets in R.values():
        for k in [k for k in sets if without and k.startswith(without)]:
            del sets[k]
    print({k: len(v[1]) for k, v in R.items()}, "recorded calibration sets"); rows = []
    for i in range(reps):
        rng = np.random.default_rng([20270101, i]); S = {}
        for dev, runs in SESSIONS.items():
            d0, sets = R[dev]; keys = list(sets); ref = calsets(OLD[dev])[0]; cur = keys[-1]
            S[OLD[dev]] = fake_session(d0, sets[ref], 1, rng); S[LAST[dev]] = fake_session(d0, sets[ref if null else cur], 2, rng)
            for k, r in enumerate(runs):
                cur = ref if null else rng.choice([x for x in keys if x != cur])
                S[r] = fake_session(d0, sets[cur], json.loads((ROOT / "configs" / (r.split("_", 1)[1] + ".json")).read_text())["design"]["seed"], rng)
        d, res = analyse(S.__getitem__, [r for v in SESSIONS.values() for r in v], perms=300)
        row = {"H1": res["H1, old calibration"]["passes"], "H2": res["H2, previous calibration (tested only if H1 passes)"]["passes"]}
        for s in ("old", "previous"):
            x = d[d["carried from"] == s]
            row |= {f"{s}: gain": res[s]["session_avg: carried minus controller"]["mean"], f"{s}: fresh gain": res[s]["session_avg: carried minus fresh"]["mean"],
                    f"{s}: frozen-metric p<.05": res[s]["batch: carried minus controller"]["p_signflip"] <= .05,
                    f"{s}: alarm p<.05": (res[s]["alarm certified"]["p_permutation"] or 1) <= .05, f"{s}: flagged": x["alarm certified"].notna().mean()}
        rows.append(row)
        if (i + 1) % 10 == 0:
            print(i + 1, pd.DataFrame(rows).mean().round(4).to_dict(), flush=True)
    s = pd.DataFrame(rows); OUT.mkdir(parents=True, exist_ok=True); s.to_csv(OUT / f"power{'_null' if null else ''}{'_without_' + without if without else ''}.csv", index=False); print(s.mean().round(4).to_string())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--final", action="store_true"); ap.add_argument("--simulate", type=int); ap.add_argument("--null", action="store_true"); ap.add_argument("--without", help="leave out one recorded calibration set"); a = ap.parse_args()
    if a.simulate:
        simulate(a.simulate, a.null, a.without); sys.exit()
    ok = [r for v in SESSIONS.values() for r in v if done(r) and len(calsets(r)) == 1]
    if len(ok) < 12 and not a.final:
        sys.exit(f"{len(ok)} of 12 sessions are complete. No endpoint is computed before the last one (or the cut-off, --final).")
    if (OUT / "summary.json").exists():
        sys.exit("results/natural/summary.json exists: the analysis runs once.")
    d, res = analyse(lambda r: load_records(ROOT / "runs" / r), ok)
    OUT.mkdir(parents=True, exist_ok=True); d.to_csv(OUT / "sessions.csv", index=False)
    (OUT / "summary.json").write_text(json.dumps(res, indent=1, default=float) + "\n"); print(json.dumps(res, indent=1, default=float))
