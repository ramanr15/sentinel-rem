# Prospective replication with the certified configuration (frozen 7 December 2026)

Committed, with the code it names, before any of its sessions is submitted.
`python scripts/verify_freeze.py` must print "OK" before each session and before the
analysis; the hashes are in `docs/FREEZE.json`. Tag the commit `freeze-certified-v1`.

## What is frozen

* Controller (primary): `sentinel_certified` in `sentinel_rem.policies.default_policies`:
  `Sentinel(detector="exact", reset_mode="fresh", split_circuits=True, alpha_run=0.024,
  bank_restart="shrink:0.5")`, bank lambdas (1, 0.9, 0.7, 0.4), fixed share 0.05,
  prior 0.5, local readout model. One detector channel per (sentinel circuit, qubit);
  threshold log(4n / 0.024) = log(1000) for n = 6. Fresh restart: the alarm batch is
  dropped from the detector; the bank restarts from it at half weight (partial discard,
  chosen in simulation before any data of this plan: results/restart_bias).
* Controller (secondary): the pre-registered `sentinel` (plug-in Shiryaev-Roberts,
  alpha = 0.002, alarm-batch restart, pooled channels).
* Session protocol: as E1 (docs/PLAN_E1_E2_E3.md); configs `e1_s09` to `e1_s12` (IQM
  Garnet, a day other than 6 December 2026) and `em_s01` to `em_s05` (IQM Emerald).
* Analysis: `scripts/analyze_certified.py`, run once on all sessions of this plan.
* Layout on Garnet: blocks sharing at most two qubits with blocks C and D of 6 December:
  `pick_layout.py --save --exclude-block 8,9,10,13,14,15 --exclude-block 8,9,13,14,17,18
  --max-overlap 2`; s11 and s12 additionally exclude the block of s09 the same way. The
  day must have a provider calibration identifier different from 6 December's (recorded
  in jobs.json); if it is the same, the sessions still run and this is reported.
* Thresholds (n = 6, four sentinels): certified log(24 / 0.024) = 6.91; plug-in
  log(12 / 0.002) = 8.70 (paper, Table "Detector configurations").

## Endpoints (session is the unit)

* P1 (confirmatory): one-sided exact sign-flip test of static minus certified, post-change
  mean |error| of the 13 product-probe observables, over all sessions run under this plan
  (nine planned; smallest attainable p = 1/512), alpha = 0.05. Per-device win counts are
  descriptive; on Emerald alone (five sessions) the smallest p is 1/32.
* P2: number of sessions in which the certified detector alarms before the hidden change,
  with a Clopper-Pearson interval. The bound of Proposition 3 is 0.024 per segment.
* P3: detection delay of the certified detector; changes missed by the end of the session.
* P4: pooled post-change coverage of the 95% intervals per workload, bootstrap over
  post-change batches.
* Secondary: P1 to P4 for the plug-in controller; Bell-pair version of P1.

## Live runs (E3)

`scripts/run_live.py` runs both controllers online, one job per batch, and logs turnaround,
controller and mitigation time, provider calibration identifiers, and both detectors'
alarms. Natural drift has no known change time, so E3 is descriptive: alarms are compared
with changes of the calibration identifier and of the provider's readout metrics.

## Amendment, 8 December 2026 (before any session of this plan was submitted)

The replication is enlarged now that the credit budget allows it. Sessions: `e1_s09` to
`e1_s16` on IQM Garnet (s13 and s14 with the budget-matched TREX arm) and `em_s01` to
`em_s08` on IQM Emerald, sixteen in all. P1 (confirmatory) is the one-sided exact
sign-flip test over all sixteen sessions (smallest p = 1/65536). Garnet day 2 alone and
Emerald alone (eight each, smallest p = 1/256 each) are reported as secondary tests,
Holm-corrected together with the plug-in controller's P1. TREX: static minus certified
and TREX minus certified in s13 and s14, descriptive, pooled with E1 s03 and s04. The live
runs use one batch every 20 minutes for 8 hours (T = 24). The frozen code is unchanged.

## Stopping and deviations

Sessions that fail to return are rerun with the same seed. Fewer than nine sessions are
analysed as run, and reported as such. Any deviation is appended below with its reason.

1. 7 December 2026, before any session of this plan was submitted: the provider reported
   no CZ fidelity for 15 Garnet couplings, so no block passing the overlap rule had complete
   metrics. Layouts are ranked with `--allow-missing-cz`: a missing CZ error is replaced by
   the median of the reported ones. Readout and single-qubit metrics are still required.
   The number of couplings without a reported CZ fidelity is saved with each layout.

2. 8 December 2026, before any session of this plan was submitted: with the overlap and
   T1 rules, `pick_layout.py` found one admissible Garnet block, QB6, QB7, QB11, QB12,
   QB16, QB17 (layout [5, 10, 15, 6, 11, 16]; two qubits, QB11 and QB16, shared with block C and
   none with block D; complete CZ metrics). Excluding it for s11 and s12, as the
   plan asked, leaves no block, so all Garnet day-2 sessions (s09 to s16) use this block.
   The two-block requirement for day 2 is dropped; block E, with day and device, is
   reported as its own group.

3. 8 December 2026, after round 1 (s09-s12, s15) was collected and before any outcome was
   computed: `run_hardware.py` did not save the provider calibration-set identifier with each
   job. It was recovered afterwards by job ID with `scripts/fetch_calibration_ids.py` (not
   frozen; it reads job metadata only). Day-2 Garnet sessions report calibration set
   71340e4b-fd00-41bd-aa9d-0ce56ebaa3ea. The provider no longer holds the 6 December jobs,
   so the day-1 identifier is unavailable; the day split rests on submission times instead.
   These are provider-side: IQM job IDs are UUIDv7, whose first 48 bits are the submission
   time in ms. Day-1 IDs decode to 6 December 2026, 11:05-11:38 IST; round 2 (s13, s14, s16)
   to 8 December. Round 2 also reports calibration set 71340e4b-fd00-41bd-aa9d-0ce56ebaa3ea.
