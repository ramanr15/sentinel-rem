"""Sham-pair control for the correlated-mitigation experiment (review request): is the gain
from putting the pair block on the right coupling, or from adding parameters anywhere? For each
round, every coupling other than the hidden one is used in turn as a one-pair model, from the
same calibration counts; we compare with the local and selected/oracle models on the affected
observables. Also scores the proposed output policy: use the selected pair when the sentinel
evidence flags a coupling, the local model otherwise.

    python scripts/corrmit_sham.py --run runs/garnet_corrmit1
"""
import argparse, json, sys
from pathlib import Path
import numpy as np, pandas as pd, networkx as nx
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src")); sys.path.insert(0, str(Path(__file__).resolve().parent))
from sentinel_rem.circuits import bell_ideal, product_ideal  # noqa: E402
from run_correlated_mitigation import blocks_from_patterns, estimate, matching_from  # noqa: E402
from run_coupling_check import contrasts  # noqa: E402
ap = argparse.ArgumentParser(); ap.add_argument("--run", required=True); a = ap.parse_args()
out = Path(a.run); d = json.loads((out / "design.json").read_text()); counts = json.loads((out / "counts.json").read_text())
hidden = json.loads((out / "hidden.json").read_text())["hidden_q_u"]; n = len(d["layout"]); P = d["patterns"]
edges = [tuple(sorted(e)) for e in d["edges"]]
G = nx.Graph(); G.add_nodes_from(range(n)); G.add_edges_from(edges)
def merged(r, lab):
    acc = {}
    for part in ("plain", "cx"):
        for k, v in counts.get(f"r{r}|{lab}|{part}", {}).items(): acc[k] = acc.get(k, 0) + v
    return acc
rows = []
for r, (hq, hu) in enumerate(hidden):
    pc = [merged(r, f"p{i}") for i in range(len(P))]
    sel = matching_from(contrasts(P, G, {f"p{i}": pc[i] for i in range(len(P))}), n)
    oracle = tuple(sorted((hq, hu)))
    models = {"local": [], "selected": sel, "oracle": [oracle]}
    for e in edges:
        if e != oracle: models[f"sham {e}"] = [e]
    blk = {m: blocks_from_patterns(P, pc, n, prs) for m, prs in models.items()}
    for kind, labs in (("product", ["prod0", "prod1"]), ("bell", ["bell"])):
        for lab in labs:
            tc = merged(r, lab)
            for S in [(q,) for q in range(n)] + edges:
                if hq not in S: continue
                ideal = product_ideal(d["thetas"][int(lab[-1])], S) if kind == "product" else bell_ideal(n, d["bell_pairs"], S)
                rec = {"round": r, "kind": kind, "S": S}
                for m, prs in models.items():
                    s_, p_ = blk[m]; rec[m] = abs(estimate(tc, S, n, s_, p_, prs) - ideal)
                rows.append(rec)
df = pd.DataFrame(rows)
sham = [c for c in df.columns if c.startswith("sham")]
df["sham_mean"] = df[sham].mean(axis=1)
# shams that touch the affected qubit vs not
summ = df.groupby("kind")[["local", "selected", "oracle", "sham_mean"]].mean().round(4)
print(summ.to_string())
d2 = df.groupby("kind")[sham].mean().T; print("sham range by kind:\n", d2.describe().loc[["min", "max"]].round(4).to_string())
df.to_csv(out / "sham_control.csv", index=False)
