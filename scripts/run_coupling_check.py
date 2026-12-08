"""Hardware test of Proposition 5: do the coupling-resolved sentinels identify which coupling
carries a readout effect? (Not part of the frozen plan; exploratory.)

Two conditions on one six-qubit block, both with the 4 + 2k coupling-resolved patterns:
  base    every pattern as it is, m shots each;
  inject  a controlled correlated change on one hidden directed coupling (q <- u): in a
          fraction eps of each pattern's shots a CX with control u and target q is applied just
          before readout, so q's reading flips exactly when u is in 1. That is a known
          state-dependent readout effect x(q <- u) = eps on one coupling and none elsewhere.
The hidden coupling is drawn from the seed and stored only as a hash until `analyze`.

Analysis: for every directed coupling and prepared bit, the contrast that Proposition 5 isolates,
with its standard error, in both conditions; the change between conditions should be about eps
on the hidden coupling and zero elsewhere. The four-sentinel aggregate estimate is shown
alongside: it cannot say which neighbour of q is responsible.

    set IQM_TOKEN=...
    python scripts/run_coupling_check.py --layout 5,10,15,6,11,16 --target iqm --mode submit --out runs/garnet_coupling1
    python scripts/run_coupling_check.py --target iqm --mode collect --out runs/garnet_coupling1
    python scripts/run_coupling_check.py --mode analyze --out runs/garnet_coupling1
A dry run without credits:
    python scripts/run_coupling_check.py --layout 5,10,15,6,11,16 --target fake-garnet --mode run --out runs/dry_coupling
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import networkx as nx
import numpy as np
from qiskit import QuantumCircuit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.circuits import logical_edges  # noqa: E402
from sentinel_rem.sentinels import coloring_sentinels  # noqa: E402


def adapter_for(target, layout):
    if target == "iqm":
        from sentinel_rem.backends import IQMAdapter
        return IQMAdapter(layout, quantum_computer="garnet", url="https://resonance.meetiqm.com")
    from sentinel_rem.backends import FakeIQMAdapter
    return FakeIQMAdapter(layout, which="garnet")


def patterns(n, edges):
    G = nx.Graph(); G.add_nodes_from(range(n)); G.add_edges_from(edges)
    col = nx.coloring.greedy_color(nx.power(G, 2), strategy="DSATUR"); k = max(col.values()) + 1
    rows = [list(map(int, r)) for r in coloring_sentinels(n, edges)]
    for c in range(k):
        cls = [col[v] == c for v in range(n)]
        rows.append([0 if x else 1 for x in cls]); rows.append([1 if x else 0 for x in cls])
    uniq = []
    for r in rows:
        if r not in uniq:
            uniq.append(r)
    return uniq, G


def circuit(bits, cx=None, name="p"):
    n = len(bits); qc = QuantumCircuit(n, n, name=name)
    for q in range(n):
        if bits[q]:
            qc.x(q)
    qc.barrier()
    if cx is not None:
        qc.cx(cx[0], cx[1])          # control u, target q
        qc.barrier()
    qc.measure(range(n), range(n))
    return qc


def flips(counts, q, b):
    k = m = 0
    for s, v in counts.items():
        m += v; k += v * (int(s[-1 - q]) != b)
    return k, m


def contrasts(P, G, counts):
    """x(q <- u, b) from the pattern pair that Proposition 5 provides."""
    out = []
    for q in G.nodes:
        nb = list(G.neighbors(q))
        for u in nb:
            for b in (0, 1):
                pair = None
                for i in range(len(P)):
                    for j in range(len(P)):
                        if P[i][q] == b and P[j][q] == b and P[i][u] == 1 and P[j][u] == 0 and all(P[i][w] == P[j][w] for w in nb if w != u):
                            pair = (i, j); break
                    if pair: break
                k1, m1 = flips(counts[f"p{pair[0]}"], q, b); k0, m0 = flips(counts[f"p{pair[1]}"], q, b)
                p1, p0 = k1 / m1, k0 / m0
                out.append({"q": q, "u": u, "bit": b, "x": p1 - p0, "se": float(np.sqrt(p1 * (1 - p1) / m1 + p0 * (1 - p0) / m0))})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--layout", default=None)
    ap.add_argument("--target", choices=["iqm", "fake-garnet"], default="fake-garnet")
    ap.add_argument("--mode", choices=["run", "submit", "collect", "analyze"], required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--shots", type=int, default=800)
    ap.add_argument("--eps", type=float, default=0.1)
    ap.add_argument("--seed", type=int, default=None,
                    help="seed for the hidden coupling; by default a fresh random seed that is written only to hidden.json")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)

    if a.mode in ("run", "submit"):
        layout = [int(x) for x in a.layout.split(",")]
        ad = adapter_for(a.target, layout)
        edges = logical_edges(layout, ad.coupling_edges())
        P, G = patterns(len(layout), edges)
        if a.seed is None:
            import secrets
            a.seed = secrets.randbits(32)
        rng = np.random.default_rng(a.seed)
        e = edges[int(rng.integers(len(edges)))]
        q, u = (e[0], e[1]) if rng.random() < 0.5 else (e[1], e[0])
        sealed = json.dumps({"q": int(q), "u": int(u), "seed": a.seed})
        (out / "design.json").write_text(json.dumps({"layout": layout, "edges": edges, "patterns": P, "shots": a.shots,
                                                     "eps": a.eps,
                                                     "hidden_sha256": hashlib.sha256(sealed.encode()).hexdigest()}, indent=1))
        (out / "hidden.json").write_text(sealed)
        n_inj = int(round(a.eps * a.shots))
        jobs = [(f"base|p{i}", circuit(r), a.shots) for i, r in enumerate(P)]
        jobs += [(f"inj|p{i}|plain", circuit(r), a.shots - n_inj) for i, r in enumerate(P)]
        jobs += [(f"inj|p{i}|cx", circuit(r, cx=(u, q)), n_inj) for i, r in enumerate(P)]
        if a.mode == "run":
            counts, meta = ad.run(jobs, 0)
            (out / "counts.json").write_text(json.dumps(counts)); (out / "meta.json").write_text(json.dumps(meta, default=str))
        else:
            entries = ad.submit(jobs, 0)
            (out / "jobs.json").write_text(json.dumps(entries, indent=1))
            print("submitted", [e_["job_id"] for e_ in entries])
        print(f"{len(P)} patterns, {sum(s for _, _, s in jobs)} shots; hidden coupling sealed")
        if a.mode == "submit":
            return

    if a.mode == "collect":
        d = json.loads((out / "design.json").read_text())
        ad = adapter_for(a.target, d["layout"])
        counts = {}
        for e_ in json.loads((out / "jobs.json").read_text()):
            st, c, meta = ad.fetch(e_)
            if c is None:
                print("not done yet:", e_["job_id"], st); return
            counts.update(c)
        (out / "counts.json").write_text(json.dumps(counts)); print("collected", len(counts), "circuits")
        return

    # analyze
    d = json.loads((out / "design.json").read_text()); counts = json.loads((out / "counts.json").read_text())
    hid = json.loads((out / "hidden.json").read_text())
    assert hashlib.sha256((out / "hidden.json").read_text().encode()).hexdigest() == d["hidden_sha256"]
    P = d["patterns"]; G = nx.Graph(); G.add_nodes_from(range(len(d["layout"]))); G.add_edges_from([tuple(e) for e in d["edges"]])
    base = {k.split("|")[1]: v for k, v in counts.items() if k.startswith("base|")}
    inj = {}
    for k, v in counts.items():
        if k.startswith("inj|"):
            lab = k.split("|")[1]
            acc = inj.setdefault(lab, {})
            for s, c in v.items():
                acc[s] = acc.get(s, 0) + c
    xb = contrasts(P, G, base); xi = contrasts(P, G, inj)
    qb = lambda i: f"QB{d['layout'][i] + 1}"
    rows = []
    for b_, i_ in zip(xb, xi):
        dx = i_["x"] - b_["x"]; se = float(np.hypot(i_["se"], b_["se"]))
        rows.append({"coupling": f"{qb(b_['q'])}<-{qb(b_['u'])}", "bit": b_["bit"], "x_base": round(b_["x"], 4), "se_base": round(b_["se"], 4),
                     "x_inject": round(i_["x"], 4), "change": round(dx, 4), "z_change": round(dx / se, 1),
                     "hidden": b_["q"] == hid["q"] and b_["u"] == hid["u"]})
    rows.sort(key=lambda r: -abs(r["z_change"]))
    (out / "analysis.json").write_text(json.dumps(rows, indent=1))
    print(f"hidden coupling: {qb(hid['q'])}<-{qb(hid['u'])}, injected effect {d['eps']}")
    for r in rows[:8]:
        print(r)
    top = [r for r in rows[:2]]
    print("identified:", all(r["hidden"] for r in top))


if __name__ == "__main__":
    main()
