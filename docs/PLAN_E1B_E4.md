# Plan for E1b (second day on Garnet) and E4 (IQM Emerald)

Committed before any of these sessions is submitted. The protocol of every session is the
E1 protocol in `PLAN_E1_E2_E3.md`: six qubits, 12 batches of 200 shots per circuit, a
pre-measurement delay on every qubit from a change batch in 5..8 drawn from the seed, the
same 13 product-probe observables and Bell pairs, the same policies and analysis code.

## Sessions

| Set | Configs | Device | Delay | Seeds |
|---|---|---|---|---|
| E1b | `e1_s09` to `e1_s12` | IQM Garnet, a day other than 6 December 2026 | 4, 2, 4, 2 us | 20261509 to 20261512 |
| E4 | `em_s01` to `em_s05` | IQM Emerald | 4, 2, 4, 2, 4 us | 20261801 to 20261805 |

Block: the block ranked first by `pick_layout.py` on the day of each session. On Garnet,
if that is block C (QB9, QB10, QB11, QB14, QB15, QB16) or block D (QB9, QB10, QB14, QB15,
QB18, QB19), sessions s11 and s12 use `--exclude-block` with the block used by s09, so
that E1b covers at least two blocks.

## Amendment, 7 December 2026 (before any E1b, E4, E5, E6 or E3 session)

The primary policy for every confirmatory test below is now the certified configuration,
`sentinel_certified`: the plug-in-free detector (`detector="exact"`) with fresh restarts
(`reset_mode="fresh"`), whose false-alarm guarantee is proved (Propositions 2 and 3). The
pre-registered plug-in controller (`sentinel`) is reported alongside as a secondary
analysis. Both run on the same counts. In the live runs (E3) both run online. The frozen definition
of the certified configuration and the analysis are in docs/PLAN_CERTIFIED.md, which takes
precedence for E1b and E4.

## Endpoints and tests

Primary endpoint, as in E1: per session, the mean over post-change batches of the
per-batch mean absolute error of the 13 product-probe observables; difference static
minus the certified configuration (see the amendment above); the same difference for the
pre-registered SR controller is secondary.

1. E4 confirmatory: one-sided exact sign-flip test on the five Emerald session
   differences, alpha = 0.05 (smallest attainable p = 1/32). Because all five
   differences must be positive for p < 0.05, the exact sign test gives the same p.
2. Pooled secondary: the same test on all E1, E1b and E4 sessions together, and a
   device-stratified version (signs flipped within device). Reported with the per-device
   and per-day means and their spread.
3. Secondary: the same tests for the pre-registered plug-in controller (`sentinel`), and
   detection delay and pre-change alarms for both detectors.
4. Descriptive, per session: pre-change difference below 0.005, alarm within one batch
   of the change and not before, post-change coverage closer to 0.95 than static's.

## Credits and stop rule

About 5 credits per Garnet session and 7 to 8 per Emerald session. Rounds of at most 30:
E1b (four sessions, about 22); E4 round a (em_s01 to em_s03, about 23); E4 round b
(em_s04, em_s05, about 15). Before each session check the balance; below 6 (Garnet) or
9 (Emerald), stop and move the rest to the next round. If fewer than five Emerald
sessions are run, the E4 test is reported as underpowered and the pooled test carries the
result.

## E5 (localized, more shots) and E6 (correlated change), exploratory

| Set | Configs | Change | Shots | Seeds |
|---|---|---|---|---|
| E5 | `e5_s01` to `e5_s03` | 10% bit flip on one hidden qubit, as E2 | 400 per circuit | 20261901 to 20261903 |
| E6 | `e6_s01` to `e6_s03` | in 10% of shots both qubits of one hidden coupled pair flip together | 200 per circuit | 20262001 to 20262003 |

E5 asks whether the E2 accuracy result changes when shot noise is halved in variance.
Endpoints as in E2: error, bias and spread of the product observables touching the hidden
qubit, and the error on the other observables; detection batch. E6 is a readout change the
local model cannot represent. Endpoints: detection batch, error of the observables
touching the pair (the correlator of the pair separately), error on the rest, and the
same for the pair-model ablation (`sentinel_pair`). Both are exploratory and are reported
whatever the outcome. About 9 to 10 credits per E5 session and 5 to 6 per E6 session.

## Deviations

Any deviation is appended here after the sessions, with its reason.

### Deviation, 12 December 2026 (before any E5 or E6 session)

E5 and E6 were never run. They are replaced by E10 and E11 of `docs/PLAN_HW2.md`, which keep
their change mechanisms but fix the layout to block E, the block every other programme-2
Garnet session uses. E10 also lowers the flipped fraction from 0.10 to 0.05, a change size
inside the range the detection-power study says should be detectable at 400 shots. The
configs `e5_s01`–`e5_s03` and `e6_s01`–`e6_s03` stay in the repository unused.

