# Simulation study (paper Section V), final frozen parameters

8, 12 and 16-qubit square-lattice patches × 6 drift scenarios × 12 sessions each
(216 sessions). Native Aer readout and gate noise that changes batch by batch,
plus a crosstalk layer; matrix-product-state simulation above 10 qubits. 16
batches, 4 product probes of 300 shots per batch, plus GHZ, mirror, Bell and
TREX-twirled workloads. Every policy uses the local readout model and the same
calibration shots. Config: `configs/sim_study.json`. Raw numbers:
`mean_metrics.csv`, `paired_comparisons.csv`, `detection.csv`,
`detector_null.csv`, `detector_steps.csv`; figures `fig_sim_paired_*q.pdf`.

Statistics: unit = simulated session; paired differences (baseline − sentinel,
positive = sentinel better); Wilcoxon signed-rank; Holm across baselines within
each (size, scenario, metric) experiment.

## Error after the change (mean |error| of mitigated ⟨Z⟩, ⟨ZZ⟩)

Strong step (e1 + 0.08, the hardware injection):

| policy | 8 q | 12 q | 16 q |
|---|---|---|---|
| unmitigated | 0.103 | 0.102 | 0.100 |
| static (full budget up front) | 0.085 | 0.085 | 0.083 |
| TREX (twirled, static calibration) | 0.074 | 0.073 | 0.072 |
| periodic recalibration | 0.064 | 0.064 | 0.063 |
| fixed forgetting (tuned) | 0.060 | 0.061 | 0.060 |
| sliding window (tuned) | 0.057 | 0.058 | 0.057 |
| **sentinel** | **0.055** | **0.056** | **0.056** |
| oracle | 0.054 | 0.055 | 0.055 |

Sentinel is better than every baseline at every size (Holm p ≈ 0.004, 12/12
sessions), and within 0.001 of the oracle. In the first three batches after the
change the gap to static is 0.027–0.030.

No drift: sentinel and static are equal (difference 0.0000, p = 1.0 at every size).

Mild drift (OU, telegraph, step ×1.8, step + crosstalk): sentinel beats static,
periodic and TREX in most size/scenario cells, and is level with the tuned window
and forgetting baselines (differences ≤ 0.0004).

## Interval coverage (nominal 0.95)

Sentinel 0.93–0.94 in every scenario and size. Static falls to 0.79–0.80 under the
strong step, TREX to 0.82–0.83, periodic to 0.89–0.90. Unmitigated 0.67–0.82.

## Drift detection

All 108 step sessions (3 sizes × 3 step scenarios × 12) detected in the change
batch itself (median delay 0). No false alarm in any no-drift or pre-change
batch at α = 0.002, nor at α up to 0.01; at α = 0.02, 3% of drift-free sessions.

## Honest caveats

* Under mild steps the variant *without* the detector reset is slightly more
  accurate (by 0.0001–0.0006; significant in 2 of 324 comparisons): restarting
  discards history that is still nearly valid. Under strong steps the reset helps
  (~0.001 in the first batches after the change). Report both; the detector's main
  value is the alarm.
* The pair-block model is slightly worse than the local model everywhere
  (0.0003–0.0006), which is why local is the pre-registered default.
* 12 sessions per cell; increase `seeds` on a larger machine for tighter CIs.
