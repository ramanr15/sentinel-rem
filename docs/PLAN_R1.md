# R1: second-provider replication on Rigetti Cepheus-1-108Q (plan)

Committed, with the code it names, before any session is submitted.
`python scripts/verify_freeze_r1.py` must print OK before each session and before the analysis.

## Question
Every hardware result so far comes from one provider (IQM). Does the frozen certified controller
reduce post-change error, without false alarms, on another vendor's chip and software stack?

## Device and route
Rigetti Cepheus-1-108Q (superconducting, square lattice, twelve 9-qubit chiplets) through Open
Quantum. The controller, thresholds, workloads, batches and shots are those of the IQM sessions:
six-qubit 2x3 blocks, T = 12, 200 shots per circuit, four sentinels, two product probes, Bell
pairs, C = 24 channels, threshold log(24/0.024).

## What differs from the IQM sessions, and why
1. **The change.** The public documentation of this route describes no delay instruction, so the
   change is a rotation by eps just before measurement, p = sin^2(eps/2) = 0.08 on all six
   qubits. For the circuits used its outcome distribution is exactly that of independent
   symmetric bit flips (tests/test_rigetti.py). It is synthetic: it tests the detector and the
   recalibration on another device's counts, not a physical relaxation drift.
2. **Several blocks share each circuit.** Six separate, non-touching blocks per session. Four
   change, each at its own hidden batch; two are shams that never change. Which is which is
   drawn from the seed and sealed.
3. **Tasks run one after another**, not packed into one job.

## Gates (small paid checks; no session is submitted if one fails)
* G0: a program on named physical qubits is accepted, and the bit order is clear.
* G1: per-qubit readout errors repeat between two separate rounds, correlation of the logs of at
  least 0.8. Failure means the platform moves qubits between tasks and the design is invalid.
* G2: the rotation raises the error of the rotated blocks by 0.5 to 1.5 times the planned 0.08,
  and that of the others by at most 0.02 in size.
* G3: median <ZZ> of the Bell pairs of at least 0.6.
Pilot data are used for these gates and for choosing blocks only, never in the analysis.

## Blocks
Chosen once from the pilot by `choose_blocks` (no qubit above 0.12 mean readout error, block mean
at most 0.06, no shared qubits between any two blocks, no touching blocks within a session) and
committed as `configs/r1_layouts.json` before session 1. If fewer than six fit, a session keeps
at least three changed blocks and one sham.

## Sessions
`r1_s01` and `r1_s02`, on different days, with different blocks. If blocks have degraded by the
day of a session, the session still counts.

## Endpoints
* P1 (confirmatory): one-sided exact sign-flip test, over changed blocks, of static minus
  certified post-change mean |error| on the 13 product-probe observables; alpha = 0.05. With
  eight blocks the smallest p is 1/256.
* P2: blocks, shams included, with an alarm before any change; Clopper-Pearson interval.
* P3: detection delay and missed changes.
* P4: static minus certified on sham blocks.
* Secondary: the Bell version of P1; interval coverage; the P1 difference by session.
**Unit.** Blocks of one session share its circuits and its hour, so they are not independent
devices. P1 is conditional on the two sessions. The session means are reported beside it, and
no p-value is claimed at session level (two sessions).

## Power
`scripts/power_rigetti.py`, 20 simulated campaigns per size, invented readout errors with a median
near the published 3%: P1 is below 0.05 in 95% of campaigns at p = 0.08 (85% at 0.06, 15% at
0.04). No false alarm in 160 changed or 80 sham blocks at each size.

## Failures, stopping, reporting
* A task that returns no result is repeated in its place, before the next one is sent.
* A session that cannot be finished within 24 hours of its first task is discarded whole, reported,
  and rerun with the same seed if credits allow.
* No session is repeated because of its result. Failed gates and all outcomes are reported.
* `scripts/run_rigetti.py` only transports circuits and is not hashed; any change to it after
  freezing is listed in `docs/DEVIATIONS_R1.md`.
* The analysis runs once, after both sessions. With one session only, P1 is reported as
  descriptive.
