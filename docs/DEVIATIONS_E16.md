# E16 deviations

Recorded before the sessions concerned are submitted and before any E16 analysis has been run
(scripts/analyze_e16.py has not been run on any E16 session). The frozen files in
docs/FREEZE_E16.json are unchanged; this file is not part of that freeze.

## 1. e16_m02 and e16_m03 move to Emerald block B (24 December 2026)

Blocks C and D were not usable in the Emerald day checks of 23 and 24 December (calibration sets
023d35ff and 09e67ddd: no readout data for their qubits); block B was usable on both days. To
complete E16 within the hardware window, e16_m02 and e16_m03 run on block B instead:
`configs/e16_m02b.json` and `configs/e16_m03b.json` are the original configs with only the
layout changed. Seeds, hidden-qubit draws, change batches, shots and analysis are unchanged.

Consequence, stated in advance: E16 then has two Garnet sessions on block E and three Emerald
sessions on block B, so its sessions span two blocks instead of five. The endpoints (L1
identification against 1/6, L2 to L4) are unchanged; the analysis is run once, on
garnet_e16_g01, garnet_e16_g02, emerald_e16_m01, emerald_e16_m02b and emerald_e16_m03b.
If block C or D becomes usable before e16_m02b or e16_m03b has been submitted, the original
config is run instead.
