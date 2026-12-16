"""Local model, pair model, oracle and unmitigated on the E10-E12 sessions (post hoc, review request).

Post-change product-probe and Bell observables touching the hidden change: mean absolute error
for unmitigated, static, the certified controller with the local model, the same with the pair
model, and the oracle (the true per-batch channel); and the median width of the local and pair
readout-model intervals. The pair model uses the same sentinel counts as the local one, so it
adds no calibration shots.

    python scripts/local_models_compare.py
Output: results/local_changes/models.json
"""
import ast
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.evaluate import evaluate_session  # noqa: E402

POL = ["unmitigated", "static", "sentinel_certified", "sentinel_pair", "oracle"]
res = {}
for e in ("e10", "e11", "e12"):
    rows = []
    for k in (1, 2, 3):
        run = ROOT / "runs" / f"garnet_{e}_s0{k}"
        cfg = json.loads((ROOT / "configs" / f"{e}_s0{k}.json").read_text())
        d, recs = load_records(run)
        df, _ = evaluate_session(d, recs, cfg=cfg, R=400, seed=0)
        sealed = json.loads((run / "injection_sealed.json").read_text())
        hid = set(sealed.get("pair") or sealed.get("coupling") or [sealed.get("qubit")])
        df = df[df.t >= sealed["change_batch"]]
        df = df[df.S.map(lambda x: bool(hid & set(ast.literal_eval(x) if isinstance(x, str) else x)))]
        for kind in ("product", "bell"):
            g = df[df.kind == kind]
            r = {"session": k, "kind": kind}
            for p in POL:
                h = g[g.policy == p]
                r[p] = float(h.groupby("t").abs_err.mean().mean())
            for p in ("sentinel_certified", "sentinel_pair"):
                r[f"width_{p}"] = float(g[g.policy == p].width.median())
                r[f"cov_{p}"] = float(g[g.policy == p].covered.mean())
            rows.append(r)
        print(e, k, flush=True)
    s = pd.DataFrame(rows)
    res[e] = {kind: {c: round(float(v), 4) for c, v in g.drop(columns=["session", "kind"]).mean().items()}
              for kind, g in s.groupby("kind")}
(ROOT / "results" / "local_changes" / "models.json").write_text(json.dumps(res, indent=1) + "\n")
print(json.dumps(res, indent=1))
