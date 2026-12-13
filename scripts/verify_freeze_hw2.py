"""Check that the code and configs of the second hardware programme (docs/PLAN_HW2.md) are unchanged.

Also runs the original check (scripts/verify_freeze.py), since the new sessions use the
frozen package and the frozen run_hardware.py.

    python scripts/verify_freeze_hw2.py            # check against docs/FREEZE_HW2.json
    python scripts/verify_freeze_hw2.py --write    # only when the plan is first frozen
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["scripts/hw2_design.py", "scripts/run_hw2.py", "scripts/analyze_hw2.py", "scripts/check_hw2_day.py",
         "docs/PLAN_HW2.md"] + [f"configs/{c}.json" for c in
                                ["e8_s01", "e8_s02", "e8_s03", "e8_s04", "e9_s01", "e9_s02",
                                 "p2_g01", "p2_g02", "p2_g03", "p2_g04", "p2_m01", "p2_m02", "p2_m03", "p2_m04",
                                 "e10_s01", "e10_s02", "e10_s03", "e11_s01", "e11_s02", "e11_s03",
                                 "e12_s01", "e12_s02", "e12_s03"]]


def digest(p):
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


cur = {f: digest(ROOT / f) for f in FILES}
fz = ROOT / "docs" / "FREEZE_HW2.json"
if "--write" in sys.argv:
    fz.write_text(json.dumps(cur, indent=1) + "\n")
    print("frozen", len(cur), "files")
    sys.exit(0)
r = subprocess.run([sys.executable, str(ROOT / "scripts" / "verify_freeze.py")], cwd=ROOT)
ref = json.loads(fz.read_text())
bad = [f for f in FILES if ref.get(f) != cur[f]]
print("OK: programme 2 matches its freeze" if not bad else "CHANGED since the programme-2 freeze: " + ", ".join(bad))
sys.exit(1 if bad or r.returncode else 0)
