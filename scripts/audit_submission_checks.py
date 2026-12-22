"""Which programme-2 and programme-3 sessions ran with a passing day check? (docs/PLAN_RERUNS.md)

A session counts as verified if a logged day check (runs/hw2_day_check_<device>.json) under the
same provider calibration set showed its block usable, and, for second-period (p2) sessions,
that set differs from the earlier period's. The rule depends only on the logs and the
calibration sets, never on a session's result.

    python scripts/audit_submission_checks.py
Output: results/submission_audit.json
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EARLIER = {"garnet": "71340e4b", "emerald": "b578d9a8"}
BLOCK_OF = {"garnet": {"[5, 6, 10, 11, 15, 16]": "E"},
            "emerald": {"[40, 41, 46, 47, 50, 51]": "A", "[11, 12, 19, 20, 27, 28]": "B",
                        "[8, 9, 10, 16, 17, 18]": "C", "[23, 24, 31, 32, 39, 40]": "D"}}
PREFIX = ("p2_", "e8_", "e9_", "e10_", "e11_", "e12_", "e14_", "e15_")

checks = {}
for dev in ("garnet", "emerald"):
    f = ROOT / "runs" / f"hw2_day_check_{dev}.json"
    for c in (json.loads(f.read_text()) if f.exists() else []):
        for name, b in c["blocks"].items():
            if b["usable"]:
                checks.setdefault((dev, c["calibration_set"][:8]), set()).add(name.split(" ")[0])

rows = []
for run in sorted((ROOT / "runs").iterdir()):
    dev, _, tag = run.name.partition("_")
    if dev not in EARLIER or not tag.startswith(PREFIX) or not (run / "calibration_ids.json").exists():
        continue
    cal = sorted({v[:8] for v in json.loads((run / "calibration_ids.json").read_text()).values() if v})
    cfg = json.loads((ROOT / "configs" / f"{tag}.json").read_text())
    block = BLOCK_OF[dev].get(str(sorted(cfg["hardware"]["layout"])), "?")
    usable = len(cal) == 1 and block in checks.get((dev, cal[0]), set())
    new_ok = not tag.startswith("p2_") or (len(cal) == 1 and cal[0] != EARLIER[dev])
    rows.append({"run": run.name, "calibration_set": cal, "block": block,
                 "passing_check_under_this_set": usable, "new_set_rule_ok": new_ok,
                 "verified": usable and new_ok})
out = ROOT / "results" / "submission_audit.json"
out.write_text(json.dumps(rows, indent=1) + "\n")
for r in rows:
    print(f"{r['run']:22s} {','.join(r['calibration_set']):10s} block {r['block']}  "
          f"{'verified' if r['verified'] else 'UNVERIFIED'}")
