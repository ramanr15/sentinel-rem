# Analysis plan: SENTINEL hardware study

The hypotheses, tests and session design below were fixed before the first hardware
session (5 December 2026). The plan was not lodged with an external registry or
timestamped before data collection. Deviations, if any, are reported in the paper.

## Question

When the readout channel of a cloud QPU changes during a queue of jobs, does
interleaved sentinel calibration with a sequential e-value drift detector and an
adaptive forgetting bank give more accurate and better-calibrated mitigated
observables than spending the same calibration shots up front?

## Hypotheses

* **H1 (primary).** After the injected change, mean absolute error of mitigated
  product-probe observables is lower for `sentinel` than for `static`.
  Test: exact one-sided sign-flip test on the post-change per-batch differences
  (static − sentinel), α = 0.05, per session; pooled over sessions for the headline.
* **H2 (no penalty).** Before the change, sentinel − static < 0.005 (mean over
  pre-change batches). Reported with a block-bootstrap CI.
* **H3 (detection).** The detector alarms within 1 batch of τ and not before τ.
* **H4 (coverage).** Post-change coverage of the 95% intervals is closer to 0.95
  for `sentinel` than for `static`.
* **Secondary.** Sentinel vs `periodic4`, `window3`, `forget0.8`,
  `sentinel_noreset`, `unmitigated`: same test as H1, Holm-adjusted within this family.
  Bell-workload error and coverage; pair-model ablation (`sentinel_pair`).
* **Readout model.** Every policy uses the tensored local model (pre-registered
  default, chosen in simulation). The pair-block model is replayed on the same
  data as an ablation.
* **Simulation (H5).** Across the scenarios of `configs/sim_study.json`, sentinel is
  within the CI of the best fixed-parameter baseline in each scenario.

## Hardware design

As in `configs/iqm_free_tier.json`: an IQM square-lattice QPU (see Device), a
6-qubit 2×3 block (layout rule below), 12 batches, shots per circuit fixed by the rule below, 4 sentinel strings, 2 product probes and 1 Bell-pair
circuit per batch, initial calibration block of (2 + 12) sentinel blocks, delay injection
switched on from a hidden batch τ ∈ {5,…,8} drawn from the session seed and
sealed in `injection_sealed.json`. Submission as two packed jobs (below).

**Device.** IQM Garnet or Emerald, whichever is available when the session is
submitted (recorded with the calibration-set ID). **Session 1: IQM Garnet**
(Emerald under unplanned maintenance on 5 Dec 2026).

**Submission.** Two packed jobs (calibration block; all batches in time order,
84 circuits, one shot count); the hidden change is encoded in the circuits.

**Shots rule (fixed before any data).** Shots per circuit = the largest of
200, 175, 150 whose Resonance calculator estimate for the two packed jobs, plus the
injection check (first month) and a 2-credit margin, fits the credits available.
Chosen value: **200**. Calculator estimate (Garnet, 0.50 credits/s): 5.70 +
8.45 = **14.15 credits**; injection check 2.23 credits.

**Layout rule.** The connected 2×3 block with the lowest score (mean readout
error + mean prx error + mean CZ error, from IQM's calibration data on the day,
excluding blocks with a qubit whose T1 is below half the chip median), as
computed by `scripts/pick_layout.py`. Ranking saved in `runs/layout_choice.json`.
Indices / names: **[2, 7, 12, 3, 8, 13] = QB3, QB8, QB13, QB4, QB9, QB14**
(rank 1 of 7 blocks with complete metrics; mean readout error 0.0106, max 0.0163;
mean prx error 0.0004; mean CZ error 0.0030; minimum T1 21.5 µs; calibration
data of 5 Dec 2026, ranking in `runs/layout_choice.json`).
Date and calibration values: 5 Dec 2026 (dashboard screenshot kept with the data).

**Injection rule.** delay_us is the tested value (0, 4, 8 µs) whose mean e1 shift
is closest to 0.10 and below 0.20 (amended before any session data: none of the
tested values fell inside the original 0.08–0.12 window, and an untested
interpolated delay was not used). If 8 µs gives < 0.05, switch to "xx" padding.

Injection check on 5 Dec 2026, IQM Garnet, layout above, 300 shots per circuit,
job 01a2448f-ca0b-7751-85f8-9cf061f002ec:

| delay (µs) | mean e1 | Δe1 vs 0 µs | per qubit e1 (QB3, QB8, QB13, QB4, QB9, QB14) |
|---|---|---|---|
| 0 | 0.0122 | — | 0.007, 0.010, 0.020, 0.007, 0.003, 0.027 |
| 4 | 0.1478 | +0.136 | 0.097, 0.240, 0.080, 0.247, 0.117, 0.107 |
| 8 | 0.2494 | +0.237 | 0.200, 0.353, 0.153, 0.437, 0.167, 0.187 |
| **chosen delay_us** | **4.0** | **+0.136** | expected one-session power ≈ 0.93–0.97 (power study at Δe1 0.12) |


## Analysis

`scripts/analyze_run.py` per session, `scripts/pool_sessions.py` across sessions.
The policies replay the recorded data in time order and never read τ. The sealed
file is opened only by the analysis.

## Sessions planned

Three sessions (Dec 2026, Jan 2027, Feb 2027), each with a new seed. An extra
session without injection, if credits allow, is reported as exploratory.

## Known limitations, stated in advance

* The delay injection changes the effective preparation-plus-measurement map via T1
  decay before readout; it stands in for readout drift.
* The detector's null uses a plug-in reference rate; its false-alarm rate is checked
  in the no-drift simulations (0 / 72 sessions at α = 0.002 in the pilot).
* Hardware power against the tuned window/forgetting baselines is low by design;
  that comparison is made in simulation.
* No TREX arm on the free-tier hardware sessions (cost); TREX is in the simulation.
