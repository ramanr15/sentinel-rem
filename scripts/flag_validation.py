"""Does the crosstalk warning flag pick out the observables that mitigation serves worst?
(review request). For each E1 session the calibration block flags qubits whose neighbourhood
effect exceeds 0.02 by more than two standard errors (Section 4.8 rule). Product-probe
observables are split by whether they involve a flagged qubit; we compare SENTINEL's error,
its gain over unmitigated counts and the coverage of its intervals, over all batches.

    python scripts/flag_validation.py --out results/flag_validation
"""
import argparse, json, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.evaluate import evaluate_session  # noqa: E402
from sentinel_rem.sentinels import crosstalk_estimates  # noqa: E402
ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); a = ap.parse_args()
rows = []
for i in range(1, 9):
    run = Path(f"runs/garnet_e1_s0{i}"); cfg = json.loads(Path(f"configs/e1_s0{i}.json").read_text())
    d, recs = load_records(run)
    S = d["sentinels"]; E = [tuple(e) for e in d["edges"]]
    c = {}
    for k in range(len(S)):
        for b, v in recs[0]["counts"][f"sent:{k}"].items():
            c.setdefault(k, {}); c[k][b] = c[k].get(b, 0) + v
    flagged = {z["qubit"] for z in crosstalk_estimates(c, S, E, d["n"]) if z["x"] - 2 * z["se"] > 0.02}
    df, _ = evaluate_session(d, recs, cfg=cfg, R=200, seed=0)
    df = df[df.kind == "product"]
    import ast
    df["flag"] = df.S.apply(lambda s: any(q in flagged for q in (ast.literal_eval(s) if isinstance(s, str) else s)))
    for pol in ("sentinel", "unmitigated", "static"):
        g = df[df.policy == pol]
        for f, h in g.groupby("flag"):
            rows.append({"run": run.name, "policy": pol, "flagged": f, "n": len(h), "abs_err": h.abs_err.mean(), "coverage": h.covered.mean()})
    print(run.name, "flagged qubits", sorted(flagged), flush=True)
r = pd.DataFrame(rows); Path(a.out).mkdir(parents=True, exist_ok=True); r.to_csv(Path(a.out) / "flag_validation.csv", index=False)
s = r.groupby(["policy", "flagged"]).apply(lambda g: pd.Series({"abs_err": np.average(g.abs_err, weights=g.n), "coverage": np.average(g.coverage, weights=g.n), "n": g.n.sum()}))
print(s.round(4).to_string())
