# Hardware track (to run before submission)

At most 30 credits per round. Before each session: `python scripts/verify_freeze.py`
prints OK, and the balance is checked. Plan: `docs/PLAN_CERTIFIED.md`. Commands:
`docs/RUN_E1_E2_E3.md`.

## Essential

| Round | Sessions | Device | Credits | Stop if balance below | Status |
|---|---|---|---|---|---|
| 1 | e1_s09, s10, s11, s12, s15 | Garnet, day 2 | ~25 | 6 | done 8 Dec |
| 2 | e1_s13, s14 (TREX), s16 | Garnet, day 2 (same day if possible) | ~18 | 7 | done 8 Dec |
| 3 | em_s01, s02, s03, s04 | Emerald | ~30 | 9 | to do |
| 4 | em_s05, s06, s07, s08 | Emerald | ~30 | 9 | to do |
| 5 | E3 live1: 8 h, a batch every 20 min | Garnet | ~25-29 | stop the run (Ctrl+C) below 2 | to do |
| 6 | E3 live2, a different day | Garnet | ~25-29 | same | to do |

Essential total: about 160 credits in six rounds. Sessions not reached in a round move to
the next one; the plan analyses whatever sessions were run.

## Afterwards (exploratory, if credits allow)

| Round | Sessions | Credits |
|---|---|---|
| 7 | e5_s01 to s03 (one-qubit change, 400 shots) | ~28 |
| 8 | e6_s01 to s03 (correlated pair change) | ~17 |

After the rounds: `scripts/analyze_certified.py` on rounds 1-4, `scripts/analyze_live.py`
on 5-6, `scripts/analyze_run.py` on 7-8; then the paper changes in
`docs/PAPER_UPDATES_AFTER_HARDWARE.md`.
