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

Six sessions on IQM Garnet, 5–6 December 2026, six qubits each. In S1–S3 and S5 a
4 µs pre-measurement delay was switched on at a hidden, seeded batch (S5: placed on one
qubit); in S6 the delay grows from the hidden batch; S4 is a control without it. The plan
for S5/S6 is `docs/ADDENDUM_S5_S6.md`. Job identifiers are listed in `runs/JOBS.md`.

| Folder | Contents |
|---|---|
| `runs/garnet_s1` … `garnet_s6` | `records.jsonl` (raw counts per batch), `design.json`, `jobs.json`, `injection_sealed.json` (S1–S3), `analysis/` |
| `runs/injection_check` | P(0\|1) with 0, 4 and 8 µs delay on the S1 qubits, 300 shots each |
| `runs/layout_choice*.json` | ranking of 2×3 qubit blocks from the day's calibration data |

## Layout

```
src/sentinel_rem/   method: sentinels, model, monitor (both detectors), policies, mitigation, evaluation, statistics
scripts/            hardware submission/collection, analysis, simulation studies, figures
configs/            hardware session and simulation configurations
docs/               analysis plan and step-by-step hardware guide
results/            simulation outputs and summaries
runs/               hardware data (see above)
tests/              unit tests
```

## Planned sessions

`docs/PLAN_E1_E2_E3.md` is the analysis plan for the next hardware sessions (E1: eight
confirmatory drift sessions; E2: a localized change on one hidden qubit; E3: live
8-hour sessions without injected drift, one job per batch). It was committed before any
of them ran. `docs/RUN_E1_E2_E3.md` lists the commands.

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
```

Running new hardware sessions needs an IQM Resonance account; see `docs/HARDWARE_GUIDE.md`.
The token is read from the `IQM_TOKEN` environment variable and is never stored in files.

## Requirements

Python ≥ 3.10, qiskit ≥ 2.0, qiskit-aer ≥ 0.15, iqm-client[qiskit], numpy, scipy, pandas, matplotlib.

## Citation

See `CITATION.cff`.

## License

MIT (see `LICENSE`).
