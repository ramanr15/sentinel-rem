"""Day-check audit for the E16 sessions, by the same rule as audit_submission_checks.py.

audit_submission_checks.py is frozen (docs/FREEZE_RERUNS.json) and predates E16, so its prefix
list leaves E16 out. This script applies the identical rule to the e16_ sessions: verified if a
logged day check under the session's provider calibration set showed its block usable.

    python scripts/audit_e16_days.py
Output: results/submission_audit_e16.json
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BLOCK_OF = {"garnet": {"[5, 6, 10, 11, 15, 16]": "E"},
            "emerald": {"[40, 41, 46, 47, 50, 51]": "A", "[11, 12, 19, 20, 27, 28]": "B",
                        "[8, 9, 10, 16, 17, 18]": "C", "[23, 24, 31, 32, 39, 40]": "D"}}

checks = {}
for dev in BLOCK_OF:
    f = ROOT / "runs" / f"hw2_day_check_{dev}.json"
    for c in (json.loads(f.read_text()) if f.exists() else []):
        for name, b in c["blocks"].items():
            if b["usable"]:
                checks.setdefault((dev, c["calibration_set"][:8]), set()).add(name.split(" ")[0])

rows = []
for run in sorted((ROOT / "runs").iterdir()):
    dev, _, tag = run.name.partition("_")
    if dev not in BLOCK_OF or not tag.startswith("e16_") or not (run / "calibration_ids.json").exists():
        continue
    cal = sorted({v[:8] for v in json.loads((run / "calibration_ids.json").read_text()).values() if v})
    cfg = json.loads((ROOT / "configs" / f"{tag}.json").read_text())
    block = BLOCK_OF[dev].get(str(sorted(cfg["hardware"]["layout"])), "?")
    ok = len(cal) == 1 and block in checks.get((dev, cal[0]), set())
    n = sum(1 for _ in open(run / "records.jsonl"))
    rows.append({"run": run.name, "calibration_set": cal, "block": block, "records": n, "verified": ok})
(ROOT / "results" / "submission_audit_e16.json").write_text(json.dumps(rows, indent=1) + "\n")
for r in rows:
    print(f"{r['run']:22s} {','.join(r['calibration_set']):10s} block {r['block']}  {r['records']:3d} records  "
          f"{'verified' if r['verified'] else 'UNVERIFIED'}")
