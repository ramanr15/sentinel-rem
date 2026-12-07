# Analysis plan: experiments E1, E2 and E3

Committed to the repository before any of these sessions is submitted. Method
parameters are frozen as in S1–S6 (`configs/iqm_free_tier.json`, `policy` block). Each
session uses the 2×3 block ranked first by `scripts/pick_layout.py --save` on its day;
the chosen layout is committed before submission. S1–S6 are not part of any test below.

## E1: confirmatory replication (8 sessions, `configs/e1_s01.json` … `e1_s08.json`)

* Design: as S1 (12 batches, 4 sentinels, 2 product probes, 1 Bell circuit, 200 shots),
  pre-measurement delay on every qubit from a hidden batch τ ∈ {5,…,8}. Delay 4 µs in
  s01, s03, s05, s07 and 2 µs in s02, s04, s06, s08. s03 and s04 include a
  budget-matched TREX arm. All sessions run on IQM Garnet, spread over at least two
  rounds on different days and at least two blocks.
* **Primary endpoint.** For each session, the mean over post-change batches of the
  per-batch mean absolute error of the 13 product-probe observables, for static
  calibration and for SENTINEL. The unit of analysis is the session.
* **Confirmatory test.** One-sided exact sign-flip test on the eight session-level
  differences static − SENTINEL (all 2^8 sign patterns), α = 0.05. Smallest attainable
  p = 1/256. If fewer than eight sessions complete, the test uses those that did and the
  shortfall is reported.
* **Power** (sign-flip on 8 session means, simulated from the S1–S6 session effects):
  0.99 if 2 µs changes give half the 4 µs effect (0.043 and 0.021, SD 0.017); 0.84 if
  the 2 µs effect is a quarter (0.010, SD 0.02); 0.57 in a pessimistic case (0.03 and
  0.01, SD 0.025).
* **Secondary (Holm within the family).** Same test for: SENTINEL vs window 3 + alarm,
  window 3, fixed forgetting 0.8, periodic; Bell workload vs static; TREX vs SENTINEL in
  the two TREX sessions. Detection delay and pre-change false alarms for both
  detectors. Post-change coverage with batch-cluster bootstrap intervals.
* Batch-level p-values are descriptive only.

## E2: localized change (3 sessions, `configs/e2_s01.json` … `e2_s03.json`)

* From a hidden batch, every circuit is also run as a "#flip" copy with an X gate on one
  hidden qubit just before readout, taking 10% of that circuit's shots (180 + 20). The
  merged counts see that one qubit's assignment channel change (P(0|1) and P(1|0) both
  rise by about 0.1); no other qubit is affected. The qubit is drawn from the seed and
  sealed. This is a synthetic, localized change of the assignment channel, not a
  physical drift mechanism, and is reported as such.
* **Primary endpoint.** Post-change mean absolute error of the product-probe observables
  whose support contains the hidden qubit; exact one-sided sign-flip test of
  static − SENTINEL per session (descriptive) and the session-level sign test across the
  three sessions (minimum p = 1/8, reported as exploratory).
* **Secondary.** Detection delay of both detectors; whether alarms occur only after τ;
  error on the observables not touching the hidden qubit (expected: no difference).

## E3: live sessions without injected drift (2 runs, `configs/e3_live1.json`, `e3_live2.json`)

* One job per batch, a batch every 24 minutes for 8 hours (20 batches), submitted by
  `scripts/run_live.py`, which updates the controller as each batch returns. Each batch
  records submission and return times, the job's calibration-set id and the provider's
  readout error and T1 for the six qubits. The two runs are on different days.
* **Questions (descriptive; no hypothesis test is claimed).**
  1. False alarms per hour of both detectors, counting as false any alarm not within one
     batch of a change of calibration-set id.
  2. Whether alarms coincide with provider recalibrations (changes of calibration-set id).
  3. Whether static error grows with hours since calibration while SENTINEL's does not
     (slopes of error against time, with 95% intervals).
  4. Turnaround time per batch and controller processing time.

## Rounds (each at most 30 credits)

| Round | Sessions | Estimated credits |
|---|---|---|
| 1 | E1 s01, s02, s05, s06; E2 s01 | about 26 |
| 2 | E1 s03, s04 (TREX), s07, s08 | about 23, plus repeats if a job fails |
| 3 | E3 live1 | about 21-25 |
| 4 (optional) | E3 live2, or E2 s02 and s03 | about 21-25, or about 11 |

The E1 confirmatory test is run once all eight E1 sessions are in (after round 2). If a
round ends with fewer sessions than planned because of cost, the remaining sessions move
to the next round; the plan itself does not change.

## Reporting

All sessions submitted are reported, including failed or incomplete ones. Deviations
from this plan are listed in a section appended to this file after the sessions.

## Deviations and outcome (rounds 1 and 2, 6 December 2026)

Deviations from the plan above:

1. All eight E1 sessions ran on one day (6 December), in two rounds about 20 minutes
   apart, not on two different days. To keep some independence between the rounds,
   round 2 excluded the round 1 block (`pick_layout.py --exclude-block`, an option added
   for this purpose before round 2 was submitted). Round 1 (s01, s02, s05, s06; E2 s01)
   used QB9, QB10, QB11, QB14, QB15, QB16. Round 2 (s03, s04, s07, s08; E2 s02) used
   QB9, QB14, QB18, QB10, QB15, QB19. Garnet has no 2x3 block disjoint from the first.
2. E2 s02 ran in round 2 rather than round 4. E2 s03 and both E3 runs are still to run.
3. `injection_sealed.json` holds the SHA-256 of the change batch alone, so it is not a
   hiding commitment. The change batch and the hidden qubit are fixed by the seed in each
   config, and the configs were on GitHub before each session was submitted; that is the
   commitment.

Outcome of the confirmatory test (product-probe endpoint, static minus SENTINEL, eight
session means): all eight differences positive, exact one-sided sign-flip p = 1/256 =
0.0039. Results are in `results/e1/`.

E2 (three sessions, exploratory): the alarm fired in the change batch in all three, with
no false alarms. Post-change error on the observables touching the hidden qubit, static
against SENTINEL: 0.119 vs 0.064 (s01), 0.089 vs 0.101 (s02), 0.068 vs 0.065 (s03);
session-level sign-flip p = 3/8. Observables not touching the hidden qubit differed by
at most 0.0015 in every session. On the hidden qubit SENTINEL halved the bias of the
post-change estimates in all three sessions (0.110 to 0.054, 0.071 to 0.031, 0.042 to
0.027), but inverting the larger flip rate widened their batch-to-batch spread by about
a quarter; in s02 the spread outweighed the bias and the mean absolute error rose.
