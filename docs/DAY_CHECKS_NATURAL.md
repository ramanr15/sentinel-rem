# Day checks of the natural-drift sessions that did not lead to a run

`python scripts/run_natural.py today` checks a block before a session and stores nothing. This file records the
checks that said NOT TODAY and were reported to be kept, so that a skipped day can be traced.

| Date and time (IST) | Device | Next session | Calibration set | Output | Consequence |
|---|---|---|---|---|---|
| 31 December 2026, about 09:00 | Garnet | na_g06 | 1ef71574 | block not usable today (mean readout error None) | nothing submitted, no credits spent |

"None" means that block E was not among the usable candidates in the provider's data of that set
(`scripts/run_natural.py`, function `live`). The decision used the provider's data only, not any session result.
The row was copied by hand from the terminal output of that morning.
