# E7: deeper workloads (plan)

Committed to GitHub before any E7 session is submitted. E7 is exploratory. It is not part
of the frozen plan, and the frozen code is unchanged (`python scripts/verify_freeze.py`
prints OK).

## Why

Every mitigation result in the paper so far uses product probes and Bell pairs, which carry
at most two CZ gates. A fair question from a reader is whether readout tracking still
matters once circuits are deep enough for gate error to dominate. E7 measures where that
happens on Garnet.

## Design

Three sessions on IQM Garnet, configs `configs/e7_s01.json` to `e7_s03.json`.

* Six qubits, block E: QB6, QB11, QB16, QB7, QB12, QB17 (layout `[5, 10, 15, 6, 11, 16]`).
* Calibration block of 4 sentinels at 2800 shots each, then 12 batches of 200 shots per
  circuit.
* Workloads in every batch: two product probes, Bell pairs (3 CZ), a GHZ state on a
  spanning tree (5 CZ), and mirror circuits of depth 2 (12 CZ) and depth 4 (20 CZ). The
  CZ counts are after transpilation to block E. GHZ and mirror circuits have exactly known
  ideal values.
* Perturbation as in E1: a pre-measurement delay of 4, 2 and 4 µs (s01, s02, s03) on every
  qubit from a hidden batch, drawn at submission and sealed in `injection_sealed.json`.
* Seeds 20262001, 20262002, 20262003.
* 35,200 shots per session in three jobs; about 20 credits for all three.

Block E is the block of the eight day-2 certified sessions, the coupling check and the first
correlated-mitigation round, so its readout is the best characterised on the device. Keeping
all three sessions on one block means depth can be compared without a block effect.

**Layout rule on the day.** `scripts/pick_layout.py` is run without `--save` (with
`--allow-missing-cz`, as in Deviation 1 of `docs/PLAN_CERTIFIED.md`). Block E is used if
it appears as a candidate (readout, single-qubit and CZ metrics present, T1 rule passed)
with mean readout error at most 0.04. Otherwise the top-ranked block is saved into all three
configs, and the change is written under Deviations below before anything is submitted.

## What is measured

For each session and workload class: the mean absolute error per batch, averaged over
observables and then over batches, for four estimates (unmitigated, static, sentinel and
certified sentinel). From these:

* readout correction = unmitigated error − sentinel error
* residual = sentinel error, which is what mitigation leaves behind (gate error, shot noise,
  model error)
* readout share = readout correction / unmitigated error
* coverage of the sentinel's 95% intervals
* post-change gain = static error − sentinel error, over batches from the sealed change
  batch on

## Questions

**Q1 (main).** From mirror depth 2 to depth 4, does the residual grow while the readout share
falls? It counts as holding if both are true in all three sessions.

The mirror pair is the clean comparison: the two circuits differ only in depth and both have
ideal values of ±1. Across different workload families the readout share also depends on how
large the ideal values are. Readout error pulls expectation values toward zero, so a probe
whose ideal value is near zero shows little readout error at any depth. The ordering across
all five workloads is therefore reported, not tested.

**Q2.** Coverage of the sentinel intervals by workload. The intervals account for readout
error and shot noise only. We expect close to nominal coverage on product probes and Bell
pairs and undercoverage as gate error grows. Any workload with pooled coverage below 0.90 is
stated in the paper to be outside what readout-only intervals cover.

**Q3.** Post-change gain of sentinel over static for each workload: pooled, number of
sessions with a positive gain, and size relative to the residual.

## Statistics

Descriptive. With three sessions the smallest possible two-sided sign-flip p value is 1/4,
so no test is claimed. Per-session values are reported next to the pooled values.

## Dry run (simulation, not evidence)

The same three configs on block E of the fake Garnet backend (IQM's noise model, which has
no delay effect, so no alarms) gave a readout correction of 0.072 at depth 2 and 0.068 at
depth 4. The residual rose from 0.076 to 0.164 and the readout share fell from 0.48 to 0.29.
Sentinel coverage was 0.95 (product), 0.91 (Bell), 0.82 (GHZ), 0.41 (mirror, depth 2) and
0.02 (depth 4). Q1 held in all three simulated sessions. The hardware may differ.

## What goes in the paper

Whatever the outcome: one figure (`results/e7/fig_e7.pdf`) and a short paragraph in the
operating-envelope part of the discussion, giving correction, residual and share by workload
and the coverage result. If Q1 holds, the claim is that readout tracking still removes about
the same absolute error on deeper circuits, but its share of the total falls as gate error
grows. If it fails, the result is reported as run.

## Analysis

Run once, after all three sessions are collected:

    python scripts/analyze_e7.py --runs runs/garnet_e7_s01 runs/garnet_e7_s02 runs/garnet_e7_s03 --configs configs/e7_s01.json configs/e7_s02.json configs/e7_s03.json

Outputs in `results/e7`: `per_session.csv`, `pooled.csv`, `summary.json`, `fig_e7.pdf`.

## Deviations

None yet.
