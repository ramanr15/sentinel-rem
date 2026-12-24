# Reproducing the paper from the archived data

Everything below runs on a laptop without quantum hardware or an IQM token: every hardware
result is recomputed from the raw counts in `runs/`.

## 1. Environment
```
python -m venv .venv
.venv\Scripts\activate            (Linux/macOS: source .venv/bin/activate)
pip install -r requirements-analysis-lock.txt
pip install -e .
```
`requirements-analysis-lock.txt` pins every package version used for the analyses;
`env_hardware.txt` records the versions used to submit the hardware jobs.

## 2. Headline hardware tables, in one command
```
python scripts/reproduce_primary.py --list      # what it will run
python scripts/reproduce_primary.py             # runs every step in order
```
It recomputes, from `runs/*/records.jsonl`: the preregistered first-period comparison (P1), the
frozen second-period test, the clustered, hierarchical and dependence analyses, the device-day
clusters, the campaign e-process, the conventional-design replay and held-out window, the
submission audit, the session ledger, the assumption checks D1-D3, the operational cost and the
configuration audit. All committed result files must come out identical; `git diff results/`
shows any difference.

## 3. Thresholds and seeds
* Certified detector threshold: log(C / alpha_run) with alpha_run = 0.024 and C the number of
  split channels (C = 24 for a six-qubit block: threshold 6.908). Printed by
  `python -c "import numpy as np; print(np.log(24/0.024))"`; implemented in
  `src/sentinel_rem/monitor.py` (ExactChangeDetector.log_threshold).
* S-PRE plug-in threshold: alpha = 0.002, fixed in every config's `policy` block.
* Every session's seed, layout, shots and hidden-change design are in `configs/<session>.json`
  and `runs/<session>/design.json`; the hidden change batch and qubit are in
  `runs/<session>/injection_sealed.json`, read only by the analysis scripts.
* Provider calibration-set identifiers for every job: `runs/<session>/calibration_ids.json`.

## 4. Simulations
Each simulation script states its seed and output file in its header; for example
`python scripts/method_comparison.py`, `scripts/robustness_matrix.py`,
`scripts/delay_bound_check.py`, `scripts/production_bound_check.py`.

## 5. Frozen plans
`python scripts/verify_freeze_e16.py` checks every frozen plan, config and analysis script
against its recorded hash (programmes 2 and 3, reruns, E16).

## 6. Not distributed
The provider's full calibration exports (per-qubit metrics of whole devices) are not in the
repository because their redistribution terms are the provider's; derived block scores are in
`results/calibration_snapshot_*`. No access token or credential is stored anywhere in the
repository.
