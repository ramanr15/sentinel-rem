"""Submit a session only after an automatic check, right before submission, that its block is
usable under the live calibration set (and, for second-period sessions, that the set is new).

    python scripts/run_guarded.py --config configs/p2_m01r.json --target iqm --mode submit --out runs/emerald_p2_m01r

Every other mode (plan, status, collect) passes straight through. For submit, the guard:
  1. reads the live provider calibration set;
  2. ranks the day's blocks with scripts/pick_layout.py (never with --save) and finds the
     session's block: it must be a candidate with readout_err_mean <= 0.04;
  3. for p2 sessions, requires the calibration set to differ from the earlier period's;
  4. writes <out>/submission_check.json with the time, set, block and verdict;
  5. only if every check passes, runs the right acquisition script (run_hardware.py,
     run_hw2.py or run_hw3.py, chosen by the config's "programme") with the same arguments.
If a check fails, nothing is submitted and no credits are spent.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EARLIER = {"garnet": "71340e4b", "emerald": "b578d9a8"}

args = sys.argv[1:]
cfg_path = Path(args[args.index("--config") + 1])
cfg = json.loads(cfg_path.read_text())
script = {"hw2": "run_hw2.py", "hw3": "run_hw3.py"}.get(cfg.get("programme"), "run_hardware.py")
mode = args[args.index("--mode") + 1] if "--mode" in args else ""


def run_target():
    sys.exit(subprocess.run([sys.executable, str(ROOT / "scripts" / script), *args], cwd=ROOT).returncode)


if mode != "submit" or "--target" not in args or args[args.index("--target") + 1] != "iqm":
    run_target()

if not os.environ.get("IQM_TOKEN"):
    sys.exit("Set IQM_TOKEN first (in this cmd window only).")
out = Path(args[args.index("--out") + 1])
dev = cfg["hardware"]["quantum_computer"]
layout = cfg["hardware"]["layout"]
sys.path.insert(0, str(ROOT / "scripts"))
from check_hw2_day import current_calibration_set  # noqa: E402

cal = current_calibration_set(dev)
r = subprocess.run([sys.executable, str(ROOT / "scripts" / "pick_layout.py"), "--config", str(cfg_path),
                    "--target", "iqm", "--allow-missing-cz", "--top", "200"], cwd=ROOT, capture_output=True, text=True)
if r.returncode != 0:
    print(r.stdout[-2000:], r.stderr[-2000:])
    sys.exit("Block ranking failed; nothing submitted. Paste this output to Claude.")
ranking = json.loads((ROOT / "runs" / "layout_choice.json").read_text())
cand = {tuple(sorted(x["layout"])): x for x in ranking}
x = cand.get(tuple(sorted(layout)))
err = None if x is None else x.get("readout_err_mean")
usable = x is not None and err is not None and err <= 0.04
is_p2 = cfg_path.stem.startswith("p2_")
new_set = not cal.startswith(EARLIER[dev])
ok = usable and (new_set or not is_p2) and not cal.startswith("unknown")
rec = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "config": cfg_path.name, "device": dev, "calibration_set": cal,
       "layout": layout, "candidate": x is not None, "readout_err_mean": err, "block_usable": usable,
       "second_period_session": is_p2, "calibration_set_new": new_set, "submitted": ok}
out.mkdir(parents=True, exist_ok=True)
(out / "submission_check.json").write_text(json.dumps(rec, indent=1) + "\n")
print(json.dumps(rec, indent=1))
if not ok:
    reason = ("block not usable" if not usable else "calibration set is the earlier one" if is_p2 and not new_set
              else "calibration set unknown")
    sys.exit(f"NOT SUBMITTED: {reason}. No credits spent. Paste this output to Claude.")
print("Checks passed; submitting.")
run_target()
