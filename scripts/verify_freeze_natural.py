"""Check that the natural-drift plan (docs/PLAN_NATURAL.md) and its code are unchanged since the freeze.

    python scripts/verify_freeze_natural.py
    python scripts/verify_freeze_natural.py --write    # only when the plan is first frozen
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["docs/PLAN_NATURAL.md", "scripts/natural_common.py", "scripts/run_natural.py", "scripts/analyze_natural.py",
         "scripts/warning_baselines.py", "scripts/review_replays.py", "scripts/fetch_calibration_ids.py", "scripts/check_hw2_day.py", "scripts/pick_layout.py"]
FILES += [f"configs/na_g{k:02d}.json" for k in range(1, 9)] + [f"configs/na_m{k:02d}.json" for k in range(1, 5)]


def digest(p):
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


cur = {f: digest(ROOT / f) for f in FILES}
fz = ROOT / "docs" / "FREEZE_NATURAL.json"
if "--write" in sys.argv:
    fz.write_text(json.dumps(cur, indent=1) + "\n")
    print("frozen", len(cur), "files")
    sys.exit(0)
r = subprocess.run([sys.executable, str(ROOT / "scripts" / "verify_freeze_reruns.py")], cwd=ROOT)
ref = json.loads(fz.read_text())
bad = [f for f in FILES if ref.get(f) != cur[f]]
print("OK: natural-drift plan matches its freeze" if not bad else "CHANGED since the natural-drift freeze: " + ", ".join(bad))
sys.exit(1 if bad or r.returncode else 0)
