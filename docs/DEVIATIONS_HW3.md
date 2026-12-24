# Deviations from docs/PLAN_HW3.md

Any change is recorded here, with its date, before the data it affects are analysed.

## 1. e14_m02 goes through the submission guard (22 December 2026)

e14_m02 is still waiting for Emerald block D, which failed the day checks of 17 and 19
December. It will be submitted only through `scripts/run_guarded.py` (`docs/PLAN_RERUNS.md`).
If block D is still not usable on 24 December, a deviation recorded here first moves it to
that day's best usable block.

## 2. e14_m02 moved to block B (24 December 2026)

Block D was not usable in the day checks of 23 and 24 December (calibration sets 023d35ff and
09e67ddd: no readout data for its qubits); block B was usable on both days. Under section 1,
e14_m02 therefore moves to block B. `configs/e14_m02b.json` is `configs/e14_m02.json` with only
the layout changed; seed and design are the same. Recorded before the session is submitted and
before any E14 result for this session exists. The E14 analysis treats e14_m02b as e14_m02.
