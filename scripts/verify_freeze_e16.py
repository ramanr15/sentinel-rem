"""Check that E16 (docs/PLAN_E16.md) is unchanged since its freeze, plus all earlier freezes.

    python scripts/verify_freeze_e16.py
    python scripts/verify_freeze_e16.py --write    # only when the plan is first frozen
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["docs/PLAN_E16.md", "src/sentinel_rem/local_restart.py", "scripts/analyze_e16.py"] + \
        [f"configs/e16_{s}.json" for s in ("g01", "g02", "m01", "m02", "m03")]


def digest(p):
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


cur = {f: digest(ROOT / f) for f in FILES}
fz = ROOT / "docs" / "FREEZE_E16.json"
if "--write" in sys.argv:
    fz.write_text(json.dumps(cur, indent=1) + "\n")
    print("frozen", len(cur), "files")
    sys.exit(0)
r = subprocess.run([sys.executable, str(ROOT / "scripts" / "verify_freeze_reruns.py")], cwd=ROOT)
ref = json.loads(fz.read_text())
bad = [f for f in FILES if ref.get(f) != cur[f]]
if bad or r.returncode:
    sys.exit("CHANGED since freeze: " + ", ".join(bad) if bad else "an earlier freeze failed")
print("OK: E16 matches its freeze")
