# Reproducing the paper from the archived data

**Until 1 January 2027, do not run section 2 on the full `runs/` folder: it would analyse two reruns before
their cut-off (`docs/PLAN_RERUNS.md`).**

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

## 3b. Programme 3 and E16 audits
- `python scripts/analyze_e14_final.py` runs the frozen `analyze_hw3.py qaoa` with e14_m02b in
  place of e14_m02 (DEVIATIONS_HW3 section 2) and writes `results/e14_qaoa/` (6 of 6, p = 1/64).
- `python scripts/audit_e16_days.py` applies the day-check rule of the frozen
  `audit_submission_checks.py` to the E16 sessions and writes `results/submission_audit_e16.json`.
- `python -m pytest tests/test_identities.py` checks the identities the proofs rely on.
- `python scripts/operating_states.py` gives each monitored session's statistical state
  (CERTIFIED / DEGRADED / OUT-OF-RANGE) and model state (MODEL-ADEQUATE / MODEL-INSUFFICIENT /
  INSUFFICIENT-EVIDENCE), from `results/assumption_monitor.csv` and the calibration blocks.
- `python scripts/scaling_heterogeneous.py` monitors whole 20- and 54-qubit devices in simulation
  at measured per-qubit rates. Without the provider's exports it samples from
  `results/scaling_heterogeneous/rate_quantiles.json`; the committed `results.csv` was made with
  the exports (`--garnet FILE --emerald FILE`).

- `python scripts/analyze_e16.py --runs runs/garnet_e16_g01 runs/garnet_e16_g02 runs/emerald_e16_m01
  runs/emerald_e16_m02b runs/emerald_e16_m03b --config configs/e16_g01.json --out results/e16` is the
  frozen E16 analysis, run once on 24 Dec 2026 (L1 0/5; L2 5/5, p = 1/32).
  `python scripts/e16_change_footprint.py` is the post hoc check that the one-qubit delay changed
  every qubit of the block.
- `python scripts/oracle_baselines.py` replays a change-point oracle and cross-device-tuned
  windows, forgetting and window+alarm on the 16 prospective sessions (post hoc).

- `python scripts/natural_drift_envelope.py` measures natural drift between the calibration blocks
  of sessions on the same block; `python scripts/carried_calibration.py` replays each session's
  pre-change batches with the previous session's calibration block (post hoc).
- `python scripts/cause_gated_e8.py` replays the cause-gated controller (src/sentinel_rem/cause.py)
  on the E8 sessions; `python scripts/cause_null_check.py` checks its false attributions.
- `python scripts/weighted_thresholds.py --garnet FILE --emerald FILE` simulates a variance-weighted
  false-alarm budget at the provider's measured rates (exports not distributed).

- `python scripts/coverage_calibration.py` locates the interval shortfall (by batch, weight and
  model state) and calibrates widths across devices (post hoc).

## 4. Simulations
Each simulation script states its seed and output file in its header; for example
`python scripts/method_comparison.py`, `scripts/robustness_matrix.py`,
`scripts/delay_bound_check.py`, `scripts/production_bound_check.py`.
`python scripts/analyze_reruns.py period2` is the second period with its four reruns (run once, on 1 January 2027;
`results/certified_period2_reruns`); `hierarchical_summary.py` and `campaign_eprocess.py` read that folder.
`python scripts/repeated_test_baseline.py` compares the pooled certified test with Fisher's exact test repeated
after every batch (post hoc; about seven minutes; `results/review/repeated_test_baseline.csv`).
Row-level outputs over about 100 KB are not stored; the summaries next to them are. Rerun the script
to rebuild the rows (`memory_study.py`, `memory_bank_variants.py`, `integrated_error.py`,
`natural_drift_envelope.py`, `coverage_calibration.py`, `certified_coverage_breakdown.py`,
`power_hardware.py`). `memory_holdout.py` needs the rows of `memory_study.py`.

## 5. Frozen plans
`python scripts/verify_freeze_e16.py` checks every frozen plan, config and analysis script
against its recorded hash (programmes 2 and 3, reruns, E16).

## 6. Not distributed
The provider's full calibration exports (per-qubit metrics of whole devices) are not in the
repository because their redistribution terms are the provider's. No access token or credential is stored anywhere in the
repository.

## R1 (Rigetti, second provider)

    python -m pytest tests/test_rigetti.py
    python scripts/power_rigetti.py --p 0.04 0.06 0.08 --campaigns 20
    python scripts/run_rigetti.py dry
    python scripts/analyze_r1.py        # after both sessions

## R1-short (incomplete Rigetti session)

    python scripts/analyze_r1_partial.py    # results/rigetti_r1_partial, exploratory
