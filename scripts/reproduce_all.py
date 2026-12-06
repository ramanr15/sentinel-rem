"""Reproduce every table and figure of the paper from the archived data.

    python scripts/reproduce_all.py            # hardware analyses and fast studies (~10 min)
    python scripts/reproduce_all.py --full     # also regenerate all Aer simulations (hours)

Each step prints the command it runs. Outputs go to results/ and runs/*/analysis/.
Raw data (runs/*/records.jsonl, design.json, injection_sealed.json, jobs.json) are never
modified. Random seeds are fixed in the configs and scripts.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable

HW = [("garnet_s1", "iqm_free_tier"), ("garnet_s2", "session2_garnet"),
      ("garnet_s3", "session3_garnet_block2"), ("garnet_s4", "session4_natural_garnet"),
      ("garnet_s5", "session5_localized_garnet"), ("garnet_s6", "session6_ramp_garnet")]
INJ = ["runs/garnet_s1", "runs/garnet_s2", "runs/garnet_s3", "runs/garnet_s5", "runs/garnet_s6"]

FAST = [
    *[["scripts/analyze_run.py", "--run", f"runs/{r}", "--config", f"configs/{c}.json"] for r, c in HW],
    ["scripts/session_level_stats.py", "--runs", *INJ, "--out", "results/session_level"],              # Table 5
    ["scripts/baseline_sensitivity.py", "--runs", *INJ, "--config", "configs/iqm_free_tier.json",
     "--out", "results/baseline_sensitivity"],                                                          # Table 6
    ["scripts/replay_exact_detector.py", "--runs", *[f"runs/{r}" for r, _ in HW],
     "--config", "configs/iqm_free_tier.json", "--out", "results/exact_replay"],
    ["scripts/make_hw_figure.py", "--run", "runs/garnet_s1", "--out", "paper/figs/fig_hardware_s1.pdf"],  # Fig. 2
    ["scripts/make_aligned_figure.py", "--runs", *INJ, "--labels", "S1", "S2", "S3", "S5", "S6",
     "--null", "runs/garnet_s4", "--out", "paper/figs/fig_sessions_aligned.pdf"],                      # Fig. 3
    ["scripts/sentinel_scaling.py"],                                                                    # Table 4
    ["scripts/detector_localized.py", "--reps", "400", "--out", "results/detector_localized"],          # Table 3
    ["scripts/delay_equivalence.py"],                                                                   # Sec. III-C
    ["scripts/plugin_sensitivity.py"],                                                                  # Eq. (5)
    ["scripts/correlated_readout_sim.py", "--reps", "20"],                                              # Sec. IV-D
]
FULL = [
    ["scripts/run_sim_study.py", "--config", "configs/sim_study.json", "--out", "results/sim_full", "--procs", "2"],
    ["scripts/run_sim_study.py", "--config", "configs/sim_localized.json", "--out", "results/sim_localized", "--procs", "2"],
    ["scripts/run_sim_study.py", "--config", "configs/sim_coloring16.json", "--out", "results/sim_coloring16", "--procs", "2"],
    ["scripts/replay_detectors_sim.py", "--runs-dir", "results/sim_full/runs", "--out", "results/sim_full/detector_exact_vs_sr.csv"],
    ["scripts/sim_baseline_replay.py", "--study", "results/sim_full", "--config", "configs/sim_study.json",
     "--out", "results/sim_full/baseline_replay.csv"],
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args()
    steps = FAST + (FULL if a.full else [])
    for cmd in steps:
        script = ROOT / cmd[0]
        if not script.exists():
            print(f"skip (missing): {cmd[0]}")
            continue
        print("+", PY, " ".join(cmd), flush=True)
        r = subprocess.run([PY, *cmd], cwd=ROOT)
        if r.returncode != 0:
            sys.exit(f"step failed: {' '.join(cmd)}")
    if a.full:
        import shutil
        shutil.copy(ROOT / "results/sim_full/fig_sim_paired_16q.pdf", ROOT / "paper/figs/fig_sim_16q.pdf")  # Fig. 1
    print("All steps finished.")


if __name__ == "__main__":
    main()
