"""Check that programme 3 (docs/PLAN_HW3.md) is unchanged since its freeze, and that the
frozen code of programmes 1 and 2 still matches.

    python scripts/verify_freeze_hw3.py            # check
    python scripts/verify_freeze_hw3.py --write    # only when the plan is first frozen
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["scripts/hw3_design.py", "scripts/run_hw3.py", "scripts/analyze_hw3.py", "scripts/check_mcm.py",
         "scripts/run_live.py", "docs/PLAN_HW3.md"] + [f"configs/{c}.json" for c in
        ["e14_g01", "e14_g02", "e14_g03", "e14_g04", "e14_m01", "e14_m02",
         "e15_s01", "e15_s02", "e15_s03", "e13_live_a", "e13_live_b"]]


def digest(p):
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


cur = {f: digest(ROOT / f) for f in FILES}
fz = ROOT / "docs" / "FREEZE_HW3.json"
if "--write" in sys.argv:
    fz.write_text(json.dumps(cur, indent=1) + "\n")
    print("frozen", len(cur), "files")
    sys.exit(0)
r = subprocess.run([sys.executable, str(ROOT / "scripts" / "verify_freeze_hw2.py")], cwd=ROOT)
ref = json.loads(fz.read_text())
bad = [f for f in FILES if ref.get(f) != cur[f]]
print("OK: programme 3 matches its freeze" if not bad else "CHANGED since the programme-3 freeze: " + ", ".join(bad))
sys.exit(1 if bad or r.returncode else 0)
