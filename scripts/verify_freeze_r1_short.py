"""Check that R1-short (docs/PLAN_R1_SHORT.md) is unchanged since its freeze, plus all earlier freezes.

    python scripts/verify_freeze_r1_short.py
    python scripts/verify_freeze_r1_short.py --write    # only when the plan is first frozen
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["docs/PLAN_R1_SHORT.md", "scripts/analyze_r1_short.py", "configs/r1_short.json"]


def digest(p):
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


cur = {f: digest(ROOT / f) for f in FILES}
fz = ROOT / "docs" / "FREEZE_R1_SHORT.json"
if "--write" in sys.argv:
    fz.write_text(json.dumps(cur, indent=1) + "\n")
    print("frozen", len(cur), "files")
    sys.exit(0)
r = subprocess.run([sys.executable, str(ROOT / "scripts" / "verify_freeze_r1.py")], cwd=ROOT)
ref = json.loads(fz.read_text())
bad = [f for f in FILES if ref.get(f) != cur[f]]
if bad or r.returncode:
    sys.exit("CHANGED since freeze: " + ", ".join(bad) if bad else "an earlier freeze failed")
print("OK: R1-short matches its freeze")
