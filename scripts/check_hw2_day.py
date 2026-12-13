"""Before a hardware day of docs/PLAN_HW2.md: are the fixed blocks usable, and which calibration set is live?

Costs no credits. Needs IQM_TOKEN.

    python scripts/check_hw2_day.py --device garnet
    python scripts/check_hw2_day.py --device emerald

It prints the provider's current default calibration set and compares it with the one the
earlier sessions ran under (Garnet 71340e4b..., Emerald b578d9a8...). It then fetches the
day's block ranking (scripts/pick_layout.py, never with --save) and checks that each fixed
block of the plan is still a candidate, with its mean readout error.

Decision rules (docs/PLAN_HW2.md):
  * a second-period session (p2_*) may be submitted only if the calibration set differs from
    the earlier one;
  * any session may be submitted only if its block is a candidate with readout_err_mean <= 0.04.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EARLIER = {"garnet": "71340e4b", "emerald": "b578d9a8"}
BLOCKS = {"garnet": {"E (e8, e9, p2_g01-g04)": "p2_g01"},
          "emerald": {"A (p2_m01)": "p2_m01", "B (p2_m02)": "p2_m02", "C (p2_m03)": "p2_m03", "D (p2_m04)": "p2_m04"}}


def current_calibration_set(device):
    from iqm.qiskit_iqm import IQMProvider
    prov = IQMProvider("https://resonance.meetiqm.com", quantum_computer=device)
    be = prov.get_backend()
    client = getattr(be, "client", None) or getattr(be, "_client", None)
    try:
        return str(client.get_dynamic_quantum_architecture().calibration_set_id)
    except Exception as e:  # older or newer client versions
        return f"unknown ({type(e).__name__})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", choices=["garnet", "emerald"], required=True)
    a = ap.parse_args()
    if not os.environ.get("IQM_TOKEN"):
        sys.exit("Set IQM_TOKEN first (in this cmd window only).")
    cal = current_calibration_set(a.device)
    same = cal.startswith(EARLIER[a.device])
    print(f"\nCurrent calibration set on {a.device}: {cal}")
    print(f"Earlier sessions ran under {EARLIER[a.device]}...: "
          + ("SAME - do not submit second-period sessions today" if same else "different - OK for second-period sessions"))

    first = next(iter(BLOCKS[a.device].values()))
    cmd = [sys.executable, str(ROOT / "scripts" / "pick_layout.py"), "--config", str(ROOT / "configs" / f"{first}.json"),
           "--target", "iqm", "--allow-missing-cz", "--top", "200"]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-2000:], r.stderr[-2000:])
        sys.exit("The block ranking failed; paste this output.")
    ranking = json.loads((ROOT / "runs" / "layout_choice.json").read_text())
    cand = {tuple(sorted(x["layout"])): x for x in ranking}
    ok = True
    record = {"device": a.device, "calibration_set": cal, "same_as_earlier": same, "blocks": {}}
    print("\nFixed blocks:")
    for name, cfgname in BLOCKS[a.device].items():
        lay = json.loads((ROOT / "configs" / f"{cfgname}.json").read_text())["hardware"]["layout"]
        x = cand.get(tuple(sorted(lay)))
        err = None if x is None else x.get("readout_err_mean")
        good = x is not None and err is not None and err <= 0.04
        ok &= good
        record["blocks"][name] = {"layout": lay, "candidate": x is not None, "readout_err_mean": err, "usable": good}
        print(f"  block {name}: {lay}  candidate={x is not None}  readout_err_mean={err}  -> "
              + ("usable" if good else "NOT usable today"))
    out = ROOT / "runs" / f"hw2_day_check_{a.device}.json"
    hist = json.loads(out.read_text()) if out.exists() else []
    import time
    hist.append({"time": time.strftime("%Y-%m-%d %H:%M:%S"), **record})
    out.write_text(json.dumps(hist, indent=1))
    print(f"\nSaved to {out.relative_to(ROOT)}. Paste this whole output to Claude before submitting.")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
