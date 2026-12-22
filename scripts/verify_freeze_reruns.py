"""Check that the rerun plan (docs/PLAN_RERUNS.md) is unchanged since its freeze, plus all earlier freezes.

    python scripts/verify_freeze_reruns.py
    python scripts/verify_freeze_reruns.py --write    # only when the plan is first frozen
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["docs/PLAN_RERUNS.md", "scripts/run_guarded.py", "scripts/audit_submission_checks.py",
         "scripts/analyze_reruns.py"] + [f"configs/{c}r.json" for c in
                                          ["e10_s01", "e10_s02", "p2_m01", "p2_m02", "p2_m03", "p2_m04"]]


def digest(p):
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


cur = {f: digest(ROOT / f) for f in FILES}
fz = ROOT / "docs" / "FREEZE_RERUNS.json"
if "--write" in sys.argv:
    fz.write_text(json.dumps(cur, indent=1) + "\n")
    print("frozen", len(cur), "files")
    sys.exit(0)
r = subprocess.run([sys.executable, str(ROOT / "scripts" / "verify_freeze_hw3.py")], cwd=ROOT)
ref = json.loads(fz.read_text())
bad = [f for f in FILES if ref.get(f) != cur[f]]
print("OK: reruns match their freeze" if not bad else "CHANGED since the rerun freeze: " + ", ".join(bad))
sys.exit(1 if bad or r.returncode else 0)
