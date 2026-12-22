# Plan: reruns of sessions without a verified submission check

Frozen with `scripts/verify_freeze_reruns.py --write` and pushed before any rerun is
submitted. Commands are in `docs/RUN_RERUNS.md`.

## Why

`docs/PLAN_HW2.md` and `docs/PLAN_HW3.md` require a day check before every session. The check
must show the session's block usable under the live calibration set and, for second-period
(p2) sessions, a set other than the earlier period's. An audit of the logged day checks
(`scripts/audit_submission_checks.py`, output in `results/submission_audit.json`) found six
sessions with no passing check under the calibration set they ran on:

| Session | Calibration set | Problem |
|---|---|---|
| e10_s01, e10_s02 | a013d180 | no day check logged under this set |
| p2_m01 | 16766f7d | no day check logged; block A had failed to compile earlier the same morning |
| p2_m02 | b578d9a8 | no day check logged, and it is the earlier period's set |
| p2_m03, p2_m04 | c4624b70 | no day check logged under this set |

The rule was applied to every session of programmes 2 and 3 alike. It depends only on the
logs and the calibration sets, never on a session's result. Four of the six flagged sessions
had come out in favour of the certified configuration. Every session that passed the rule
stands as it is, whatever its result; none of them is rerun.

We state plainly that the audit was carried out after the results of these sessions were
known. The reruns themselves are prospective: their designs are fixed here, before any rerun
data exist.

## Design

Each rerun repeats its original's design exactly, with the same seed, hence the same hidden
change batch and hidden target, on the same block. The configs are `configs/<session>r.json`
and the runs are `runs/<device>_<session>r`.

Every rerun, and the pending e14_m02, is submitted only through `scripts/run_guarded.py`.
Right before submission it reads the live calibration set, checks that the block is a
candidate with readout error at most 0.04, and for p2 sessions checks that the set is new. It
writes `submission_check.json` into the run folder, and it refuses to submit if any check
fails.

## Analysis

* **Primary.** The frozen analyses with the reruns substituted
  (`scripts/analyze_reruns.py period2` and `local`), followed by the clustered summary.
* **Secondary.** The original results with the unverified sessions, as already reported, so
  that a reader can see both.
* **In the paper.** The audit, the rule and the substitution are stated in full.

## Rounds, credits and stop rules

| Round | Sessions | Device | Credits |
|---|---|---|---|
| R1 | e10_s01r, e10_s02r | Garnet, block E | ~20 |
| R2 | p2_m02r (block B), p2_m03r (block C) | Emerald | ~20 |
| R3 | p2_m01r (block A), p2_m04r (block D) | Emerald | ~20 |
| R4 | e14_m02 (block D), from docs/PLAN_HW3.md | Emerald | ~11 |

About 71 credits in all.

**When the guard refuses a block.** The session waits for a day when the block is usable.
After seven days counted from the first refusal, a deviation recorded in
`docs/DEVIATIONS_HW2.md` (for p2 and e10) or `docs/DEVIATIONS_HW3.md` (for e14_m02), before
submission, moves it to the day's best usable block. For e14_m02, the seven days count from
its first failed check on 17 December.

**Other failures.** As in the earlier plans: never resubmit a single failed job; move a
partial run to `runs/aborted/` and re-run the whole session with the same seed.
