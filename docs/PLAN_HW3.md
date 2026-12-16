# Plan: third hardware programme (E13 natural drift, E14 QAOA, E15 mid-circuit measurement)

Frozen with `scripts/verify_freeze_hw3.py --write` before any of these sessions. **This plan
must be committed and pushed before the first session is submitted** (see deviation 1 of
`docs/DEVIATIONS_HW2.md`). Commands are in `docs/RUN_HW3.md`.

The programme answers the three hardware requests that remain after review:

* **E13.** Does SENTINEL change accuracy under natural drift, with enough shots to tell?
* **E14.** Does the QAOA gain hold over more sessions and on both devices?
* **E15.** How does the controller respond to a physically different stimulus of the readout
  chain, rather than relaxation or a gate-applied flip?

Unless stated otherwise, everything is as in `docs/PLAN_CERTIFIED.md` and
`docs/PLAN_HW2.md`:

* the certified configuration, with the policy block of `configs/e1_s09.json`;
* T = 12 batches and two calibration blocks;
* a hidden change batch drawn from the seed and sealed;
* the frozen package.

## Sessions

| Session | Device, block | Change | Shots | Script |
|---|---|---|---|---|
| e14_g01–g04 | Garnet, E | 4, 2, 4, 2 µs delay from a hidden batch | 200; two QAOA copies per batch | run_hw2.py |
| e14_m01, m02 | Emerald, C and D (layouts of em_s03, em_s04) | 4, 2 µs delay | as above | run_hw2.py |
| e15_s01–s03 | Garnet, E | hidden spectator measured mid-circuit before readout, from a hidden batch | 200 | run_hw3.py |
| e13_live_a, b | Garnet, E | none; one job every 20 min for 4 h, on two different days | sentinels 200; 4 product probes and 1 Bell circuit at 1000 | run_live.py (frozen) |

## E14: QAOA on more sessions and both devices

The E9 design is unchanged: depth-one QAOA for MaxCut on the block's coupling graph, two
copies per batch, with angles fixed at the noiseless optimum. Each Emerald block is a 2×3
grid like Garnet block E, so the same seven-edge graph applies.

* **Q1 (primary, confirmatory).** Across the six new sessions, is the post-change mean
  absolute error of the cut value lower for the certified configuration than for static
  calibration? This uses a one-sided exact sign-flip test; the smallest p is 1/64. Success
  is p ≤ 0.05.
* **Q2 (secondary).** The same test over all eight QAOA sessions, including E9's two, which
  were already seen.
* **Reported without a test:** results by device; approximation ratios; coverage of the
  readout-model intervals; error on the 13 observables.

## E15: a mid-circuit measurement as the stimulus

**Design.** From the hidden batch on, every circuit measures one hidden spectator qubit u an
extra time, just before the final readout, into a separate classical bit. All observables are
Z-type, so their ideal values do not change.

**What can change, and how the analysis tells the causes apart:**

* measurement-induced transitions on u;
* readout crosstalk on u's neighbours;
* extra relaxation, because every qubit idles while u is read.

Idling raises P(0|1) on all qubits alike. Effects from the measurement concentrate on u and
its neighbours, and they can raise P(1|0), which relaxation cannot.

**Prerequisite.** `scripts/check_mcm.py --device garnet --run` (about 1 credit) must pass on
the day: 80% or more of shots with mid = 1 and the final qubit at 0. If it fails, E15 is
not run, and that is recorded.

**Questions:**

* **M1.** The certified detector alarms within six batches of the change.
* **M2.** On the product-probe observables touching u, the certified configuration has
  lower post-change error than static calibration.
* **M3.** No alarm before the change.

**Reported without a pre-set decision:** the change from pre to post of P(1|0) and P(0|1) for
u, for its neighbours and for the other qubits.

With three sessions, E15 is exploratory; the smallest p is 1/8. If the stimulus turns out to
be too small to detect, that is reported as the result.

## E13: natural drift, with enough shots to measure accuracy

**Design.** Two four-hour runs on different days, with no injected change. Each is one job
every 20 minutes, using the frozen `scripts/run_live.py`. The four product probes and the
Bell circuit get 1000 shots each, five times the earlier live run, so that a difference of
about 0.005 in mean error is resolvable.

**Questions** (`scripts/analyze_hw3.py live`), all descriptive, since two runs cannot give a
test:

* **N1.** In each run, the mean error over all batches of the certified configuration
  against static calibration, on product probes and Bell pairs.
* **N2.** The slope of static-minus-certified error against batch index; a positive slope
  means static calibration grows staler.
* **N3.** The alarms, against the provider calibration sets seen during the run.

If no natural change occurs in a run, we expect no difference, and the paper will say so.

## Rounds, credits and stop rules

Each round is at most 30 credits. The estimates come from earlier sessions:

* a Garnet session of 32,800 shots costs about 6 credits, an Emerald session about 11;
* a live job costs about 1 credit of overhead plus its shots, about 1.6 credits for these
  5,800-shot jobs, so 13 jobs make about 21.

| Round | Sessions | Device | Credits |
|---|---|---|---|
| H9 | e14_g01, e14_g02, e14_g03, e14_g04 | Garnet | ~24 |
| H10 | e14_m01, e14_m02 | Emerald | ~22 |
| H11 | check_mcm (test job), e15_s01, e15_s02, e15_s03 | Garnet | ~19 |
| H12 | e13_live_a (4 h) | Garnet | ~21 |
| H13 | e13_live_b (4 h, another day) | Garnet | ~21 |

The programme comes to about 107 credits; allow 100 to 115.

**Before each session:**

* `scripts/verify_freeze_hw3.py` prints its OK lines;
* `scripts/check_hw2_day.py` shows the block usable;
* the balance covers the calculator cost plus 2.

**Stop rules:**

* **A job fails.** Never resubmit the single job. Move the partial run to `runs/aborted/`,
  record it, and re-run the whole session with the same seed.
* **A live run is interrupted.** Run the same command again; it resumes.
* **Credits run low during a live run.** If the balance falls below 2, stop with Ctrl+C. The
  batches recorded so far are analysed as they are.
* **A block is unusable.** Its sessions wait for a day when it is usable. After seven days,
  a deviation recorded in `docs/DEVIATIONS_HW3.md` before submission moves them to the day's
  best block.
* **A session runs under a fault that breaks A3.** That is, any calibration rate above 0.5.
  The session is reported, and analysed both with and without it.

## Deviations

Recorded in `docs/DEVIATIONS_HW3.md`, never in this file.
