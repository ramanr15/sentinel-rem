"""Replay sessions with the pair model on the fixed matching and on pairs chosen from the
calibration block's own crosstalk estimates (couplings with x > 0.02 by more than two
standard errors). Errors on all product observables, on the observables that contain a
chosen pair, and on Bell pairs; post-change coverage as well.

    python scripts/pair_selection_replay.py --runs runs/garnet_e1_s01 ... --config configs/e1_s01.json \
        --out results/pair_selection
"""
import argparse
import ast
import copy
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.evaluate import evaluate_session  # noqa: E402
from sentinel_rem.sentinels import crosstalk_estimates, data_driven_pairs  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--R", type=int, default=100)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    base = json.loads(Path(a.config).read_text())
    rows, xts = [], []
    for r in a.runs:
        run = Path(r)
        design, recs = load_records(run)
        tau = json.loads((run / "injection_sealed.json").read_text()).get("change_batch")
        S = np.array(design["sentinels"])
        c0 = {i: recs[0]["counts"][f"sent:{i}"] for i in range(len(S))}
        xt = crosstalk_estimates(c0, S, [tuple(e) for e in design["edges"]], design["n"])
        auto = data_driven_pairs(xt, design["n"])
        lay = design["layout"]
        for d in xt:
            xts.append({"run": run.name, "qubit": f"QB{lay[d['qubit']] + 1}",
                        "neighbour": f"QB{lay[d['neighbour']] + 1}", "x": d["x"], "se": d["se"]})
        for mode in ("fixed", "auto"):
            cfg = copy.deepcopy(base)
            cfg["policy"]["only_policies"] = ["static", "sentinel", "sentinel_pair"]
            if mode == "auto":
                cfg["policy"]["model_pairs"] = "auto"
            df, _ = evaluate_session(design, recs, cfg=cfg, R=a.R, seed=0)
            post = df[df.t >= tau]
            pairset = [tuple(p) for p in (auto if mode == "auto" else design["pairs"])]
            post = post.assign(has_pair=post.S.apply(
                lambda s: any(set(p) <= set(ast.literal_eval(s)) for p in pairset)))
            for (kind, pol), g in post.groupby(["kind", "policy"]):
                rows.append({"run": run.name, "mode": mode, "pairs": str([(lay[i] + 1, lay[j] + 1) for i, j in pairset]),
                             "kind": kind, "policy": pol, "err": g.abs_err.mean(), "coverage": g.covered.mean(),
                             "err_pair_obs": g[g.has_pair].abs_err.mean() if g.has_pair.any() else np.nan})
        print(run.name, auto, flush=True)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out / "errors.csv", index=False)
    pd.DataFrame(xts).to_csv(out / "crosstalk.csv", index=False)


if __name__ == "__main__":
    main()
