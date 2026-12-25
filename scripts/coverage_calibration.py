"""Why the certified controller's readout-model intervals under-cover, and a cross-validated
calibration of their width (review request; post hoc).

The 95% intervals are Bayesian credible intervals of the readout model: they carry the
uncertainty of the calibration posterior and of the target counts under that model. Their
coverage on hardware was 0.92 (product probes) and 0.94 (Bell pairs) after the change. This script
(1) locates the shortfall: by batch relative to the certified alarm (the alarm batch is selected,
the next batches rest on few shots) and by observable weight; (2) estimates, on one device's
sessions, the factor kappa by which the half-widths must be scaled for 95% coverage, and applies
it to the other device's sessions (Garnet -> Emerald and back), so that the calibrated coverage is
measured on data that played no part in choosing kappa.

    python scripts/coverage_calibration.py
Output: results/coverage_calibration/{rows.csv, summary.json}
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.evaluate import evaluate_session  # noqa: E402

RUNS = [f"garnet_e1_s{k:02d}" for k in range(9, 17)] + [f"emerald_em_s{k:02d}" for k in range(1, 9)]
OUT = ROOT / "results" / "coverage_calibration"


def main():
    cfg = json.loads((ROOT / "configs" / "e1_s09.json").read_text())
    cfg["policy"]["only_policies"] = ["sentinel_certified"]
    rows = []
    for r in RUNS:
        run = ROOT / "runs" / r
        design, recs = load_records(run)
        df, det = evaluate_session(design, recs, cfg=cfg, R=200, seed=0)
        tau = json.loads((run / "injection_sealed.json").read_text())["change_batch"]
        al = det[(det.alarm == True) & (det.t >= tau)].t  # noqa: E712
        ta = int(al.min()) if len(al) else None
        # sessions with a TREX arm return TREX rows whatever only_policies says: keep the certified arm only
        p = df[(df.t >= tau) & df.kind.isin(["product", "bell"]) & (df.policy == "sentinel_certified")].copy()
        p["run"], p["device"], p["tau"], p["alarm_batch"] = r, r.split("_")[0], tau, ta
        rows.append(p)
        print(r, flush=True)
    d = pd.concat(rows)
    d["hw"] = (d.hi - d.lo) / 2
    d["z"] = (d.est - d.ideal).abs() / d.hw.clip(lower=1e-9)
    d["rel"] = np.where(d.alarm_batch.isna(), "no alarm",
                        np.where(d.t < d.alarm_batch, "before alarm", np.where(d.t == d.alarm_batch, "alarm batch", "after alarm")))
    OUT.mkdir(parents=True, exist_ok=True)
    d.to_csv(OUT / "rows.csv", index=False)
    res = {"coverage": {k: round(float(g.covered.mean()), 4) for k, g in d.groupby("kind")},
           "coverage_by_batch": {f"{k[0]} | {k[1]}": [round(float(g.covered.mean()), 3), int(len(g))]
                                 for k, g in d.groupby(["kind", "rel"])},
           "coverage_by_weight": {f"{k[0]} | weight {k[1]}": round(float(g.covered.mean()), 3) for k, g in d.groupby(["kind", "weight"])}}
    cal = {}
    for kind in ("product", "bell"):
        x = d[d.kind == kind]
        for tune, ev in (("garnet", "emerald"), ("emerald", "garnet")):
            kappa = float(np.quantile(x[x.device == tune].z, 0.95))
            y = x[x.device == ev]
            cal[f"{kind}: tune {tune}, evaluate {ev}"] = {"kappa": round(kappa, 3), "raw_coverage": round(float(y.covered.mean()), 4),
                                                          "calibrated_coverage": round(float((y.z <= kappa).mean()), 4)}
    res["cross_device_calibration"] = cal
    (OUT / "summary.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
