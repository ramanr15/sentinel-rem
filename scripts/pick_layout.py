"""Pick the 6-qubit 2x3 block from IQM's live calibration data (pre-registered rule).

Finds every connected 2x3 block on the chip, scores it by the calibration data of
the day, prints the ranking and (with --save) writes the best block into the config.

    python scripts/pick_layout.py --config configs/iqm_free_tier.json --target iqm
    python scripts/pick_layout.py --config configs/iqm_free_tier.json --target iqm --save

Score (lower is better) = mean readout error over the 6 qubits
                        + mean single-qubit (prx) error over the 6 qubits
                        + mean CZ error over the block's 7 couplings.
Blocks with a missing metric or a qubit with T1 below half the chip median are
excluded. Keep the printed table (and a dashboard screenshot) for the paper.
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


def squares(adj):
    out = set()
    for a in adj:
        for b, d in itertools.combinations(sorted(adj[a]), 2):
            for c in adj[b] & adj[d]:
                if c != a and c not in adj[a]:
                    out.add(frozenset((a, b, c, d)))
    return out


def blocks_2x3(edges):
    adj = {}
    for a, b in edges:
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    sq = list(squares(adj))
    found = {}
    for s1, s2 in itertools.combinations(sq, 2):
        shared = s1 & s2
        if len(shared) == 2 and all(y in adj[x] for x in shared for y in shared if x != y):
            nodes = frozenset(s1 | s2)
            inner = [(a, b) for a, b in edges if a in nodes and b in nodes]
            if len({tuple(sorted(e)) for e in inner}) >= 7:
                found[nodes] = sorted({tuple(sorted(e)) for e in inner})
    return found


def order_block(nodes, adj):
    """Order the 6 qubits as two rows of three (logical 0..5), so logical edges form a grid."""
    nodes = set(nodes)
    deg = {q: len(adj[q] & nodes) for q in nodes}
    corners = [q for q in nodes if deg[q] == 2]
    mids = [q for q in nodes if deg[q] == 3]
    c0 = min(corners)
    m0 = [m for m in mids if m in adj[c0]][0]
    m1 = [m for m in mids if m != m0][0]
    c1 = [c for c in corners if c != c0 and c in adj[m0]][0]
    c2 = [c for c in corners if c in adj[c0] and c != c1 and c in adj[m1]] or \
         [c for c in corners if c in adj[c0] and c != c1]
    c2 = c2[0]
    c3 = [c for c in corners if c not in (c0, c1, c2)][0]
    return [c0, m0, c1, c2, m1, c3]


def fetch_metrics(hw):
    from iqm.qiskit_iqm import IQMProvider
    if not os.environ.get("IQM_TOKEN"):
        sys.exit("Set IQM_TOKEN first.")
    prov = IQMProvider(hw["url"], quantum_computer=hw["quantum_computer"])
    be = prov.get_backend()
    client = getattr(be, "client", None) or getattr(be, "_client", None)
    finder = client.get_calibration_quality_metrics()
    return be, finder


def impls(finder, gate):
    out = set()
    for method, node in (finder.get("metrics") or {}).items():
        if isinstance(node, dict) and gate in node and isinstance(node[gate], dict):
            out |= set(node[gate].keys())
    return sorted(out)


def first_fidelity(finder, gate, locus):
    for impl in impls(finder, gate):
        try:
            f = finder.get_gate_fidelity(gate, impl, locus)
        except Exception:
            f = None
        if f is not None:
            return float(f)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/iqm_free_tier.json")
    ap.add_argument("--target", choices=["iqm", "fake-garnet"], default="iqm")
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--exclude-block", action="append", default=[],
                    help="comma-separated qubit indices of a block already used; repeatable")
    ap.add_argument("--allow-missing-cz", action="store_true",
                    help="rank blocks whose couplings lack a reported CZ fidelity, using the median of the "
                         "reported CZ errors in their place (readout and single-qubit metrics still required)")
    ap.add_argument("--max-overlap", type=int, default=None,
                    help="skip blocks sharing more than this many qubits with any excluded block "
                         "(default: skip only identical blocks)")
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    hw = cfg["hardware"]
    if a.target == "iqm":
        be, finder = fetch_metrics(hw)
    else:
        from iqm.qiskit_iqm import IQMFakeGarnet
        be, finder = IQMFakeGarnet(), None
    edges = sorted({tuple(sorted(e)) for e in be.coupling_map.get_edges()})
    adj = {}
    for x, y in edges:
        adj.setdefault(x, set()).add(y)
        adj.setdefault(y, set()).add(x)

    def name(i):
        for attr in ("index_to_qubit_name", "qubit_index_to_name"):
            f = getattr(be, attr, None)
            if f:
                try:
                    return f(i)
                except Exception:
                    pass
        return f"QB{i + 1}"

    n_phys = be.num_qubits
    ro, prx, t1 = {}, {}, {}
    if finder is not None:
        names = [name(i) for i in range(n_phys)]
        try:
            t1n, _ = finder.get_coherence_times(names)
        except Exception:
            t1n = {}
        for i in range(n_phys):
            f = first_fidelity(finder, "measure", (names[i],))
            ro[i] = None if f is None else 1 - f
            f = first_fidelity(finder, "prx", (names[i],))
            prx[i] = None if f is None else 1 - f
            t1[i] = t1n.get(names[i])
    czerr = {}
    if finder is not None:
        for x, y in edges:
            f = first_fidelity(finder, "cz", (name(x), name(y)))
            if f is None:
                f = first_fidelity(finder, "cz", (name(y), name(x)))
            czerr[(x, y)] = None if f is None else 1 - f

    t1_vals = [v for v in t1.values() if v]
    t1_min_ok = 0.5 * float(np.median(t1_vals)) if t1_vals else 0.0
    rows, why = [], []
    excls = [{int(x) for x in e.split(",") if x.strip()} for e in a.exclude_block]
    for nodes, bedges in blocks_2x3(edges).items():
        tag = "[" + ", ".join(name(q) for q in sorted(nodes)) + "]"
        if any((set(nodes) == ex) if a.max_overlap is None else (len(set(nodes) & ex) > a.max_overlap)
               for ex in excls):
            why.append(f"{tag}: overlaps an excluded block")
            continue
        lay = order_block(nodes, adj)
        if finder is None:
            rows.append((np.nan, lay, bedges, {}))
            continue
        r = [ro.get(q) for q in lay]
        p = [prx.get(q) for q in lay]
        c = [czerr.get(e) for e in bedges]
        n_missing_cz = sum(v is None for v in c)
        if a.allow_missing_cz and n_missing_cz:
            known = [v for v in czerr.values() if v is not None]
            fill = float(np.median(known)) if known else 0.0
            c = [fill if v is None else v for v in c]
        tt = [t1.get(q) for q in lay]
        if any(v is None for v in r + p + c):
            miss = [name(q) for q, v in zip(lay, r) if v is None] + [name(q) for q, v in zip(lay, p) if v is None]
            why.append(f"{tag}: missing readout/single-qubit/CZ metrics {miss or 'CZ'}")
            continue
        if t1_vals and any((v is not None and v < t1_min_ok) for v in tt):
            low = [name(q) for q, v in zip(lay, tt) if v is not None and v < t1_min_ok]
            why.append(f"{tag}: T1 below half the device median on {low}")
            continue
        score = float(np.mean(r) + np.mean(p) + np.mean(c))
        rows.append((score, lay, bedges, {"readout_err_mean": np.mean(r), "readout_err_max": max(r),
                                          "prx_err_mean": np.mean(p), "cz_err_mean": np.mean(c),
                                          "cz_err_max": max(c), "cz_missing": n_missing_cz,
                                          "t1_min_us": (min(v for v in tt if v) * 1e6) if any(tt) else None}))
    rows.sort(key=lambda x: (np.inf if np.isnan(x[0]) else x[0]))
    if not rows:
        print("Why each 2x3 block was skipped:")
        for w in why:
            print("  " + w)
        sys.exit("No 2x3 block with complete calibration data was found.")
    print(f"{len(rows)} candidate 2x3 blocks on {getattr(be, 'name', 'backend')}")
    for k, (sc, lay, be_, info) in enumerate(rows[: a.top]):
        nm = ", ".join(name(q) for q in lay)
        extra = "  ".join(f"{kk}={vv:.4f}" if isinstance(vv, float) else f"{kk}={vv}" for kk, vv in info.items())
        print(f"{k + 1}. score={sc:.4f}  qubits=[{nm}]  layout={lay}  {extra}")
    best = rows[0][1]
    if a.save:
        cfg["hardware"]["layout"] = best
        Path(a.config).write_text(json.dumps(cfg, indent=2))
        print(f"\nSaved layout {best} ({', '.join(name(q) for q in best)}) into {a.config}")
    out = Path("runs") / "layout_choice.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps([{"score": None if np.isnan(r[0]) else r[0], "layout": r[1],
                                "names": [name(q) for q in r[1]], **{k: (float(v) if v is not None else None)
                                                                      for k, v in r[3].items()}}
                               for r in rows], indent=1))
    print(f"Full ranking saved to {out}")


if __name__ == "__main__":
    main()
