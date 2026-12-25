# R1-short: one 16-task session on Rigetti Cepheus-1-108Q (plan)

Committed with its code before the session. `python scripts/verify_freeze_r1_short.py` must print OK.

## Why this replaces docs/PLAN_R1.md
R1 planned two sessions of 88 tasks at the listed price. The eight pilot tasks were charged one
credit (2 US dollars) each, whatever their size, so 17 credits remain and an 88-task session cannot be
run. No R1 session was run and no R1 endpoint was looked at. What is scarce is tasks, not shots
or qubits, so this design uses few tasks, more shots and more blocks.

## Design
* The controller, model, thresholds and 2x3 blocks of the IQM sessions. C = 24, threshold log(24/0.024).
* Two batches. Batch 1 is before the change, batch 2 after it. 1500 shots per circuit; the
  initial calibration has 6000 shots per sentinel. Each batch: four sentinels, one product probe,
  one Bell circuit. 4 + 2 x 6 = 16 tasks.
* Up to nine non-touching blocks in every circuit, chosen once by the rule of R1 from pilot 1
  (`configs/r1_short_layout.json`). Two are shams that never change; the rest change at batch 2.
  Which blocks are shams is drawn from the seed and sealed. At least five must change.
* The change is the rotation of R1, p = 0.08 (pilot 2 measured 0.068 on its rotated blocks).
* Gates G0 to G3 of R1 passed on 25 December 2026, before this plan was written. G2 and G3 were
  measured on the R1 blocks, which overlap these only in part.

## Endpoints
* P1 (confirmatory): one-sided exact sign-flip test over changed blocks, static minus certified
  mean |error| at batch 2 on the 13 product-probe observables, alpha = 0.05. With six changed
  blocks the smallest p is 1/64.
* P2: changed blocks alarmed at batch 2, and blocks (shams included) with a false alarm.
* P3: static minus certified on sham blocks. Secondary: Bell version of P1; coverage.

## What it cannot show
One session on one day; blocks share circuits, so P1 is conditional on that session. The change time
is fixed by the design, not hidden, and with two batches nothing is learned about detection delay or
about false alarms over long runs. The change is synthetic. It tests whether the frozen detector
and recalibration carry over to a second vendor's chip, and only that.

## Power
Simulation with the provider's error rates raised by 1.3, eight blocks (six changed), 20 campaigns per
size: P1 below 0.05 in 100% at p = 0.08 and 0.065, 95% at 0.05; no false alarm in 160 blocks.

## Failures
A task without a result is repeated in its place (one credit is spare). If the session cannot be
finished, whatever was obtained is reported as incomplete and not tested. It is not repeated
because of its result. The analysis runs once.
