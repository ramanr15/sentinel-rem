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
