"""Check that the code behind the prospective certified replication is unchanged.

Hashes are taken with Windows line endings normalised, so a Windows checkout verifies.

    python scripts/verify_freeze.py            # check against docs/FREEZE.json
    python scripts/verify_freeze.py --write    # (only when the plan is first frozen)
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["src/sentinel_rem/monitor.py", "src/sentinel_rem/policies.py", "src/sentinel_rem/model.py",
         "src/sentinel_rem/evaluate.py", "src/sentinel_rem/mitigate.py", "src/sentinel_rem/stats.py",
         "src/sentinel_rem/acquisition.py", "src/sentinel_rem/circuits.py", "src/sentinel_rem/sentinels.py",
         "scripts/analyze_certified.py", "scripts/run_hardware.py", "scripts/run_live.py"]


def digest(p):
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


cur = {f: digest(ROOT / f) for f in FILES}
fz = ROOT / "docs" / "FREEZE.json"
if "--write" in sys.argv:
    fz.write_text(json.dumps(cur, indent=1) + "\n")
    print("frozen", len(cur), "files")
    sys.exit(0)
ref = json.loads(fz.read_text())
bad = [f for f in FILES if ref.get(f) != cur[f]]
print("OK: code matches the freeze" if not bad else "CHANGED since the freeze: " + ", ".join(bad))
sys.exit(1 if bad else 0)
