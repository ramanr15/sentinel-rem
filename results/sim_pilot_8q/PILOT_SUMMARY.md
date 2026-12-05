# Simulation pilot: 8 qubits, 12 seeds per scenario (synthetic)

These numbers come from Qiskit Aer with time-varying native readout noise, gate
noise and a crosstalk layer (`src/sentinel_rem/drift.py`). They are not hardware
results. Run with α = 0.002 and, at that time, the pair-block readout model for every
policy. The local model was chosen as the default afterwards (it was slightly
better in `results/power_final`); rerun this config to regenerate with the final default.

Workload: 4 product-state probes per batch, 300 shots each, 16 batches; error is
the mean absolute error over all ⟨Z_q⟩ and coupled ⟨Z_iZ_j⟩ (8 + 10 observables).
Each policy spends the same number of calibration shots.

## Error after the change point (mean over sessions)

| policy | static | ou | telegraph | step | step_xt | step_strong |
|---|---|---|---|---|---|---|
| unmitigated | 0.0538 | 0.0557 | 0.0570 | 0.0706 | 0.0760 | 0.1036 |
| static (full budget up front) | 0.0454 | 0.0470 | 0.0477 | 0.0529 | 0.0569 | 0.0853 |
| TREX (twirled, static) | 0.0474 | 0.0478 | 0.0490 | 0.0536 | 0.0566 | 0.0720 |
| periodic recalibration | 0.0459 | 0.0474 | 0.0470 | 0.0503 | 0.0527 | 0.0644 |
| fixed forgetting 0.8 | 0.0457 | 0.0466 | 0.0464 | 0.0492 | 0.0511 | 0.0607 |
| sliding window 3 | 0.0460 | 0.0467 | 0.0466 | 0.0495 | 0.0512 | 0.0575 |
| sentinel, no detector | 0.0456 | 0.0466 | 0.0463 | 0.0493 | 0.0510 | 0.0563 |
| **sentinel (proposed)** | 0.0456 | 0.0468 | 0.0469 | 0.0495 | 0.0513 | **0.0554** |
| oracle (true channel) | 0.0453 | 0.0457 | 0.0457 | 0.0484 | 0.0501 | 0.0541 |

Shot noise at 300 shots sets a floor near 0.045, which is why the stable-device
columns are close together.

## What the pilot supports

* **Strong step** (the scenario the hardware delay injection imitates): sentinel
  beats static by 0.0168 (95% CI 0.0128–0.0213), TREX by 0.0104, periodic by
  0.0051, fixed forgetting by 0.0030 and the sliding window by 0.0013. All are
  significant after Holm (Wilcoxon). In the first three batches after the
  change the gap to static is 0.031.
* **Interval coverage** (nominal 0.95): sentinel stays at 0.93 in every scenario.
  Static drops to 0.79 and TREX to 0.83 under the strong step.
* **Detection**: 36 of 36 step sessions detected in the change batch itself
  (median delay 0), no false alarm in any session, including the 12 drift-free ones.
* **No drift**: static is better by 0.0002 (CI 0.0000–0.0003). That is far
  inside the 0.005 non-inferiority margin, but it is a real, small cost of
  spreading the calibration shots.

## What the pilot does not support

* Under mild drift (ou, telegraph, step ×1.8) the differences are a few 1e-4 and
  mostly not significant after Holm. Do not claim a gain there.
* The detector-driven restart adds little accuracy on top of the forgetting bank
  (sentinel vs no-detector: 0.0005 overall in the strong step, n.s. after Holm).
  The detector's value is the alarm itself, with its false-alarm guarantee, not
  a large accuracy gain. Write the paper that way.
* 8 qubits and 12 seeds only. Run `configs/sim_study.json` (3 sizes × 30 seeds)
  for the paper.

Files: `mean_metrics.csv`, `paired_comparisons.csv`, `detection.csv`,
`detector_null.csv`, `detector_steps.csv`, `fig_sim_paired_8q.pdf`.
