"""Acquire an E8 or E9 session (docs/PLAN_HW2.md): same workflow as run_hardware.py.

    python scripts/run_hw2.py --config configs/e8_s01.json --target iqm --mode plan
    python scripts/run_hw2.py --config configs/e8_s01.json --target iqm --mode submit  --out runs/garnet_e8_s01
    python scripts/run_hw2.py --config configs/e8_s01.json --target iqm --mode status  --out runs/garnet_e8_s01
    python scripts/run_hw2.py --config configs/e8_s01.json --target iqm --mode collect --out runs/garnet_e8_s01

Dry run on IQM's fake Garnet:

    python scripts/run_hw2.py --config configs/e8_s02.json --target fake-garnet --mode run --out runs/dry_e8

It reuses the frozen run_hardware.py functions unchanged (packing, submission, collection)
and only swaps in the extended design of scripts/hw2_design.py. The new-period replication
sessions (p2_*) do not use this script: they run on the frozen run_hardware.py itself.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import run_hardware as rh  # noqa: E402
from hw2_design import Design2  # noqa: E402
from sentinel_rem.circuits import logical_edges, pick_layout  # noqa: E402


def build_design2(cfg, adapter):
    hw, dz = cfg["hardware"], cfg["design"]
    layout = hw.get("layout")
    cpl = adapter.coupling_edges()
    if not layout:
        layout = pick_layout(cpl, dz["n"], start=hw.get("start_qubit"), avoid=hw.get("avoid_qubits", []))
    adapter.layout = list(layout)
    return Design2(edges=logical_edges(layout, cpl), layout=list(layout), **dz).build()


rh.build_design = build_design2   # every frozen function below now builds the extended design
import sentinel_rem.acquisition as acq  # noqa: E402
from hw2_design import sealed_record2  # noqa: E402
rh.sealed_record = sealed_record2       # adds the hidden coupling of E12 to injection_sealed.json
acq.sealed_record = sealed_record2

if __name__ == "__main__":
    cfg = json.loads(Path(sys.argv[sys.argv.index("--config") + 1]).read_text())
    if cfg.get("programme") != "hw2":
        sys.exit("This config is not an E8/E9 config; use scripts/run_hardware.py for it.")
    rh.main()
