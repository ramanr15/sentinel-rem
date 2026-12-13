# Plan: second hardware programme (E8, E9, second calibration period)

Frozen with `scripts/verify_freeze_hw2.py --write` in the commit that adds this file,
before any of these sessions is submitted. The commit history is the record. Commands are
in `docs/RUN_HW2.md`.

The programme answers three points from review that need hardware:

* **E8.** Can the sentinels' preparation be told apart from readout drift on hardware?
  This is the double-X check that the paper so far only simulates.
* **E9.** Does the gain carry over to an application circuit?
* **P2.** Does the certified result hold under a second provider calibration set on each
  device? Each device's eight prospective sessions so far ran under one set.
* **E10–E12.** Does the controller handle changes other than relaxation on every qubit?
  These are a localized change that raises P(1|0) as well as P(0|1), a correlated pair change,
  and a state-dependent change. They replace the pre-registered E5 and E6 of
  `docs/PLAN_E1B_E4.md`, which were never run (see the deviation recorded there).

Everything not stated here is as in `docs/PLAN_CERTIFIED.md`:

* the certified configuration, with the policy block of `configs/e1_s09.json` unchanged;
* 200 shots per circuit, T = 12 batches, two calibration blocks;
* a hidden change batch drawn from the seed in 5..8 and sealed in `injection_sealed.json`,
  which nobody opens before the analysis;
* the frozen package and the frozen `scripts/run_hardware.py`.

## Sessions

| Session | Device, block | Change from the hidden batch | Extra circuits per batch | Script |
|---|---|---|---|---|
| e8_s01 | Garnet, E | 4 µs delay before readout | chk:zero, chk:xx | run_hw2.py |
| e8_s02 | Garnet, E | over-rotated X gate, δ = 0.4027 rad | chk:zero, chk:xx | run_hw2.py |
| e8_s03 | Garnet, E | 2 µs delay | chk:zero, chk:xx | run_hw2.py |
| e8_s04 | Garnet, E | over-rotated X gate, δ = 0.4027 rad | chk:zero, chk:xx | run_hw2.py |
| e9_s01 | Garnet, E | 4 µs delay | 2 × QAOA | run_hw2.py |
| e9_s02 | Garnet, E | 2 µs delay | 2 × QAOA | run_hw2.py |
| p2_g01–g04 | Garnet, E | 4, 2, 4, 2 µs delay | none | run_hardware.py (frozen) |
| p2_m01–m04 | Emerald, A–D (blocks of em_s01–s04) | 2, 4, 2, 4 µs (the other delay from each block's earlier pair) | none | run_hardware.py (frozen) |
| e10_s01–s03 | Garnet, E | one hidden qubit: X before readout in 5% of shots (400 shots per circuit) | none | run_hardware.py (frozen) |
| e11_s01–s03 | Garnet, E | one hidden coupled pair: both qubits flipped together in 10% of shots | none | run_hardware.py (frozen) |
| e12_s01–s03 | Garnet, E | one hidden directed coupling u→q: CX before readout in 10% of shots | none | run_hw2.py |

Block E is `[5, 10, 15, 6, 11, 16]` (QB6, QB11, QB16, QB7, QB12, QB17). Blocks A–D are the
layouts saved in `configs/em_s01.json` to `em_s04.json`.

## E8: preparation check

**Circuits.** Every batch gets two extra circuits at 200 shots:

* `chk:zero` has nothing before readout;
* `chk:xx` has X, a barrier, then X on every qubit. The barrier stops the compiler from
  cancelling the two gates.

Both are ideally |0…0⟩ and are read with the |0⟩ error e0. So, per qubit,
D = P(1 | chk:xx) − P(1 | chk:zero) is zero under any readout change and grows with
preparation error.

**Preparation change (s02, s04).** From the hidden batch on, every X gate in the sentinels
and in `chk:xx` is followed by RX(δ), as a drifting X gate would be. δ = 2 asin(√0.04)
leaves a qubit in |0⟩ with probability 0.04 after one gate. That mimics a rise in apparent
e1 of about 0.04, the size of the 2 µs delay's effect. Product probes and Bell pairs contain
no X gate, so the readout channel the targets see does not change.

**Statistic.** In each batch and for each qubit, z is the two-proportion statistic of D
(pooled variance). The check fires in a batch if the largest z over the six qubits exceeds
z_crit = 2.935 (one-sided 0.01, Bonferroni over six qubits).

**Questions, decided in advance:**

* **C1.** In each preparation session, the check fires in the change batch or the next one.
  Expected 2 of 2. Simulation power at this size is at least 0.9 per batch.
* **C2.** In each readout session, the check does not fire in any post-change batch.
  Expected 0 of 2.
* **False fires.** Across the pre-change batches of all four sessions, the number of fires is
  reported against the 1% per batch the threshold allows.
* **C3.** The certified detector alarms at or after the change in all four sessions. It
  cannot tell the two kinds of change apart; that is the point of the check.
* **D1 (descriptive).** Post-change product-probe error, static against certified, for each
  kind of session. After a preparation change, recalibrating absorbs a preparation error
  that the targets do not have, so we expect the certified controller to do worse than
  static there. That is the cost of the confound when the check is not used.

The claim the paper may make depends on the outcome:

* If C1 and C2 both hold, the check separates the two causes on hardware for changes of
  this size.
* If either fails, the paper says so, and the preparation confound stays bounded only by
  the reported gate errors.

## E9: application workload

**Circuit.** QAOA with p = 1 for MaxCut on the block's coupling graph: 2×3 grid, 7 edges,
14 CZ after compilation. The angles are fixed in advance at the noiseless optimum on a
61 × 61 grid (γ ∈ [0, π], β ∈ [0, π/2]). Each batch carries two identical copies at 200
shots. The ideal value of every one- and two-qubit Z observable is computed exactly and
stored in `design.json`.

**Measures.** The analysis evaluates every policy before opening the sealed change batch.
For each session and post-change batch, it computes the mean absolute error of:

* the cut value C = Σ over edges of (1 − ⟨Z_i Z_j⟩)/2, against its ideal;
* the 13 observables.

It does this for the unmitigated, static and certified estimates, and also reports the
approximation ratio C / max cut.

**Question Q1.** Is the certified controller's post-change error in the cut value below
static in each session? Two sessions cannot give a test (the smallest p is 1/4). The result
is reported as an exploratory demonstration on an application circuit, together with
coverage. Gate error stays in every estimate, as in E7.

## E10–E12: changes other than relaxation

All three sessions types use the certified-replication design on block E with the frozen
flip mechanism. From the hidden batch on, each circuit runs as a main copy (1 − f of its
shots) and a "#flip" copy (f of its shots) that carries the change; the frozen collection
code merges the copies. The hidden qubit, pair or coupling is drawn from the seed and sealed
with the change batch.

* **E10, localized and two-sided.** One hidden qubit gets an X before readout in f = 0.05 of
  the shots, with 400 shots per circuit. This raises that qubit's P(1|0) and its P(0|1) by
  about 0.05 each, so the change reaches all four of its split channels. From the detection
  power study (`results/detection_power`), a change of 0.04 to 0.06 on one qubit at 400 shots
  is caught within seven batches at least 98% of the time.
* **E11, correlated.** Both qubits of one hidden coupled pair flip together in f = 0.1 of the
  shots, with 200 shots per circuit. The local model cannot represent this change; the pair
  model can, if the pair is in its fixed matching.
* **E12, state-dependent.** A CX from a hidden control u to a hidden coupled target q acts
  before readout in f = 0.1 of the shots, with 200 shots per circuit. So q's readout changes
  only when u is in |1⟩, which is the shape of measurement crosstalk.

**Questions**, answered per experiment by `scripts/analyze_hw2.py local`:

* **L1.** The certified detector alarms within six batches of the change, in each session.
* **L2.** Post-change error on the product-probe observables that touch the hidden qubit,
  pair or coupling: certified lower than static, in each session.
* **L3.** No alarm before the change.

The analysis also reports, without a pre-set decision:

* the plug-in detector's delays;
* the same comparison on the observables that do not touch the change, and on Bell pairs;
* for E11 and E12, the pair-model controller against the local one on the touching
  observables, and whether the hidden pair was in the fixed matching.

With three sessions per experiment, no test is possible (the smallest p is 1/8). These
results are reported as exploratory demonstrations whatever they show.

## P2: second calibration period

**Design.** These eight sessions repeat the certified-replication design unchanged with new
seeds, on the same blocks as before: four on Garnet block E and one on each Emerald block
A–D. Each block gets the delay it did not get in its earlier sessions, where that applies.

**Rule.** A p2 session may be submitted only if `scripts/check_hw2_day.py` shows a
provider calibration set other than the one the earlier sessions ran under (Garnet
71340e4b…, Emerald b578d9a8…). Afterwards, each session's calibration set is confirmed with
`scripts/fetch_calibration_ids.py`. A session that turns out to have run under the earlier
set is reported, but is left out of the cluster analysis.

**Analysis** (`scripts/analyze_hw2.py period2`):

1. The frozen `scripts/analyze_certified.py` on the eight new sessions, giving P1–P4 of
   `docs/PLAN_CERTIFIED.md` for the new period. P1 is one-sided exact sign-flip; the
   smallest p is 1/256.
2. Clusters. Each pair of device and provider calibration set is a cluster: four clusters
   if every new session shares its device's new set. The report gives the mean difference
   (static minus certified) per cluster, how many clusters favour the certified
   configuration, and the exact sign-flip p over clusters (smallest 1/16 with four).
3. Blocks: how many of the five blocks favour the certified configuration in both periods.
4. All 24 sessions together: descriptive only, with the independence caveat.

What the paper may claim depends on the outcome:

* If the new period's P1 has p ≤ 0.05 and all four clusters favour the certified
  configuration, the paper may say the gain reproduced under a second provider calibration
  set on each device.
* Otherwise it reports what happened.

## Rounds, credits and stop rules

Each round is at most 30 credits. Session costs come from earlier runs: a Garnet session of
28,000 shots costs about 5 credits, an E8 or E9 session of 32,800 shots about 6, an E10
session of 56,000 shots about 10, an E11 or E12 session about 6, and an Emerald session about
7.5 to 10.

| Round | Sessions | Device | Credits |
|---|---|---|---|
| H1 | e8_s01, e8_s02, e8_s03, e8_s04 | Garnet | ~24 |
| H2 | e9_s01, e9_s02, p2_g01, p2_g02 | Garnet | ~22 |
| H3 | p2_g03, p2_g04, p2_m01 | Garnet, Emerald | ~20 |
| H4 | p2_m02, p2_m03 | Emerald | ~20 |
| H5 | p2_m04 | Emerald | ~10 |
| H6 | e10_s01, e10_s02 | Garnet | ~20 |
| H7 | e10_s03, e11_s01, e11_s02 | Garnet | ~22 |
| H8 | e11_s03, e12_s01, e12_s02, e12_s03 | Garnet | ~24 |

All eight rounds come to about 162 credits.

**Before each session:**

* `scripts/verify_freeze_hw2.py` prints both OK lines;
* `scripts/check_hw2_day.py` shows the block usable (and, for p2, a new calibration set);
* the balance covers the session's calculator cost plus 2.

**If something goes wrong:**

* **Short balance.** If the balance runs short, the session moves to the next round with
  the same config and seed.
* **A job fails.** Never resubmit the single job. Move the partial run to `runs/aborted/`,
  note it below, and re-run the whole session with the same seed (as Deviation 5 of
  `docs/PLAN_CERTIFIED.md`).
* **A block is not usable.** If a block is not a candidate on a day, or its readout error is
  above 0.04, its sessions wait for a day when it is. After seven days of waiting, a
  deviation recorded here before submission moves them to the day's best block.

## Deviations

None yet. Any change is written here and committed before the data it affects are analysed.
