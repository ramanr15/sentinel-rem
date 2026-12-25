"""R1-short: one 16-task session on Rigetti Cepheus-1-108Q (docs/PLAN_R1_SHORT.md).

    python scripts/run_r1_short.py dry                                          # simulated, free
    python scripts/run_r1_short.py select  --topology configs/r1_topology.json  # free, once
    python scripts/run_r1_short.py session --topology configs/r1_topology.json  # 16 credits

Keys, resuming and storage are those of scripts/run_rigetti.py. After the first task the script
stops and asks you to compare the balance on the website, so a wrong price costs one task only.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import run_rigetti as rr  # noqa: E402
from sentinel_rem.rigetti import choose_blocks, grid_device, session_blocks, session_tasks, write_block_runs  # noqa: E402

NAME = "rigetti_r1_short"
LAY = ROOT / "configs" / "r1_short_layout.json"


def config():
    return json.loads((ROOT / "configs" / "r1_short.json").read_text())


def select(edges, readout, r):
    if not readout["gate1_passed"]:
        sys.exit("Gate 1 did not pass; no layout is chosen.")
    err = {q: (a + b) / 2 for q, a, b in zip(readout["qubits"], readout["e01"], readout["e10"])}
    s = choose_blocks(edges, err, per_session=r["blocks_per_session"], sessions=1)
    if s is None or len(s[0]) < r["min_change"] + r["min_sham"]:
        sys.exit("Too few usable blocks; no layout is written.")
    d = {"blocks": s[0], "mean_error": [float(np.mean([err[q] for q in b])) for b in s[0]]}
    print(len(s[0]), "blocks:", json.dumps(d))
    return d


def build(cfg, edges, blocks):
    ds = session_blocks(cfg, edges, blocks)
    for d in ds:                                   # two batches: the change, if any, is at batch 2
        d.inject["change_batch"] = cfg["design"]["inject"]["change_batch"]
    return ds, session_tasks(ds, cfg["design"]["inject"]["p"])


def session(cfg, dev, edges, blocks, root, msb, simulated=False):
    ds, tasks = build(cfg, edges, blocks)
    print(f"{len(blocks)} blocks, {len(tasks)} tasks. Expected price: {len(tasks)} credits "
          f"(1 per task; largest task ${max(t[-1] for t in tasks) * cfg['rigetti']['usd_per_shot'] + cfg['rigetti']['usd_per_task']:.2f} "
          "at the listed prices).")
    phys = [q for b in blocks for q in b]
    raw = root / f"{NAME}_raw"
    if not simulated:
        if input("Is your balance at least 16 credits? Type yes to send the FIRST task only: ").strip().lower() != "yes":
            sys.exit("Nothing submitted.")
        rr.execute(tasks[:1], phys, dev, raw, msb)
        if input("Refresh the website. Did the first task cost exactly 1 credit? Type yes to send the other 15: ").strip().lower() != "yes":
            sys.exit("Stopped after one task. Tell Claude the balance before and after.")
    c, st = rr.execute(tasks, phys, dev, raw, msb)
    dirs = write_block_runs(root, NAME, ds, tasks, c, st,
                            {"backend": "simulated" if simulated else cfg["rigetti"]["backend"]})
    print(f"{NAME} complete: {len(dirs)} block folders written, {(st[-1][1] - st[0][0]) / 60:.0f} min.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["dry", "select", "session"])
    ap.add_argument("--topology")
    a = ap.parse_args()
    cfg = config()
    if a.cmd == "dry":
        import tempfile
        root = Path(tempfile.mkdtemp(prefix="r1short_dry_"))
        g = grid_device(3)
        ro = {"gate1_passed": True, "qubits": sorted(g.e01), "e01": [g.e01[q] for q in sorted(g.e01)],
              "e10": [g.e10[q] for q in sorted(g.e01)]}
        session(cfg, rr.Simulated(g), g.edges, select(g.edges, ro, cfg["rigetti"])["blocks"], root, True, True)
        print("dry run written to", root)
        return
    if not a.topology:
        sys.exit("--topology is needed")
    edges = [tuple(map(int, e)) for e in json.loads(Path(a.topology).read_text())]
    if a.cmd == "select":
        if LAY.exists():
            sys.exit("configs/r1_short_layout.json already exists; the layout is chosen once.")
        ro = json.loads((ROOT / "runs" / "rigetti_pilot1" / "readout.json").read_text())
        LAY.write_text(json.dumps(select(edges, ro, cfg["rigetti"]), indent=1))
        return
    ck = json.loads((ROOT / "runs" / "rigetti_pilot2" / "checks.json").read_text())
    if not (ck["gate2_passed"] and ck["gate3_passed"]):
        sys.exit("A gate did not pass; the session is not submitted.")
    session(cfg, rr.OpenQuantum(cfg["rigetti"]["backend"]), edges, json.loads(LAY.read_text())["blocks"],
            ROOT / "runs", rr.bit_order())


if __name__ == "__main__":
    main()
