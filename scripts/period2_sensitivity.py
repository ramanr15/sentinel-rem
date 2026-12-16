"""Second calibration period: sensitivity to the p2_m01 readout fault (post hoc).

In p2_m01 (Emerald block A, calibration set 16766f7d) the measured bits of logical qubits 2 and
5 (physical QB51 and QB52) came back exchanged: in the two sentinel circuits that prepare those
qubits in opposite states, each reported the other's state 98-99% of the time, while the
circuits preparing them alike were normal. The adapter's layout check had confirmed that every
circuit sat on the requested qubits, so the exchange happened on the device side. Assignment
rates near 0.99 violate assumption A3 (rates in [1e-4, 0.5]); the session is outside the
model and the guarantee.

The frozen result (results/certified_period2) is kept as it is. Beside it this script reports:
  (a) A3 rule: sessions with any calibration-block assignment rate above 0.5 left out;
  (b) correction: p2_m01 with bits 2 and 5 swapped back in every record.
p2_m02 stays out of the cluster analysis in both (earlier calibration set, as the plan says).

    python scripts/period2_sensitivity.py
Output: results/certified_period2/sensitivity.json
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.bits import counts_to_arrays  # noqa: E402
from sentinel_rem.evaluate import evaluate_session  # noqa: E402
from sentinel_rem.stats import exact_signflip_p  # noqa: E402

NEW = ["garnet_p2_g01", "garnet_p2_g02", "garnet_p2_g03", "garnet_p2_g04",
       "emerald_p2_m01", "emerald_p2_m02", "emerald_p2_m03", "emerald_p2_m04"]
EARLY = {"garnet": "71340e4b", "emerald": "b578d9a8"}


def max_cal_rate(run):
    d, recs = load_records(run)
    r0, mx = recs[0], 0.0
    for k, s in enumerate(d["sentinels"]):
        b, w = counts_to_arrays(r0["counts"][f"sent:{k}"], d["n"])
        p1 = (b * w[:, None]).sum(0) / w.sum()
        mx = max(mx, float(np.where(np.array(s) == 1, 1 - p1, p1).max()))
    return mx


def swapped_copy(run, a=2, b=5):
    tmp = Path(tempfile.mkdtemp()) / run.name
    shutil.copytree(run, tmp)
    p = tmp / "records.jsonl"
    recs = [json.loads(line) for line in p.open()]
    for r in recs:
        new = {}
        for lab, c in r["counts"].items():
            out = {}
            for k, v in c.items():
                s = list(k)
                n = len(s)
                s[n - 1 - a], s[n - 1 - b] = s[n - 1 - b], s[n - 1 - a]
                kk = "".join(s)
                out[kk] = out.get(kk, 0) + v
            new[lab] = out
        r["counts"] = new
    p.write_text("".join(json.dumps(r) + "\n" for r in recs))
    return tmp


def session_diff(run, cfg):
    d, recs = load_records(run)
    tau = json.loads((run / "injection_sealed.json").read_text())["change_batch"]
    df, _ = evaluate_session(d, recs, cfg=cfg, R=400, seed=0)
    g = df[(df.t >= tau) & (df.kind == "product")]
    e = {p: float(g[g.policy == p].groupby("t").abs_err.mean().mean()) for p in ("static", "sentinel_certified")}
    return e["static"] - e["sentinel_certified"]


def calset(run):
    ids = set(json.loads((run / "calibration_ids.json").read_text()).values())
    return next(iter(ids))[:8]


def summarise(rows, label):
    s = pd.DataFrame(rows)
    new = s[s.period == 2]
    c = s[~((s.period == 2) & (s.calset == s.device.map(EARLY)))]
    cl = c.groupby(c.device + ":" + c.calset).d.mean()
    bl = c.groupby(["block", "period"]).d.mean().unstack()
    return {"label": label,
            "new_period_favouring": f"{int((new.d > 0).sum())} of {len(new)}",
            "new_period_signflip_p": exact_signflip_p(new.d.values),
            "new_period_mean_difference": round(float(new.d.mean()), 4),
            "clusters": {k: round(float(v), 4) for k, v in cl.items()},
            "clusters_favouring": f"{int((cl > 0).sum())} of {len(cl)}",
            "cluster_signflip_p": exact_signflip_p(cl.values),
            "blocks_favouring_in_both_periods": int((bl.dropna() > 0).all(axis=1).sum()),
            "blocks_with_both_periods": int(bl.dropna().shape[0]),
            "all_sessions_favouring": f"{int((s.d > 0).sum())} of {len(s)}",
            "all_sessions_signflip_p_if_independent": exact_signflip_p(s.d.values)}


def main():
    cfg = json.loads((ROOT / "configs" / "e1_s09.json").read_text())
    old = pd.read_csv(ROOT / "results" / "certified_prospective" / "sessions.csv")
    base = []
    for _, r in old.iterrows():
        run = ROOT / "runs" / r.run
        lay = json.loads((ROOT / "configs" / (r.run.split("_", 1)[1] + ".json")).read_text())["hardware"]["layout"]
        base.append({"run": r.run, "device": r.device, "period": 1, "calset": calset(run),
                     "block": f"{r.device}:{sorted(lay)}", "d": r.product_static - r.product_sentinel_certified})
    rates, rows_a, rows_b = {}, list(base), list(base)
    for name in NEW:
        run = ROOT / "runs" / name
        dev = name.split("_")[0]
        lay = json.loads((ROOT / "configs" / (name.split("_", 1)[1] + ".json")).read_text())["hardware"]["layout"]
        common = {"run": name, "device": dev, "period": 2, "calset": calset(run), "block": f"{dev}:{sorted(lay)}"}
        rates[name] = round(max_cal_rate(run), 3)
        if rates[name] <= 0.5:
            dd = session_diff(run, cfg)
            rows_a.append({**common, "d": dd})
            rows_b.append({**common, "d": dd})
        else:
            rows_b.append({**common, "d": session_diff(swapped_copy(run), cfg)})
        print(name, rates[name], flush=True)
    res = {"max_calibration_block_assignment_rate": rates,
           "A3_rule": summarise(rows_a, "sessions violating A3 (any calibration rate > 0.5) left out"),
           "swap_corrected": summarise(rows_b, "p2_m01 with bits 2 and 5 swapped back")}
    out = ROOT / "results" / "certified_period2" / "sensitivity.json"
    out.write_text(json.dumps(res, indent=1, default=float) + "\n")
    print(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main()
