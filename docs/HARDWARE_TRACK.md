# Hardware track (to run before submission)

At most 30 credits per round. Before each session: `python scripts/verify_freeze.py`
prints OK, and the balance is checked. Plan: `docs/PLAN_CERTIFIED.md`. Commands:
`docs/RUN_E1_E2_E3.md`.

## Essential

| Round | Sessions | Device | Credits | Stop if balance below | Status |
|---|---|---|---|---|---|
| 1 | e1_s09, s10, s11, s12, s15 | Garnet, day 2 | ~25 | 6 | done 8 Dec |
| 2 | e1_s13, s14 (TREX), s16 | Garnet, day 2 (same day if possible) | ~18 | 7 | done 8 Dec |
| 3 | em_s01, s02, s03, s04 (`docs/RUN_EMERALD.md`; s04 rerun, Deviation 5) | Emerald | ~40 | 12 Dec | done |
| 4 | em_s05, s06, s07, s08 (same four blocks) | Emerald | ~40 | 12 Dec | done |
| 5 | E3 live1: 8 h, a batch every 20 min | Garnet | ~25-29 | stop the run (Ctrl+C) below 2 | done 8 Dec |
| 6 | E3 live2, a different day | Garnet | ~25-29 | same | to do |

Essential total: about 160 credits in six rounds. Sessions not reached in a round move to
the next one; the plan analyses whatever sessions were run.

## Afterwards (exploratory, if credits allow)

| Round | Sessions | Credits |
|---|---|---|
| 7 | coupling check: Proposition 5 patterns with and without a hidden controlled correlated change (`scripts/run_coupling_check.py`, 19 200 shots, 3 jobs) | ~4, done 8 Dec |
| 7b | correlated mitigation: three hidden couplings, coupling-resolved calibration, product probes and Bell pairs; local vs fixed-pair vs selected-pair vs oracle (`scripts/run_correlated_mitigation.py`, 35 100 shots, 4 jobs) | ~6-7 per block, done 8 Dec (blocks E and D) |
| 8 | e7_s01 to s03 (deeper workloads: GHZ and mirror circuits of depth 2 and 4, delay perturbation; block E fixed; plan `docs/PLAN_E7.md`, commands `docs/RUN_E7.md`) | ~6-7 each, ~20, done 9 Dec |
| 9 | e6_s01 to s03 (correlated pair change, both error directions) | ~17 |
| 10 | e5_s01 to s03 (one-qubit change, 400 shots) | ~28 |

After the rounds: `scripts/analyze_certified.py` on rounds 1-4, `scripts/analyze_live.py`
on 5-6, `scripts/run_coupling_check.py --mode analyze` on 7, `scripts/analyze_e7.py` on 8,
`scripts/analyze_run.py` on 9-10; then the paper changes in
`docs/PAPER_UPDATES_AFTER_HARDWARE.md`.

## Programme 2 (after review): `docs/PLAN_HW2.md`, commands in `docs/RUN_HW2.md`

At most 30 credits per round. Before each session: `python scripts/verify_freeze_hw2.py` prints
both OK lines and `python scripts/check_hw2_day.py --device <garnet|emerald>` is pasted to Claude.

| Round | Sessions | Device | Credits | Status |
|---|---|---|---|---|
| H1 | e8_s01 to s04 (preparation check: two readout changes, two preparation changes) | Garnet, block E | ~24 | done 13 Dec |
| H2 | e9_s01, s02 (QAOA); p2_g01, g02 (second calibration period) | Garnet, block E | ~22 | done 13 Dec |
| H3 | p2_g03, g04; p2_m01 | Garnet E; Emerald A | ~20 | done 13 and 16 Dec (p2_m01: device readout fault, docs/DEVIATIONS_HW2.md) |
| H4 | p2_m02, p2_m03 | Emerald B, C | ~20 | done 13 Dec (p2_m02 under the earlier calibration set) |
| H5 | p2_m04 | Emerald D | ~10 | done 13 Dec |
| H6 | e10_s01, e10_s02 (localized two-sided change, 400 shots) | Garnet, block E | ~20 | done 12-13 Dec |
| H7 | e10_s03; e11_s01, e11_s02 (correlated pair change) | Garnet, block E | ~22 | done 13 Dec |
| H8 | e11_s03; e12_s01 to s03 (state-dependent change) | Garnet, block E | ~24 | done 13 Dec |

## Programme 3: `docs/PLAN_HW3.md`, commands in `docs/RUN_HW3.md`

At most 30 credits per round. Push the plan before the first session.

| Round | Sessions | Device | Credits | Status |
|---|---|---|---|---|
| H9 | e14_g01 to g04 (QAOA) | Garnet, block E | ~24 | to do |
| H10 | e14_m01, m02 (QAOA) | Emerald, blocks C and D | ~22 | to do |
| H11 | check_mcm test job; e15_s01 to s03 (mid-circuit measurement) | Garnet, block E | ~19 | to do |
| H12 | e13_live_a (natural drift, 4 h) | Garnet, block E | ~21 | to do |
| H13 | e13_live_b (natural drift, 4 h, another day) | Garnet, block E | ~21 | to do |

## Reruns: `docs/PLAN_RERUNS.md`, commands in `docs/RUN_RERUNS.md`

Six sessions without a verified submission check are rerun with identical designs and seeds,
and every submission goes through `scripts/run_guarded.py`.

| Round | Sessions | Device | Credits | Status |
|---|---|---|---|---|
| R1 | e10_s01r, e10_s02r | Garnet, block E | ~20 | done 22 Dec |
| R2 | p2_m02r (B), p2_m03r (C) | Emerald | ~20 | to do |
| R3 | p2_m01r (A), p2_m04r (D) | Emerald | ~20 | to do |
| R4 | e14_m02 (D) | Emerald | ~11 | to do |

