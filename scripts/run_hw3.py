"""Acquire an E15 session (docs/PLAN_HW3.md): same workflow as run_hardware.py.

    python scripts/run_hw3.py --config configs/e15_s01.json --target iqm --mode plan
    python scripts/run_hw3.py --config configs/e15_s01.json --target iqm --mode submit  --out runs/garnet_e15_s01
    python scripts/run_hw3.py --config configs/e15_s01.json --target iqm --mode status  --out runs/garnet_e15_s01
    python scripts/run_hw3.py --config configs/e15_s01.json --target iqm --mode collect --out runs/garnet_e15_s01

Reuses the frozen run_hardware.py functions unchanged and only swaps in the design of
scripts/hw3_design.py and its sealed record (which adds the hidden spectator qubit).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import run_hardware as rh  # noqa: E402
import sentinel_rem.acquisition as acq  # noqa: E402
from hw3_design import Design3, sealed_record3  # noqa: E402
from sentinel_rem.circuits import logical_edges, pick_layout  # noqa: E402


def build_design3(cfg, adapter):
    hw, dz = cfg["hardware"], cfg["design"]
    layout = hw.get("layout")
    cpl = adapter.coupling_edges()
    if not layout:
        layout = pick_layout(cpl, dz["n"], start=hw.get("start_qubit"), avoid=hw.get("avoid_qubits", []))
    adapter.layout = list(layout)
    return Design3(edges=logical_edges(layout, cpl), layout=list(layout), **dz).build()


rh.build_design = build_design3
rh.sealed_record = sealed_record3
acq.sealed_record = sealed_record3

if __name__ == "__main__":
    cfg = json.loads(Path(sys.argv[sys.argv.index("--config") + 1]).read_text())
    if cfg.get("programme") != "hw3":
        sys.exit("This config is not an E15 config.")
    rh.main()
