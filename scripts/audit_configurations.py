"""Automated audit: which detector configuration produced each reported controller result
(review request 5.1).

For every config used by a reported analysis, the frozen policies are instantiated exactly as the
analysis does (sentinel_rem.policies.default_policies) and each SENTINEL arm's detector, restart
rule, channel split and level are read off the objects. The audit fails if the arm named
"sentinel_certified" is not {exact detector, fresh restarts, split channels, alpha_run 0.024},
or if the arm named "sentinel" (S-PRE) is not a plug-in Shiryaev-Roberts detector; only the
former carries Propositions 2, 3 and 7.

    python scripts/audit_configurations.py
Output: results/configuration_audit.csv (exit status 1 on any mismatch)
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.policies import Sentinel, default_policies  # noqa: E402

CONFIGS = {  # config -> the analyses that use it
    "e1_s09": "certified replication, second period, reruns, hierarchy, e-process",
    "e1_s01": "E1 pre-registered (S-PRE as run)",
    "e13_live_a": "E13 natural drift", "e13_live_b": "E13 natural drift",
    "e14_g01": "E14 QAOA", "e16_g01": "E16 (block-restart arm)",
}
rows, bad = [], []
for name, use in CONFIGS.items():
    cfg = json.loads((ROOT / "configs" / f"{name}.json").read_text())
    for p in default_policies(6, [(0, 1)], cfg):
        if not isinstance(p, Sentinel):
            continue
        r = {"config": name, "used_by": use, "arm": p.name, "detector": p.detector, "restart": p.reset_mode,
             "split_channels": bool(p.split_circuits), "alpha_run": p.alpha_run if p.detector == "exact" else None,
             "alpha_SR": p.alpha if p.detector != "exact" else None,
             "carries_guarantee": p.detector == "exact" and p.reset_mode == "fresh" and bool(p.split_circuits)}
        rows.append(r)
        if p.name == "sentinel_certified" and not (r["carries_guarantee"] and abs(p.alpha_run - 0.024) < 1e-12):
            bad.append(f"{name}: sentinel_certified is {r}")
        if p.name == "sentinel" and p.detector == "exact":
            bad.append(f"{name}: S-PRE arm uses the exact detector")
df = pd.DataFrame(rows)
df.to_csv(ROOT / "results" / "configuration_audit.csv", index=False)
print(df[["config", "arm", "detector", "restart", "split_channels", "carries_guarantee"]].to_string(index=False))
print("\nMISMATCH:\n" + "\n".join(bad) if bad else "\nOK: every sentinel_certified arm carries the guarantee's configuration; no S-PRE arm does")
sys.exit(1 if bad else 0)
