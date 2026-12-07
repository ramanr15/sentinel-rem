# Hardware track (to run before submission)

All rounds at most 30 credits, each on its own day. Before each session:
`python scripts/verify_freeze.py` prints OK; balance checked. Primary analysis:
`docs/PLAN_CERTIFIED.md`. Commands: `docs/RUN_E1_E2_E3.md`.

| Round | Sessions | Device | Credits | Answers | Status |
|---|---|---|---|---|---|
| A | E3 live1 (8 h, 20 batches, both controllers online) | Garnet | ~25 | natural drift, live loop, latency | to do |
| B | e1_s09 to e1_s12 | Garnet, new day | ~22 | prospective certified replication, day 2 | to do |
| C | em_s01 to em_s03 | Emerald | ~23 | prospective certified replication, second device | to do |
| D | em_s04, em_s05 | Emerald | ~15 | completes Emerald (p down to 1/32 alone) | to do |
| E | E3 live2 | Garnet, another day | ~25 | natural drift, second day | to do |
| F | e5_s01 to e5_s03 | Garnet | ~28 | one-qubit change at 400 shots | optional |
| G | e6_s01 to e6_s03 | Garnet | ~17 | controlled correlated readout change | optional |

Essential: A to D (about 85 credits). Then E. F and G if credits allow.
After the rounds: run `scripts/analyze_certified.py` on B to D, `scripts/analyze_live.py`
on A and E, `scripts/analyze_run.py` on F and G; update the paper sections marked in
`docs/PAPER_UPDATES_AFTER_HARDWARE.md`.
