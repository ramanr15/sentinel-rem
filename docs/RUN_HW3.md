# Running the third hardware programme (Windows cmd)

Plan: `docs/PLAN_HW3.md`. Five rounds, each at most 30 credits, about 107 credits in all
(allow 100 to 115). Every session has its own commands below. The Resonance calculator, fed
with the plan's `calculator_entries`, is the number to trust.

## Every new cmd window

```
cd /d "C:\Users\Raman R\Downloads\sentinel-rem"
.venv\Scripts\activate
set IQM_TOKEN=<your token>
```

## Once, before anything else: freeze and push the plan

**Push the plan before the first session.** Last time, E10–E12 ran before the plan reached
GitHub, and that is now a recorded deviation.

```
python scripts/verify_freeze_hw3.py
git add -A
git commit -m "Programme 3 plan (E13 natural drift, E14 QAOA, E15 mid-circuit measurement), frozen"
git push
```

It must print three OK lines: code, programme 2 and programme 3.

## At the start of every hardware day (no credits)

```
python scripts/verify_freeze_hw3.py
python scripts/check_hw2_day.py --device garnet
```

On an Emerald day, use `--device emerald` (blocks C and D must be usable). Paste the output to Claude and wait for the OK.

## Rules

* Run `plan` first, check `total_shots` and `layout_physical`, and put `calculator_entries` in the calculator.
* Submit only if the balance covers the session's cost plus 2 credits; one session at a time.
* A failed job: do not resubmit it, do not use `--resubmit-failed`; paste the output to Claude.
* Never open `injection_sealed.json`.

## Round H9: E14 QAOA on Garnet, about 24 credits

### e14_g01: E14 QAOA, 4 µs change (about 6 credits, 32800 shots)

```
python scripts/run_hw2.py --config configs/e14_g01.json --target iqm --mode plan
python scripts/run_hw2.py --config configs/e14_g01.json --target iqm --mode submit --out runs/garnet_e14_g01
python scripts/run_hw2.py --config configs/e14_g01.json --target iqm --mode status --out runs/garnet_e14_g01
python scripts/run_hw2.py --config configs/e14_g01.json --target iqm --mode collect --out runs/garnet_e14_g01
python scripts/fetch_calibration_ids.py --runs runs/garnet_e14_g01
git add runs/garnet_e14_g01
git commit -m "e14_g01 data"
git push
```

### e14_g02: E14 QAOA, 2 µs change (about 6 credits, 32800 shots)

```
python scripts/run_hw2.py --config configs/e14_g02.json --target iqm --mode plan
python scripts/run_hw2.py --config configs/e14_g02.json --target iqm --mode submit --out runs/garnet_e14_g02
python scripts/run_hw2.py --config configs/e14_g02.json --target iqm --mode status --out runs/garnet_e14_g02
python scripts/run_hw2.py --config configs/e14_g02.json --target iqm --mode collect --out runs/garnet_e14_g02
python scripts/fetch_calibration_ids.py --runs runs/garnet_e14_g02
git add runs/garnet_e14_g02
git commit -m "e14_g02 data"
git push
```

### e14_g03: E14 QAOA, 4 µs change (about 6 credits, 32800 shots)

```
python scripts/run_hw2.py --config configs/e14_g03.json --target iqm --mode plan
python scripts/run_hw2.py --config configs/e14_g03.json --target iqm --mode submit --out runs/garnet_e14_g03
python scripts/run_hw2.py --config configs/e14_g03.json --target iqm --mode status --out runs/garnet_e14_g03
python scripts/run_hw2.py --config configs/e14_g03.json --target iqm --mode collect --out runs/garnet_e14_g03
python scripts/fetch_calibration_ids.py --runs runs/garnet_e14_g03
git add runs/garnet_e14_g03
git commit -m "e14_g03 data"
git push
```

### e14_g04: E14 QAOA, 2 µs change (about 6 credits, 32800 shots)

```
python scripts/run_hw2.py --config configs/e14_g04.json --target iqm --mode plan
python scripts/run_hw2.py --config configs/e14_g04.json --target iqm --mode submit --out runs/garnet_e14_g04
python scripts/run_hw2.py --config configs/e14_g04.json --target iqm --mode status --out runs/garnet_e14_g04
python scripts/run_hw2.py --config configs/e14_g04.json --target iqm --mode collect --out runs/garnet_e14_g04
python scripts/fetch_calibration_ids.py --runs runs/garnet_e14_g04
git add runs/garnet_e14_g04
git commit -m "e14_g04 data"
git push
```

## Round H10: E14 QAOA on Emerald, about 22 credits

Run `check_hw2_day.py --device emerald` first; blocks C and D must be usable.

### e14_m01: E14 QAOA on Emerald block C, 4 µs change (about 11 credits, 32800 shots)

```
python scripts/run_hw2.py --config configs/e14_m01.json --target iqm --mode plan
python scripts/run_hw2.py --config configs/e14_m01.json --target iqm --mode submit --out runs/emerald_e14_m01
python scripts/run_hw2.py --config configs/e14_m01.json --target iqm --mode status --out runs/emerald_e14_m01
python scripts/run_hw2.py --config configs/e14_m01.json --target iqm --mode collect --out runs/emerald_e14_m01
python scripts/fetch_calibration_ids.py --runs runs/emerald_e14_m01
git add runs/emerald_e14_m01
git commit -m "e14_m01 data"
git push
```

### e14_m02: E14 QAOA on Emerald block D, 2 µs change (about 11 credits, 32800 shots)

```
python scripts/run_hw2.py --config configs/e14_m02.json --target iqm --mode plan
python scripts/run_hw2.py --config configs/e14_m02.json --target iqm --mode submit --out runs/emerald_e14_m02
python scripts/run_hw2.py --config configs/e14_m02.json --target iqm --mode status --out runs/emerald_e14_m02
python scripts/run_hw2.py --config configs/e14_m02.json --target iqm --mode collect --out runs/emerald_e14_m02
python scripts/fetch_calibration_ids.py --runs runs/emerald_e14_m02
git add runs/emerald_e14_m02
git commit -m "e14_m02 data"
git push
```

## Round H11: E15 mid-circuit measurement on Garnet, about 19 credits

### Step 1: capability check (compile check free, test job about 1 credit)

```
python scripts/check_mcm.py --device garnet
python scripts/check_mcm.py --device garnet --run
```

The second command must end with `PASS`. If it says `FAIL`, stop here, do not run E15, and paste the output to Claude.

### e15_s01: E15 mid-circuit measurement of a hidden spectator (about 6 credits, 28000 shots)

```
python scripts/run_hw3.py --config configs/e15_s01.json --target iqm --mode plan
python scripts/run_hw3.py --config configs/e15_s01.json --target iqm --mode submit --out runs/garnet_e15_s01
python scripts/run_hw3.py --config configs/e15_s01.json --target iqm --mode status --out runs/garnet_e15_s01
python scripts/run_hw3.py --config configs/e15_s01.json --target iqm --mode collect --out runs/garnet_e15_s01
python scripts/fetch_calibration_ids.py --runs runs/garnet_e15_s01
git add runs/garnet_e15_s01
git commit -m "e15_s01 data"
git push
```

### e15_s02: E15 mid-circuit measurement of a hidden spectator (about 6 credits, 28000 shots)

```
python scripts/run_hw3.py --config configs/e15_s02.json --target iqm --mode plan
python scripts/run_hw3.py --config configs/e15_s02.json --target iqm --mode submit --out runs/garnet_e15_s02
python scripts/run_hw3.py --config configs/e15_s02.json --target iqm --mode status --out runs/garnet_e15_s02
python scripts/run_hw3.py --config configs/e15_s02.json --target iqm --mode collect --out runs/garnet_e15_s02
python scripts/fetch_calibration_ids.py --runs runs/garnet_e15_s02
git add runs/garnet_e15_s02
git commit -m "e15_s02 data"
git push
```

### e15_s03: E15 mid-circuit measurement of a hidden spectator (about 6 credits, 28000 shots)

```
python scripts/run_hw3.py --config configs/e15_s03.json --target iqm --mode plan
python scripts/run_hw3.py --config configs/e15_s03.json --target iqm --mode submit --out runs/garnet_e15_s03
python scripts/run_hw3.py --config configs/e15_s03.json --target iqm --mode status --out runs/garnet_e15_s03
python scripts/run_hw3.py --config configs/e15_s03.json --target iqm --mode collect --out runs/garnet_e15_s03
python scripts/fetch_calibration_ids.py --runs runs/garnet_e15_s03
git add runs/garnet_e15_s03
git commit -m "e15_s03 data"
git push
```

## Round H12: E13 natural-drift run A, about 21 credits

The run takes 4 hours, one job every 20 minutes. Keep the laptop on, plugged in and online; if it is interrupted, run the same command again and it resumes. If the balance falls below 2 credits, stop it with Ctrl+C.

```
python scripts/run_live.py --config configs/e13_live_a.json --target iqm --out runs/garnet_e13_live_a
python scripts/fetch_calibration_ids.py --runs runs/garnet_e13_live_a
git add runs/garnet_e13_live_a
git commit -m "e13_live_a data"
git push
```

## Round H13: E13 natural-drift run B, about 21 credits

Run on a different day from run A. The run takes 4 hours, one job every 20 minutes. Keep the laptop on, plugged in and online; if it is interrupted, run the same command again and it resumes. If the balance falls below 2 credits, stop it with Ctrl+C.

```
python scripts/run_live.py --config configs/e13_live_b.json --target iqm --out runs/garnet_e13_live_b
python scripts/fetch_calibration_ids.py --runs runs/garnet_e13_live_b
git add runs/garnet_e13_live_b
git commit -m "e13_live_b data"
git push
```

## Analyses (Claude runs these from the pushed data)

```
python scripts/analyze_hw3.py qaoa
python scripts/analyze_hw3.py mcm
python scripts/analyze_hw3.py live
```
