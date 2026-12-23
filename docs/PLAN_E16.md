# E16: channel-local restarts on a one-qubit change (plan)

Committed, with the code it names, before any of its sessions is submitted.
`python scripts/verify_freeze_e16.py` must print OK before each session and before the analysis.

## Question
Corollary 3.2 (manuscript) proves a false-alarm bound for restarts confined to the channels
that alarmed, and simulation (scripts/method_comparison.py) shows they keep the bank's memory
of unchanged channels. The prospective sessions so far changed every qubit of a block at once.
E16 asks, on hardware, whether the certified controller with channel-local restarts
identifies which qubit changed and corrects it, when only one qubit's channel changes.

## Design
* Five sessions: configs `e16_g01`, `e16_g02` (Garnet block E, on two different days),
  `e16_m01`, `e16_m02`, `e16_m03` (Emerald blocks B, C, D). Six qubits, T = 12 batches, 200
  shots per circuit, initial block 2 batches, product probes and Bell pairs, as E1.
* Change: an 8 us pre-measurement delay on ONE qubit, drawn from the session seed and sealed in
  `injection_sealed.json` with the change batch (existing frozen option
  `inject.qubits = "hidden_one"`). 8 us rather than 4 us so that the one-qubit change in
  P(0|1) is in the range the certified detector catches within a few batches at 200 shots
  (simulated design chart: a change of 0.08 caught within seven batches in at least 99.75% of
  sessions at every size).
* Acquisition: frozen `scripts/run_hardware.py` through `scripts/run_guarded.py` (block usable
  under the live calibration set, checked at submission).
* Controllers replayed on the same counts: static (equal budget), the certified controller with
  block restarts (frozen), and the certified controller with channel-local restarts
  (`src/sentinel_rem/local_restart.py`, new; it subclasses the frozen controller and changes no
  frozen file). Analysis: `scripts/analyze_e16.py`, run once on all sessions.

## Endpoints (session is the unit)
* L1 (confirmatory, identification): sessions whose first channel-local alarm at or after the
  change names exactly one qubit, the sealed one; one-sided exact binomial test against 1/6.
  With five sessions, five identified gives p = 1.3e-4, four gives p = 3.3e-3.
* L2 (secondary, correction): one-sided exact sign-flip test, static minus channel-local
  certified, post-change mean |error| of the product-probe observables (smallest p = 1/32).
* L3 (descriptive): block-restart minus channel-local error; not expected to differ much with
  a single change per session.
* L4 (descriptive): alarms before the change (false alarms), delays, missed changes, both arms.

## Rules
* A session that fails to return is rerun whole with the same seed; never a single job.
* A session whose block is not usable at submission is not submitted (the guard refuses).
* Results are reported whatever they are, including a failed identification.
* Do not open `injection_sealed.json`; only the analysis script reads it.
