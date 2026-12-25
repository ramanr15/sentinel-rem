"""Run one session of the natural-drift programme (docs/PLAN_NATURAL.md), with every check first.

    python scripts/run_natural.py today                 # no credits: what can run now on both devices
    python scripts/run_natural.py submit  na_g01        # checks again, then submits
    python scripts/run_natural.py status  na_g01
    python scripts/run_natural.py collect na_g01        # also stores the calibration-set identifiers

A session is submitted only if (1) the freeze is intact, (2) every earlier session on the device has been
collected, (3) the live provider calibration set was used by no earlier session of the programme and is
not the set of the December references, and (4) the block is a candidate of scripts/pick_layout.py with
mean readout error at most 0.04. If a check fails nothing is submitted and no credits are spent.
No error, endpoint or comparison is computed or printed here.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from natural_common import LAST, OLD, SESSIONS, calsets, done  # noqa: E402

PY = sys.executable
DEV = {"g": "garnet", "m": "emerald"}


def live(dev, cfg):
    """(calibration set, mean readout error or None if the block is not a candidate)."""
    from check_hw2_day import current_calibration_set
    cal = current_calibration_set(dev)
    r = subprocess.run([PY, str(ROOT / "scripts/pick_layout.py"), "--config", str(cfg), "--target", "iqm", "--allow-missing-cz", "--top", "200"],
                       cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        print(r.stdout[-1500:], r.stderr[-1500:]); sys.exit("Block ranking failed; nothing submitted. Paste this to Claude.")
    lay = tuple(sorted(json.loads(cfg.read_text())["hardware"]["layout"]))
    x = {tuple(sorted(c["layout"])): c for c in json.loads((ROOT / "runs/layout_choice.json").read_text())}.get(lay)
    return cal, None if x is None else x.get("readout_err_mean")


def used_sets(dev):
    out = {c: r for r in (OLD[dev], LAST[dev]) for c in calsets(r)}
    out.update({c: r for r in SESSIONS[dev] if done(r) for c in calsets(r)})
    return out


def next_session(dev):
    return next((r for r in SESSIONS[dev] if not (ROOT / "runs" / r / "jobs.json").exists()), None)


def verdict(dev, run, cal, err):
    before = SESSIONS[dev][:SESSIONS[dev].index(run)]
    missing = [r for r in before if not done(r) or not calsets(r)]
    if missing:
        return f"collect {', '.join(missing)} first"
    if cal.startswith("unknown"):
        return "the live calibration set could not be read"
    if cal in used_sets(dev):
        return f"calibration set {cal[:8]} was already used by {used_sets(dev)[cal]}; wait for a new one"
    if err is None or err > 0.04:
        return f"block not usable today (mean readout error {err})"
    return None


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("today", "submit", "status", "collect"):
        sys.exit(__doc__)
    mode = sys.argv[1]
    if not os.environ.get("IQM_TOKEN"):
        sys.exit("Set IQM_TOKEN first (in this cmd window only).")
    if mode == "today":
        for dev in SESSIONS:
            run = next_session(dev)
            if run is None:
                print(f"{dev}: every planned session has been submitted"); continue
            cfg = ROOT / "configs" / (run.split("_", 1)[1] + ".json"); cal, err = live(dev, cfg); why = verdict(dev, run, cal, err)
            print(f"{dev}: next {run.split('_', 1)[1]}, calibration set {cal[:8]}, readout error {err} -> " + ("CAN RUN" if why is None else f"NOT TODAY: {why}"))
        return
    if len(sys.argv) < 3:
        sys.exit("Name the session, for example na_g01")
    name = sys.argv[2]; dev = DEV[name.split("_")[1][0]]; run = f"{dev}_{name}"; cfg = ROOT / "configs" / f"{name}.json"; out = ROOT / "runs" / run
    if run not in SESSIONS[dev]:
        sys.exit("Not a session of this programme")
    base = [PY, str(ROOT / "scripts/run_hardware.py"), "--config", str(cfg), "--target", "iqm", "--out", str(out)]
    if mode in ("status", "collect"):
        r = subprocess.run([*base, "--mode", mode], cwd=ROOT).returncode
        if mode == "collect" and done(run):
            subprocess.run([PY, str(ROOT / "scripts/fetch_calibration_ids.py"), "--runs", str(out)], cwd=ROOT)
            c = calsets(run); print("calibration sets of this session:", [x[:8] for x in c], "" if len(c) == 1 else "<- not exactly one: tell Claude before going on")
        sys.exit(r)
    if (out / "jobs.json").exists():
        sys.exit("This session already has jobs. Use status or collect; never submit twice.")
    if subprocess.run([PY, str(ROOT / "scripts/verify_freeze_natural.py")], cwd=ROOT).returncode:
        sys.exit("NOT SUBMITTED: the freeze check failed.")
    cal, err = live(dev, cfg); why = verdict(dev, run, cal, err)
    out.mkdir(parents=True, exist_ok=True)
    rec = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "config": cfg.name, "calibration_set": cal, "readout_err_mean": err, "submitted": why is None, "reason": why}
    with (out / "submission_checks.jsonl").open("a") as fh:
        fh.write(json.dumps(rec) + "\n")
    print(json.dumps(rec, indent=1))
    if why:
        sys.exit(f"NOT SUBMITTED: {why}. No credits spent.")
    sys.exit(subprocess.run([*base, "--mode", "submit"], cwd=ROOT).returncode)


if __name__ == "__main__":
    main()
