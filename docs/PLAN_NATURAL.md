# Plan: natural drift, tested in advance (no induced change)

This plan, its configs and its analysis must be frozen (`scripts/verify_freeze_natural.py`) and **pushed
before the first session is submitted**.

## Why, and what we already know
* E13 (23 and 24 December): two four-hour runs *inside one provider calibration set* showed no gain. We
  expect none there, and do not repeat it.
* *Across* provider recalibrations the recorded sessions show a gain that grows with the age of the
  carried calibration (`scripts/carried_age.py`, post hoc, 41 sessions, per-batch error, median gain of
  the controller): 0.0006 one set back, 0.0018 two, 0.0069 three, 0.0093 four.
So drift is tested here across recalibrations, against a calibration of two ages. The design was chosen
after seeing those data. The test sessions are new.

## Sessions
Twelve: na_g01 to na_g08 on Garnet E (qubits 5, 10, 15, 6, 11, 16) and na_m01 to na_m04 on Emerald B (11, 19,
27, 12, 20, 28). Each: calibration block of 4 sentinels at 2,000 shots, then 8 batches of 4 sentinels, 6
product probes and 1 Bell circuit at 200 shots (25,600 shots, two jobs). **No induced change.** Seeds are in the configs.

The unit is one provider calibration set: one session per set, never a set used before in the
programme or by its December references. The December references are fixed now:

| Device | "Old" calibration | "Previous" calibration of the first session |
|---|---|---|
| Garnet | garnet_e1_s16 (8 Dec, set 71340e4b, last confirmatory session) | garnet_e13_live_b (24 Dec, set 092df1e6) |
| Emerald | emerald_em_s06 (12 Dec, set b578d9a8, last confirmatory session) | emerald_e16_m03b (24 Dec, set 09e67ddd) |

From the second session on, "previous" is the session before it on the same device.

## Arms (same counts)
* **Carried**: static calibration from the old or the previous session.
* **Controller**: pooled certified test (alpha 0.024, fresh restart), started from 400 shots per sentinel of
  the same carried calibration; the bank is cleared only if at least three of the twelve channels
  cross together. This is the configuration the article recommends.
* **Fresh**: static calibration from the session's own block. It equals the rule "recalibrate whenever the
  calibration-set identifier changes".
* **Bank, no test**; the pooled controller that clears on every alarm; the plug-in controller.

## Endpoints
Error of a session: for each of the 78 product-probe observables the signed error is averaged over the
eight batches, then the mean absolute value is taken.
1. **H1 (confirmatory).** Old carried minus controller, one-sided exact sign-flip test over sessions, 0.05.
2. **H2 (confirmatory, tested only if H1 passes).** The same with the previous calibration, 0.05. The fixed
   order keeps the chance of any false claim at 0.05.
3. Secondary: does the alarm mark the costly calibrations? Extra error (carried minus fresh) in sessions with
   and without a certified alarm, one-sided permutation test, reported with its size whatever the p.
4. Descriptive: controller against fresh, against the bank without a test; the per-batch metric of the
   article; the Bell circuit; the plug-in and one-shot Fisher alarms with the recalibrations each asks for.

We expect the controller **not** to beat the fresh arm, and will say so.

## Power (`scripts/analyze_natural.py --simulate`)
Synthetic sessions at the flip rates recorded in December under 9 Garnet and 3 Emerald sets, drawn at random.
Forty campaigns each: H1 and H2 both passed in 40 of 40, also without December's most extreme Garnet set
(092df1e6). With no drift at all H1 passed in 3 of 40 and H2 in 1 of 40, compatible with 5%. The alarm
endpoint reached p < 0.05 in 78 to 95%.
These figures are optimistic, because random draws make consecutive sets differ more than they did in
December. Resampling the recorded pairs instead (one per set) gives 0.95 for H2 with 12 sessions, 0.75 with 8, and
close to 1 for H1. If the provider's recalibrations change little in January, H2 can fail, and we will report it.

## Rules
* `scripts/run_natural.py` checks freeze, order, calibration set and block before every submission.
* Exactly 12 sessions. No endpoint is computed before the last one; the analysis runs once.
* A session is replaced once, with the same config, only for a technical reason: a failed or missing job, or two
  calibration sets inside the session. The first copy moves to `runs/aborted/`. A result is never a reason.
* When both devices can run but credits allow one session, Garnet goes first.
* Cut-off 31 January 2027. If fewer than 12 are complete, `--final` analyses what exists, states the
  number and the lower power.
* Deviations go to `docs/DEVIATIONS_NATURAL.md` on the day they happen.

## Limits
Two devices of one provider, one block each. All H1 units share one old calibration per device, so H1 says that
*these* calibrations aged, not that any would. Sessions follow each other in time, so neighbouring sets may
be related.
