# Wording for every outcome, fixed before the results

Written on 30 December 2026, with nine of the twelve natural-drift sessions run and the last three
second-period reruns taken, and with no endpoint of either computed. Brackets are filled from the output files.
This text adds nothing to `PLAN_NATURAL.md` or `PLAN_RERUNS.md` and changes no analysis.

## Second period with the reruns (`analyze_reruns.py period2`, on or after 1 January 2027)
**Endpoint met.** With the reruns in place of the sessions they replace, the certified controller had the lower
error in [k] of [n] sessions (mean difference [d], p = [p]). This analysis was planned before the reruns ran but
after the original endpoint had failed. It is reported beside the original result and does not replace it.

**Endpoint missed.** With the reruns in place of the sessions they replace, the endpoint was missed again ([k] of
[n] sessions, p = [p]). The second period therefore does not confirm the first, and our claim rests on the first
period and its five blocks.

## Natural drift (`analyze_natural.py`, once, after the twelfth session or the cut-off)
Reported in every case: both endpoints with their size, the same gain for the bank without a test, the fresh
calibration, and the alarm analysis with its size.

**Both endpoints met.** Over [n] new provider calibration sets, the controller had a lower error than the
previous session's calibration in [k] sessions (mean difference [d], p = [p]) and than the old calibration in [k]
(mean difference [d], p = [p]). The bank without a test gained [d].

**First met, second missed.** The controller beat the old calibration ([k] of [n], p = [p]) but not the previous
session's (mean difference [d], p = [p]). A calibration from the previous session was good enough on these
devices in this period. The benefit of interleaving is then limited to older calibrations and to abrupt changes.

**First missed.** The controller did not beat the old calibration ([k] of [n], mean difference [d], p = [p]), so by
the plan the second endpoint was not tested. We found no benefit under natural drift in this period, and the
evidence for the controller is limited to induced changes.

The alarm analysis is run for each of the two carried calibrations; both are reported, the previous one first.

**Alarm analysis, p at most 0.05.** Calibrations that the certified alarm flagged cost [a] in error and the
others [b] (p = [p]).

**Alarm analysis, p above 0.05, or every session (or none) flagged.** The certified alarm did not separate costly
calibrations from the others in this test (flagged [a], others [b], p = [p]). The retrospective finding of
Section 8.1 was not confirmed.
