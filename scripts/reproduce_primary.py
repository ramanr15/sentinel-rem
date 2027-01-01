"""Regenerate every primary result of the article from the raw counts in runs/ (review request).

One command, in a clean environment set up from requirements-analysis-lock.txt:

    python scripts/verify_freeze.py        # the frozen code is unchanged
    python scripts/reproduce_primary.py    # rebuild the primary results
    python scripts/reproduce_primary.py --list

Each step names the article table it feeds. Steps run in order and stop at the first failure.
Simulation studies are not repeated here (they take hours); each has its own script, listed in
Supplementary Section S9, with a fixed seed.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIRST = [f"runs/garnet_e1_s{k:02d}" for k in range(9, 17)] + [f"runs/emerald_em_s{k:02d}" for k in range(1, 9)]

STEPS = [
    ("First-period confirmatory comparison (evidence hierarchy, first row)",
     ["scripts/analyze_certified.py", "--runs", *FIRST, "--config", "configs/e1_s09.json",
      "--out", "results/certified_prospective"]),
    ("Second-period frozen test (evidence hierarchy, second row)", ["scripts/analyze_hw2.py", "period2", "--runs",
      *[f"runs/garnet_p2_g0{k}" for k in range(1, 5)], *[f"runs/emerald_p2_m0{k}" for k in range(1, 5)]]),
    ("Second period with the four reruns (planned after the miss)", ["scripts/analyze_reruns.py", "period2"]),
    ("Clustered summary by block, calibration set and device", ["scripts/clustered_summary.py"]),
    ("Hierarchical, leave-one-out and audited-subset analyses", ["scripts/hierarchical_summary.py"]),
    ("Strongest conventional design replayed on the same counts", ["scripts/strong_baseline_replay.py"]),
    ("Held-out window and equivalence bounds", ["scripts/conventional_heldout.py"]),
    ("Submission audit", ["scripts/audit_submission_checks.py"]),
    ("Session accounting (Supplementary Table S1)", ["scripts/session_accounting.py"]),
    ("Assumption checks D1-D3 on every analysed session", ["scripts/assumption_monitor.py"]),
    ("Operational cost per session", ["scripts/operational_cost.py"]),
    ("Dependence sensitivity: estimands and intra-block correlation", ["scripts/dependence_sensitivity.py"]),
    ("Device-day clusters and leave-one-device-day-out", ["scripts/device_day_clusters.py"]),
    ("Campaign e-process (anytime-valid evidence)", ["scripts/campaign_eprocess.py"]),
    ("Configuration audit: which detector produced each controller result", ["scripts/audit_configurations.py"]),
]

if __name__ == "__main__":
    if "--list" in sys.argv:
        for name, cmd in STEPS:
            print(f"{name}:\n    python {' '.join(cmd)}")
        sys.exit(0)
    for name, cmd in STEPS:
        print(f"== {name}", flush=True)
        r = subprocess.run([sys.executable, *cmd], cwd=ROOT)
        if r.returncode:
            sys.exit(f"step failed: {name}")
    print("all primary results regenerated")
