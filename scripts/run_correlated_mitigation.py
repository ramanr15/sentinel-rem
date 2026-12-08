"""Mitigation under a controlled correlated readout change (review request; exploratory, not
part of the frozen plan).

On one six-qubit block, in each of R rounds, a hidden directed coupling (q <- u) gets a known
state-dependent readout change: in a fraction eps of every circuit's shots a CX with control u
and target q is applied just before measurement, so q's bit is XORed with u's bit. Because it
acts right before a computational-basis measurement, this is exactly a correlated readout
error of size eps on that coupling, in both directions of q's channel. Each round runs the
coupling-resolved sentinel patterns (Proposition 5) as calibration and two product probes and
one Bell-pair circuit as targets, all under the change. Each round draws a fresh hidden
coupling from an unseen random seed, stored only as a hash until `analyze`.

All models use the same calibration counts (matched budget) and the paper's block-inversion
estimator; for an observable on S, any qubit paired with a member of S is added to the
marginal before inversion:
  unmitigated   no correction
  local         one 2x2 block per qubit
  pair_fixed    4x4 blocks on the fixed matching used in the hardware sessions
  pair_selected 4x4 blocks on couplings the coupling-resolved contrasts flag
                (x - 2 se > 0.02 for either prepared bit), strongest first, as a matching
  pair_oracle   4x4 block on the hidden coupling (known only to the analysis)
Errors are absolute errors of <Z_S> against the exact ideal, for observables that touch the
hidden pair and for the others, product probes and Bell pairs separately.

    set IQM_TOKEN=...
    python scripts/run_correlated_mitigation.py --layout 5,10,15,6,11,16 --target iqm --mode submit --out runs/garnet_corrmit1
    python scripts/run_correlated_mitigation.py --target iqm --mode collect --out runs/garnet_corrmit1
    python scripts/run_correlated_mitigation.py --mode analyze --out runs/garnet_corrmit1
A dry run without credits:
    python scripts/run_correlated_mitigation.py --layout 5,10,15,6,11,16 --target fake-garnet --mode run --out runs/dry_corrmit
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import secrets
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from qiskit import QuantumCircuit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from sentinel_rem.circuits import bell_ideal, logical_edges, product_ideal  # noqa: E402
from run_coupling_check import adapter_for, contrasts, patterns  # noqa: E402


def finish(qc, n, cx):
    qc.barrier()
    if cx is not None:
        qc.cx(cx[0], cx[1])
        qc.barrier()
    qc.measure(range(n), range(n))
    return qc


def pattern_circ(bits, cx):
    n = len(bits); qc = QuantumCircuit(n, n)
    for q in range(n):
        if bits[q]:
            qc.x(q)
    return finish(qc, n, cx)


def product_circ(thetas, cx):
    n = len(thetas); qc = QuantumCircuit(n, n)
    for q, th in enumerate(thetas):
        qc.ry(float(th), q)
    return finish(qc, n, cx)


def bell_circ(n, pairs, cx):
    qc = QuantumCircuit(n, n)
    for i, j in pairs:
        qc.h(i); qc.cx(i, j)
    return finish(qc, n, cx)


def bits_of(key, n):
    return [int(key[-1 - q]) for q in range(n)]


def marginal(counts, Q, n):
    v = np.zeros(2 ** len(Q))
    for k, c in counts.items():
        b = bits_of(k, n); idx = 0
        for q in Q:
            idx = idx * 2 + b[q]
        v[idx] += c
    return v


def blocks_from_patterns(P, pcounts, n, pairs):
    """Column-stochastic blocks A[observed, prepared] from the pattern counts."""
    single = {}
    for q in range(n):
        A = np.zeros((2, 2))
        for i, r in enumerate(P):
            A[:, r[q]] += marginal(pcounts[i], [q], n)
        single[q] = A / A.sum(0, keepdims=True)
    pair = {}
    for a, b in pairs:
        A = np.zeros((4, 4))
        for i, r in enumerate(P):
            A[:, 2 * r[a] + r[b]] += marginal(pcounts[i], [a, b], n)
        if (A.sum(0) == 0).any():
            raise ValueError(f"pair {a},{b} not prepared in all four states")
        pair[(a, b)] = A / A.sum(0, keepdims=True)
    return single, pair


def estimate(tcounts, S, n, single, pair, pairs):
    Q = list(S)
    for a, b in pairs:
        if a in Q and b not in Q:
            Q.append(b)
        if b in Q and a not in Q:
            Q.append(a)
    # order Q so each pair is adjacent, pairs first
    groups, used = [], set()
    for a, b in pairs:
        if a in Q and b in Q:
            groups.append((a, b)); used |= {a, b}
    groups += [(q,) for q in Q if q not in used]
    order = [q for g in groups for q in g]
    A = np.array([[1.0]])
    for g in groups:
        A = np.kron(A, pair[g] if len(g) == 2 else single[g[0]])
    v = marginal(tcounts, order, n); v = v / v.sum()
    if A.shape == (1, 1):
        p = v
    else:
        p = np.linalg.solve(A, v)
    sign = np.array([(-1) ** sum(((idx >> (len(order) - 1 - k)) & 1) for k, q in enumerate(order) if q in S)
                     for idx in range(2 ** len(order))])
    return float(sign @ p)


def matching_from(xt, n, thr=0.02):
    score = {}
    for d in xt:
        if d["x"] - 2 * d["se"] > thr:
            e = tuple(sorted((d["q"], d["u"])))
            score[e] = max(score.get(e, 0.0), d["x"] / d["se"])
    used, out = set(), []
    for e, _ in sorted(score.items(), key=lambda kv: -kv[1]):
        if e[0] not in used and e[1] not in used:
            out.append(e); used |= set(e)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--layout", default=None)
    ap.add_argument("--target", choices=["iqm", "fake-garnet"], default="fake-garnet")
    ap.add_argument("--mode", choices=["run", "submit", "collect", "analyze"], required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--pattern-shots", type=int, default=600)
    ap.add_argument("--target-shots", type=int, default=1500)
    ap.add_argument("--eps", type=float, default=0.1)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)

    if a.mode in ("run", "submit"):
        layout = [int(x) for x in a.layout.split(",")]
        ad = adapter_for(a.target, layout); n = len(layout)
        edges = logical_edges(layout, ad.coupling_edges())
        P, G = patterns(n, edges)
        fixed = [(0, 1), (2, 5), (3, 4)] if n == 6 else []
        fixed = [p for p in fixed if tuple(sorted(p)) in edges]
        seed = secrets.randbits(32); rng = np.random.default_rng(seed)
        thetas = rng.uniform(0.8, 2.3, (2, n)).tolist()
        hidden = []
        for _ in range(a.rounds):
            e = edges[int(rng.integers(len(edges)))]
            hidden.append([int(e[0]), int(e[1])] if rng.random() < 0.5 else [int(e[1]), int(e[0])])
        sealed = json.dumps({"hidden_q_u": hidden, "seed": seed})
        (out / "hidden.json").write_text(sealed)
        (out / "design.json").write_text(json.dumps({"layout": layout, "edges": edges, "patterns": P, "fixed_pairs": fixed,
                                                     "bell_pairs": fixed, "thetas": thetas, "eps": a.eps, "rounds": a.rounds,
                                                     "pattern_shots": a.pattern_shots, "target_shots": a.target_shots,
                                                     "hidden_sha256": hashlib.sha256(sealed.encode()).hexdigest()}, indent=1))
        jobs = []
        for r, (q, u) in enumerate(hidden):
            for lab, mk, shots in ([(f"p{i}", (lambda cx, b=b: pattern_circ(b, cx)), a.pattern_shots) for i, b in enumerate(P)]
                                   + [(f"prod{j}", (lambda cx, t=t: product_circ(t, cx)), a.target_shots) for j, t in enumerate(thetas)]
                                   + [("bell", (lambda cx: bell_circ(n, fixed, cx)), a.target_shots)]):
                k = int(round(a.eps * shots))
                jobs.append((f"r{r}|{lab}|plain", mk(None), shots - k))
                jobs.append((f"r{r}|{lab}|cx", mk((u, q)), k))
        if a.mode == "run":
            counts, meta = ad.run(jobs, 0)
            (out / "counts.json").write_text(json.dumps(counts))
        else:
            entries = ad.submit(jobs, 0)
            (out / "jobs.json").write_text(json.dumps(entries, indent=1))
            print("submitted", [e_["job_id"] for e_ in entries])
        print(f"{a.rounds} rounds, {len(jobs)} circuits, {sum(s for _, _, s in jobs)} shots; hidden couplings sealed")
        if a.mode == "submit":
            return

    if a.mode == "collect":
        d = json.loads((out / "design.json").read_text()); ad = adapter_for(a.target, d["layout"]); counts = {}
        for e_ in json.loads((out / "jobs.json").read_text()):
            st, c, _ = ad.fetch(e_)
            if c is None:
                print("not done yet:", e_["job_id"], st); return
            counts.update(c)
        (out / "counts.json").write_text(json.dumps(counts)); print("collected", len(counts), "circuits"); return

    d = json.loads((out / "design.json").read_text()); counts = json.loads((out / "counts.json").read_text())
    raw = (out / "hidden.json").read_text(); assert hashlib.sha256(raw.encode()).hexdigest() == d["hidden_sha256"]
    hidden = json.loads(raw)["hidden_q_u"]; n = len(d["layout"]); P = d["patterns"]
    import networkx as nx
    G = nx.Graph(); G.add_nodes_from(range(n)); G.add_edges_from([tuple(e) for e in d["edges"]])
    qb = lambda i: f"QB{d['layout'][i] + 1}"
    def merged(r, lab):
        acc = {}
        for part in ("plain", "cx"):
            for k, v in counts.get(f"r{r}|{lab}|{part}", {}).items():
                acc[k] = acc.get(k, 0) + v
        return acc
    singles = [(q,) for q in range(n)]; pairsS = [tuple(sorted(e)) for e in d["edges"]]
    rows, picks = [], []
    for r, (hq, hu) in enumerate(hidden):
        pc = [merged(r, f"p{i}") for i in range(len(P))]
        xt = contrasts(P, G, {f"p{i}": pc[i] for i in range(len(P))})
        selected = matching_from(xt, n)
        oracle = [tuple(sorted((hq, hu)))]
        picks.append({"round": r, "hidden": f"{qb(hq)}<-{qb(hu)}", "selected": [f"{qb(a_)}-{qb(b_)}" for a_, b_ in selected],
                      "hidden_in_selected": oracle[0] in selected})
        models = {"local": [], "pair_fixed": [tuple(sorted(p)) for p in d["fixed_pairs"]], "pair_selected": selected, "pair_oracle": oracle}
        blocks = {m: blocks_from_patterns(P, pc, n, prs) for m, prs in models.items()}
        for kind, labs in (("product", [f"prod{j}" for j in range(len(d["thetas"]))]), ("bell", ["bell"])):
            for lab in labs:
                tc = merged(r, lab)
                for S in singles + pairsS:
                    ideal = product_ideal(d["thetas"][int(lab[-1])], S) if kind == "product" else bell_ideal(n, d["bell_pairs"], S)
                    rec = {"round": r, "kind": kind, "S": str(S), "touches_hidden": hq in S}
                    v = marginal(tc, list(S), n); v = v / v.sum()
                    sign = np.array([(-1) ** bin(i).count("1") for i in range(2 ** len(S))])
                    rec["unmitigated"] = abs(float(sign @ v) - ideal)
                    for m, prs in models.items():
                        single, pair = blocks[m]
                        rec[m] = abs(estimate(tc, S, n, single, pair, prs) - ideal)
                    rows.append(rec)
    df = pd.DataFrame(rows); df.to_csv(out / "errors.csv", index=False)
    (out / "selection.json").write_text(json.dumps(picks, indent=1))
    cols = ["unmitigated", "local", "pair_fixed", "pair_selected", "pair_oracle"]
    summ = df.groupby(["kind", "touches_hidden"])[cols].mean().round(4)
    summ["n"] = df.groupby(["kind", "touches_hidden"]).size()
    print(json.dumps(picks, indent=1)); print(summ.to_string())
    (out / "summary.csv").write_text(summ.to_csv())


if __name__ == "__main__":
    main()
