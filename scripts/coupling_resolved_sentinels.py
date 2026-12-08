"""Sentinel patterns that resolve readout crosstalk per coupling (review request).

With the four colouring sentinels a qubit's neighbours are always all in 1 or all in 0, so the
neighbourhood effect cannot be split between couplings. Add, for each colour class c of a
distance-2 colouring (a proper colouring of the square of the coupling graph), two patterns:
U_c = all ones except class c set to 0, and D_c = all zeros except class c set to 1. Because the
neighbours of any qubit have pairwise different distance-2 colours, U_c (against all ones)
flips exactly one neighbour u of a qubit q prepared in 1, and D_c (against all zeros) exactly one
neighbour of a qubit prepared in 0, with every other neighbour unchanged. So every directed
coupling (q <- u) is identified for both prepared bits with 4 + 2k circuits, k = chi(G^2).

The script checks identifiability exhaustively and reports k for lattices and devices.

    python scripts/coupling_resolved_sentinels.py --out results/coupling_resolved
"""
import argparse, sys
from pathlib import Path
import networkx as nx, numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.sentinels import coloring_sentinels  # noqa: E402

def resolved_patterns(n, edges):
    G = nx.Graph(); G.add_nodes_from(range(n)); G.add_edges_from(edges)
    col = nx.coloring.greedy_color(nx.power(G, 2), strategy="DSATUR"); k = max(col.values()) + 1
    base = coloring_sentinels(n, edges)
    extra = []
    for c in range(k):
        cls = np.array([col[v] == c for v in range(n)])
        extra.append(np.where(cls, 0, 1)); extra.append(np.where(cls, 1, 0))
    return np.vstack([base, np.array(extra)]), k, G

def identified(P, G):
    for q in G.nodes:
        nb = list(G.neighbors(q))
        for u in nb:
            for b in (0, 1):
                ok = False
                for i in range(len(P)):
                    for j in range(len(P)):
                        if P[i, q] == b and P[j, q] == b and P[i, u] != P[j, u] and all(P[i, w] == P[j, w] for w in nb if w != u):
                            ok = True; break
                    if ok: break
                if not ok: return False
    return True

ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); a = ap.parse_args()
graphs = []
for r, c in [(2, 3), (4, 4), (6, 9), (10, 10), (20, 20)]:
    g = nx.grid_2d_graph(r, c); g = nx.convert_node_labels_to_integers(g); graphs.append((f"square {r}x{c}", g.number_of_nodes(), list(g.edges())))
try:
    from qiskit.transpiler import CouplingMap
    for d in (3, 5, 7):
        cm = CouplingMap.from_heavy_hex(d); e = sorted({tuple(sorted(x)) for x in cm.get_edges()}); graphs.append((f"heavy-hex d={d}", cm.size(), e))
except Exception as ex:
    print("no heavy-hex:", ex)
try:
    from iqm.qiskit_iqm import IQMFakeGarnet
    b = IQMFakeGarnet(); e = sorted({tuple(sorted(x)) for x in b.coupling_map.get_edges()}); graphs.append(("IQM Garnet", b.num_qubits, e))
except Exception as ex:
    print("no Garnet:", ex)
rows = []
for name, n, e in graphs:
    P, k, G = resolved_patterns(n, e)
    rows.append({"graph": name, "qubits": n, "max_degree": max(dict(G.degree()).values()), "chi_G2": k,
                 "circuits": len(P), "identified": identified(P, G) if n <= 120 else "not checked"})
r = pd.DataFrame(rows); Path(a.out).mkdir(parents=True, exist_ok=True); r.to_csv(Path(a.out) / "resolved.csv", index=False); print(r.to_string(index=False))
# shots needed per pattern to resolve a coupling effect x at z standard errors
for x in (0.01, 0.02, 0.04):
    for p in (0.02, 0.05):
        print(f"x={x} p={p}: shots per pattern for 3 s.e. = {int(np.ceil(9 * 2 * p * (1 - p) / x**2))}")
