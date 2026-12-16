# SENTINEL-REM

Drift-aware readout error mitigation for cloud quantum processors, written in Qiskit,
with hardware data from IQM Garnet.

Readout calibration goes stale while a job runs. SENTINEL adds a fixed number of
basis-state circuits ("sentinels", a strength-2 covering array of the coupling graph)
to every batch of target circuits and uses them in three ways:

1. A bank of Bayesian readout models with different forgetting rates, weighted by how
   well each one predicted the newest sentinels.
2. A Shiryaev–Roberts e-detector on every qubit's flip rates, which raises a drift alarm
   and restarts the bank. A plug-in-free variant with an exact run-level false-alarm
   guarantee (universal inference) is also included.
3. Mitigated observables from posterior samples, so each value carries an interval that
   includes calibration uncertainty.

Every baseline is replayed on the same recorded counts with the same number of
calibration shots.

## Hardware data

All sessions ran on IQM Garnet through IQM Resonance, six qubits each. Job identifiers
are in each run's `jobs.json` (live run: `records.jsonl`) and in `runs/JOBS.md`.

| Run folders | Date | What | Status |
|---|---|---|---|
| `garnet_s1` … `garnet_s6` | 5–6 Dec 2026 | development sessions; 4 µs pre-measurement delay from a hidden batch (S1–S3, S5), growing delay (S6), control without delay (S4) | analysed |
| `garnet_e1_s01` … `garnet_e1_s08` | 6 Dec 2026 | E1, pre-registered replication: 2 or 4 µs delay from a hidden batch, blocks C and D | analysed (confirmatory) |
| `garnet_e2_s01` … `garnet_e2_s03` | 6 Dec 2026 | E2, exploratory: synthetic 10% bit flip on one hidden qubit | analysed |
| `garnet_live1` | 8 Dec 2026 | live run, 24 batches every 20 minutes, no perturbation, one job per batch | analysed |
| `garnet_e1_s09` … `garnet_e1_s16` | 8 Dec 2026 | prospective replication with the certified configuration as primary (Garnet, second day; s13 and s14 with a budget-matched TREX arm) | analysed with the frozen script (`results/certified_prospective`) |
| `emerald_em_s01` … `em_s08` | 12 Dec 2026 | same, on IQM Emerald, four blocks (s04 rerun whole after a credit stop, Deviation 5; partial run in `runs/aborted/`) | analysed (`results/certified_prospective`) |
| `garnet_e8_*` to `garnet_e12_*`, `*_p2_*` | done 12-16 Dec | programme 2 after review: preparation check (E8), QAOA (E9), second calibration period on both devices, localized, correlated and state-dependent changes (E10-E12) (`docs/PLAN_HW2.md`; deviations in `docs/DEVIATIONS_HW2.md`) | analysed |
| `garnet_coupling1` | 8 Dec 2026 | coupling check: Proposition 5 patterns with and without a hidden controlled correlated change | analysed |
| `garnet_corrmit1`, `garnet_corrmit2` | 8 Dec 2026 | correlated mitigation under hidden controlled couplings, blocks E and D | analysed |
| `garnet_e7_s01` … `e7_s03` | 9 Dec 2026 | E7, exploratory: GHZ and mirror circuits of depth 2 and 4 with a delay from a hidden batch, block E (`docs/PLAN_E7.md`) | analysed (`results/e7`) |

The plans were committed before the sessions they cover: `docs/PREREGISTRATION.md`,
`docs/PLAN_E1_E2_E3.md` (E1, E2, live runs), `docs/PLAN_CERTIFIED.md` (prospective
certified replication, with its deviations) and `docs/PLAN_E7.md` (deeper workloads). The analysis code of the prospective
replication is frozen: `docs/FREEZE.json` holds SHA-256 hashes of the frozen files, checked by
`python scripts/verify_freeze.py`; the tag `freeze-certified-v1` marks the frozen state.
Calibration-set identifiers recovered from IQM by job ID are in `calibration_ids.json`
(`scripts/fetch_calibration_ids.py`); IQM no longer holds the 6 December jobs.

## Reproducing the results

`python scripts/reproduce_all.py` reruns every hardware analysis and the fast studies
(add `--full` to regenerate all simulations). The individual steps are:


```bash
pip install -r requirements.txt
python -m pytest -q tests

# hardware analysis, per session and pooled
python scripts/analyze_run.py --run runs/garnet_s1 --config configs/iqm_free_tier.json
python scripts/pool_sessions.py --runs runs/garnet_s1 runs/garnet_s2 runs/garnet_s3 --kind product --out results/hardware_pooled_product

# session-level statistics and baseline replays
python scripts/session_level_stats.py --runs runs/garnet_s1 runs/garnet_s2 runs/garnet_s3 runs/garnet_s5 runs/garnet_s6 --out results/session_level
python scripts/baseline_sensitivity.py --runs runs/garnet_s1 runs/garnet_s2 runs/garnet_s3 runs/garnet_s5 runs/garnet_s6 --config configs/iqm_free_tier.json --out results/baseline_sensitivity

# exact detector replayed on the hardware data
python scripts/replay_exact_detector.py --runs runs/garnet_s1 runs/garnet_s2 runs/garnet_s3 runs/garnet_s4 --config configs/iqm_free_tier.json --out results/exact_replay

# simulation studies (per-session records are not stored; they are regenerated)
python scripts/run_sim_study.py --config configs/sim_study.json --out results/sim_full --procs 2
python scripts/run_sim_study.py --config configs/sim_localized.json --out results/sim_localized --procs 2
python scripts/detector_localized.py --reps 400 --out results/detector_localized
python scripts/delay_equivalence.py
python scripts/plugin_sensitivity.py

# E1, live run and the analyses added in revision
python scripts/analyze_live.py --run runs/garnet_live1 --config configs/e3_live1.json
python scripts/fig_live.py
python scripts/assumption_check.py --runs runs/garnet_e1_s01 runs/garnet_e1_s02 runs/garnet_e1_s03 runs/garnet_e1_s04 runs/garnet_e1_s05 runs/garnet_e1_s06 runs/garnet_e1_s07 runs/garnet_e1_s08 --out results/assumption_check
python scripts/assumption_sensitivity.py --out results/assumption_sensitivity
python scripts/power_sensitivity.py --out results/power_sensitivity
python scripts/memory_holdout.py --out results/memory_holdout
python scripts/detection_envelope.py --out results/detection_envelope
python scripts/restart_bias_study.py --reps 500 --with-block --out results/restart_bias_block
python scripts/fig_inflation.py

# E7 deeper workloads (run once, after the three sessions are in)
python scripts/analyze_e7.py --runs runs/garnet_e7_s01 runs/garnet_e7_s02 runs/garnet_e7_s03 --configs configs/e7_s01.json configs/e7_s02.json configs/e7_s03.json

# prospective certified replication (run once, after all sessions are in)
python scripts/analyze_certified.py --runs runs/garnet_e1_s09 ... runs/emerald_em_s08 --config configs/e1_s09.json --out results/certified_prospective
python scripts/certified_secondary.py   # per-device tests (Holm), effect sizes, per-block results
```

Running new hardware sessions needs an IQM Resonance account; see `docs/HARDWARE_GUIDE.md`.
The token is read from the `IQM_TOKEN` environment variable and is never stored in files.

## Requirements

Python ≥ 3.10, qiskit ≥ 2.0, qiskit-aer ≥ 0.15, iqm-client[qiskit], numpy, scipy, pandas, matplotlib.

## Citation

See `CITATION.cff`.

## License

MIT (see `LICENSE`).
