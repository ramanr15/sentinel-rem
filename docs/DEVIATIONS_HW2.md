# Deviations from docs/PLAN_HW2.md

`docs/PLAN_HW2.md` is hashed in `docs/FREEZE_HW2.json`, so deviations are recorded here.

## 1. E10–E12 ran before the plan was pushed

The plan, configs and code were frozen on 12 December 2026 (`docs/FREEZE_HW2.json`), and the
session files were handed over at about 17:20 IST that day. The nine E10–E12 sessions ran
between 17:34 on 12 December and 09:37 on 13 December. The commit that publishes the plan
(f155745) came at 09:58 on 13 December, after their data had been pushed.

The public record therefore does not show the E10–E12 plan as existing before their data.
`scripts/verify_freeze_hw2.py` confirms that the plan, configs and code in that commit are
byte-identical to the frozen versions. The sealed change batches and hidden targets were
written by the run scripts and not opened before analysis. We report E10–E12 as exploratory
in any case, as the plan already does.

## 2. p2_m02 ran under the earlier Emerald calibration set

p2_m02 was submitted at 11:08 IST on 13 December and ran under b578d9a8, the set of the
earlier Emerald sessions. The provider recalibrated before p2_m03 was submitted at 11:26
(set c4624b70). As the plan requires, p2_m02 is reported but left out of the cluster
analysis.

## 3. p2_m01: block A did not compile on 16 December

On 16 December, planning and submission of p2_m01 failed with "HighLevelSynthesis is unable
to synthesize measure". At least one qubit of block A ([40, 46, 50, 41, 47, 51]) had no
measurement in that day's calibration. Nothing was submitted and no credits were spent.
Under the plan, the session waits for a day when the block is usable; after seven days of
waiting, it moves to that day's best block under a deviation recorded here first.
`scripts/diag_block.py` names the qubit.

Update, 16 December: block A became usable after the provider recalibrated (set 16766f7d).
p2_m01 was submitted at 05:38 IST on the same layout, with no other change.

## 4. p2_m01: readout of two qubits exchanged on the device

In p2_m01 the measured bits of logical qubits 2 and 5 (physical QB51 and QB52) came back
exchanged. In the two sentinel circuits that prepare those qubits in opposite states, each
reported the other's state 98–99% of the time. The circuits that prepare them alike were
normal. The adapter's layout check had confirmed that every circuit sat on the requested
qubits, so the exchange happened on the device side, under the calibration set that had just
restored the block. The session's calibration-block assignment rates reach 0.995, so it
violates assumption A3 (rates in [1e-4, 0.5]) and lies outside the readout model and the
guarantee.

The frozen analysis (`results/certified_period2`) is reported unchanged. It gives 7 of 8 new
sessions favouring the certified configuration and p = 0.50: the faulty session's error
difference of −5.2 dominates the magnitude-weighted sign-flip test.

Two post hoc readings are reported beside it (`scripts/period2_sensitivity.py`,
`results/certified_period2/sensitivity.json`):

* **A3 rule.** Leaving out sessions with any calibration rate above 0.5 gives 7 of 7,
  p = 1/128.
* **Swap corrected.** p2_m01 with bits 2 and 5 swapped back has normal sentinel rates
  throughout (maximum 0.195) and gives 8 of 8, p = 1/256. Its Bell-pair errors remain near
  0.3, so block A was in poor condition under that calibration in other respects as well.

Neither reading was pre-specified.

## 5. Submission audit and reruns (22 December 2026)

An audit of the logged day checks (`scripts/audit_submission_checks.py`) found that e10_s01,
e10_s02 and p2_m01–p2_m04 had no passing day check under the calibration set they ran on. For
p2_m02 the set was also the earlier period's. These six sessions are rerun with identical
designs and seeds under `docs/PLAN_RERUNS.md`, through a guard that checks the block and the
calibration set at submission. The audit was done after their results were known. The rule
depends only on the logs and calibration sets, and every session that passed it stands as it
is.
