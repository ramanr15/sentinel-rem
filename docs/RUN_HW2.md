# Running the second hardware programme (Windows cmd)

Plan: `docs/PLAN_HW2.md`. Eight rounds, each at most 30 credits, about 162 credits in all.
Every session below has its own commands: plan (free), submit, status, collect, calibration
ID, and git. Credits are estimates from earlier sessions. The Resonance calculator, fed with
the plan's `calculator_entries`, is the number to trust; after a change batch, sessions E10–E12
run extra circuit copies, so add one credit to their calculator figure.

## Every new cmd window

```
cd /d "C:\Users\Raman R\Downloads\sentinel-rem"
.venv\Scripts\activate
set IQM_TOKEN=<your token>
```

Never paste the `set IQM_TOKEN` line anywhere and never put the token in a file.

## Once, before round H1: freeze and push the plan

Extract the update zip into the project folder (replace files when asked), then:

```
git pull
python scripts/verify_freeze_hw2.py
```

It must print `OK: code matches the freeze` and `OK: programme 2 matches its freeze`. Then:

```
git add -A
git commit -m "Programme 2 plan (E8-E12, second calibration period), frozen"
git push
```

## At the start of every hardware day (no credits)

```
python scripts/verify_freeze_hw2.py
python scripts/check_hw2_day.py --device garnet
```

On an Emerald day use `--device emerald`. **Paste the whole output to Claude and wait for the OK.**

## Rules for every session

* Run `plan` first and check that `total_shots` matches the number given for the session, and
  that `layout_physical` equals the config's layout (block E is `[5, 10, 15, 6, 11, 16]`).
* Submit only if your balance covers the session's calculator cost plus 2 credits.
* Submit one session, check the balance, then the next.
* `status` until every job is `ready`, then `collect`, `fetch_calibration_ids` and the git lines.
* A failed job: do not resubmit it and do not use `--resubmit-failed`. Paste the output to Claude.
* Never open `injection_sealed.json`.

## Round H1: Garnet, about 24 credits

### e8_s01: E8 preparation check: readout change (4 µs) (about 6 credits, 32800 shots)

```
python scripts/run_hw2.py --config configs/e8_s01.json --target iqm --mode plan
python scripts/run_hw2.py --config configs/e8_s01.json --target iqm --mode submit --out runs/garnet_e8_s01
python scripts/run_hw2.py --config configs/e8_s01.json --target iqm --mode status --out runs/garnet_e8_s01
python scripts/run_hw2.py --config configs/e8_s01.json --target iqm --mode collect --out runs/garnet_e8_s01
python scripts/fetch_calibration_ids.py --runs runs/garnet_e8_s01
git add runs/garnet_e8_s01
git commit -m "e8_s01 data"
git push
```

### e8_s02: E8 preparation check: over-rotated X gate (about 6 credits, 32800 shots)

```
python scripts/run_hw2.py --config configs/e8_s02.json --target iqm --mode plan
python scripts/run_hw2.py --config configs/e8_s02.json --target iqm --mode submit --out runs/garnet_e8_s02
python scripts/run_hw2.py --config configs/e8_s02.json --target iqm --mode status --out runs/garnet_e8_s02
python scripts/run_hw2.py --config configs/e8_s02.json --target iqm --mode collect --out runs/garnet_e8_s02
python scripts/fetch_calibration_ids.py --runs runs/garnet_e8_s02
git add runs/garnet_e8_s02
git commit -m "e8_s02 data"
git push
```

### e8_s03: E8 preparation check: readout change (2 µs) (about 6 credits, 32800 shots)

```
python scripts/run_hw2.py --config configs/e8_s03.json --target iqm --mode plan
python scripts/run_hw2.py --config configs/e8_s03.json --target iqm --mode submit --out runs/garnet_e8_s03
python scripts/run_hw2.py --config configs/e8_s03.json --target iqm --mode status --out runs/garnet_e8_s03
python scripts/run_hw2.py --config configs/e8_s03.json --target iqm --mode collect --out runs/garnet_e8_s03
python scripts/fetch_calibration_ids.py --runs runs/garnet_e8_s03
git add runs/garnet_e8_s03
git commit -m "e8_s03 data"
git push
```

### e8_s04: E8 preparation check: over-rotated X gate (about 6 credits, 32800 shots)

```
python scripts/run_hw2.py --config configs/e8_s04.json --target iqm --mode plan
python scripts/run_hw2.py --config configs/e8_s04.json --target iqm --mode submit --out runs/garnet_e8_s04
python scripts/run_hw2.py --config configs/e8_s04.json --target iqm --mode status --out runs/garnet_e8_s04
python scripts/run_hw2.py --config configs/e8_s04.json --target iqm --mode collect --out runs/garnet_e8_s04
python scripts/fetch_calibration_ids.py --runs runs/garnet_e8_s04
git add runs/garnet_e8_s04
git commit -m "e8_s04 data"
git push
```

## Round H2: Garnet, about 22 credits

p2_g01 and p2_g02 only if the day check shows a calibration set other than 71340e4b; otherwise run the two e9 sessions and keep the p2 sessions for another day.

### e9_s01: E9 QAOA, 4 µs change (about 6 credits, 32800 shots)

```
python scripts/run_hw2.py --config configs/e9_s01.json --target iqm --mode plan
python scripts/run_hw2.py --config configs/e9_s01.json --target iqm --mode submit --out runs/garnet_e9_s01
python scripts/run_hw2.py --config configs/e9_s01.json --target iqm --mode status --out runs/garnet_e9_s01
python scripts/run_hw2.py --config configs/e9_s01.json --target iqm --mode collect --out runs/garnet_e9_s01
python scripts/fetch_calibration_ids.py --runs runs/garnet_e9_s01
git add runs/garnet_e9_s01
git commit -m "e9_s01 data"
git push
```

### e9_s02: E9 QAOA, 2 µs change (about 6 credits, 32800 shots)

```
python scripts/run_hw2.py --config configs/e9_s02.json --target iqm --mode plan
python scripts/run_hw2.py --config configs/e9_s02.json --target iqm --mode submit --out runs/garnet_e9_s02
python scripts/run_hw2.py --config configs/e9_s02.json --target iqm --mode status --out runs/garnet_e9_s02
python scripts/run_hw2.py --config configs/e9_s02.json --target iqm --mode collect --out runs/garnet_e9_s02
python scripts/fetch_calibration_ids.py --runs runs/garnet_e9_s02
git add runs/garnet_e9_s02
git commit -m "e9_s02 data"
git push
```

### p2_g01: second calibration period, Garnet 1 (about 5 credits, 28000 shots)

```
python scripts/run_hardware.py --config configs/p2_g01.json --target iqm --mode plan
python scripts/run_hardware.py --config configs/p2_g01.json --target iqm --mode submit --out runs/garnet_p2_g01
python scripts/run_hardware.py --config configs/p2_g01.json --target iqm --mode status --out runs/garnet_p2_g01
python scripts/run_hardware.py --config configs/p2_g01.json --target iqm --mode collect --out runs/garnet_p2_g01
python scripts/fetch_calibration_ids.py --runs runs/garnet_p2_g01
git add runs/garnet_p2_g01
git commit -m "p2_g01 data"
git push
```

### p2_g02: second calibration period, Garnet 2 (about 5 credits, 28000 shots)

```
python scripts/run_hardware.py --config configs/p2_g02.json --target iqm --mode plan
python scripts/run_hardware.py --config configs/p2_g02.json --target iqm --mode submit --out runs/garnet_p2_g02
python scripts/run_hardware.py --config configs/p2_g02.json --target iqm --mode status --out runs/garnet_p2_g02
python scripts/run_hardware.py --config configs/p2_g02.json --target iqm --mode collect --out runs/garnet_p2_g02
python scripts/fetch_calibration_ids.py --runs runs/garnet_p2_g02
git add runs/garnet_p2_g02
git commit -m "p2_g02 data"
git push
```

## Round H3: Garnet, then Emerald, about 20 credits

Garnet sessions need a calibration set other than 71340e4b; p2_m01 needs an Emerald day check showing a set other than b578d9a8.

### p2_g03: second calibration period, Garnet 3 (about 5 credits, 28000 shots)

```
python scripts/run_hardware.py --config configs/p2_g03.json --target iqm --mode plan
python scripts/run_hardware.py --config configs/p2_g03.json --target iqm --mode submit --out runs/garnet_p2_g03
python scripts/run_hardware.py --config configs/p2_g03.json --target iqm --mode status --out runs/garnet_p2_g03
python scripts/run_hardware.py --config configs/p2_g03.json --target iqm --mode collect --out runs/garnet_p2_g03
python scripts/fetch_calibration_ids.py --runs runs/garnet_p2_g03
git add runs/garnet_p2_g03
git commit -m "p2_g03 data"
git push
```

### p2_g04: second calibration period, Garnet 4 (about 5 credits, 28000 shots)

```
python scripts/run_hardware.py --config configs/p2_g04.json --target iqm --mode plan
python scripts/run_hardware.py --config configs/p2_g04.json --target iqm --mode submit --out runs/garnet_p2_g04
python scripts/run_hardware.py --config configs/p2_g04.json --target iqm --mode status --out runs/garnet_p2_g04
python scripts/run_hardware.py --config configs/p2_g04.json --target iqm --mode collect --out runs/garnet_p2_g04
python scripts/fetch_calibration_ids.py --runs runs/garnet_p2_g04
git add runs/garnet_p2_g04
git commit -m "p2_g04 data"
git push
```

### p2_m01: second calibration period, Emerald block A (about 10 credits, 28000 shots)

```
python scripts/run_hardware.py --config configs/p2_m01.json --target iqm --mode plan
python scripts/run_hardware.py --config configs/p2_m01.json --target iqm --mode submit --out runs/emerald_p2_m01
python scripts/run_hardware.py --config configs/p2_m01.json --target iqm --mode status --out runs/emerald_p2_m01
python scripts/run_hardware.py --config configs/p2_m01.json --target iqm --mode collect --out runs/emerald_p2_m01
python scripts/fetch_calibration_ids.py --runs runs/emerald_p2_m01
git add runs/emerald_p2_m01
git commit -m "p2_m01 data"
git push
```

## Round H4: Emerald, about 20 credits

Needs an Emerald calibration set other than b578d9a8.

### p2_m02: second calibration period, Emerald block B (about 10 credits, 28000 shots)

```
python scripts/run_hardware.py --config configs/p2_m02.json --target iqm --mode plan
python scripts/run_hardware.py --config configs/p2_m02.json --target iqm --mode submit --out runs/emerald_p2_m02
python scripts/run_hardware.py --config configs/p2_m02.json --target iqm --mode status --out runs/emerald_p2_m02
python scripts/run_hardware.py --config configs/p2_m02.json --target iqm --mode collect --out runs/emerald_p2_m02
python scripts/fetch_calibration_ids.py --runs runs/emerald_p2_m02
git add runs/emerald_p2_m02
git commit -m "p2_m02 data"
git push
```

### p2_m03: second calibration period, Emerald block C (about 10 credits, 28000 shots)

```
python scripts/run_hardware.py --config configs/p2_m03.json --target iqm --mode plan
python scripts/run_hardware.py --config configs/p2_m03.json --target iqm --mode submit --out runs/emerald_p2_m03
python scripts/run_hardware.py --config configs/p2_m03.json --target iqm --mode status --out runs/emerald_p2_m03
python scripts/run_hardware.py --config configs/p2_m03.json --target iqm --mode collect --out runs/emerald_p2_m03
python scripts/fetch_calibration_ids.py --runs runs/emerald_p2_m03
git add runs/emerald_p2_m03
git commit -m "p2_m03 data"
git push
```

## Round H5: Emerald, about 10 credits

Needs an Emerald calibration set other than b578d9a8.

### p2_m04: second calibration period, Emerald block D (about 10 credits, 28000 shots)

```
python scripts/run_hardware.py --config configs/p2_m04.json --target iqm --mode plan
python scripts/run_hardware.py --config configs/p2_m04.json --target iqm --mode submit --out runs/emerald_p2_m04
python scripts/run_hardware.py --config configs/p2_m04.json --target iqm --mode status --out runs/emerald_p2_m04
python scripts/run_hardware.py --config configs/p2_m04.json --target iqm --mode collect --out runs/emerald_p2_m04
python scripts/fetch_calibration_ids.py --runs runs/emerald_p2_m04
git add runs/emerald_p2_m04
git commit -m "p2_m04 data"
git push
```

## Round H6: Garnet, about 20 credits

### e10_s01: E10 localized two-sided change on one qubit (about 10 credits, 56000 shots)

```
python scripts/run_hardware.py --config configs/e10_s01.json --target iqm --mode plan
python scripts/run_hardware.py --config configs/e10_s01.json --target iqm --mode submit --out runs/garnet_e10_s01
python scripts/run_hardware.py --config configs/e10_s01.json --target iqm --mode status --out runs/garnet_e10_s01
python scripts/run_hardware.py --config configs/e10_s01.json --target iqm --mode collect --out runs/garnet_e10_s01
python scripts/fetch_calibration_ids.py --runs runs/garnet_e10_s01
git add runs/garnet_e10_s01
git commit -m "e10_s01 data"
git push
```

### e10_s02: E10 localized two-sided change on one qubit (about 10 credits, 56000 shots)

```
python scripts/run_hardware.py --config configs/e10_s02.json --target iqm --mode plan
python scripts/run_hardware.py --config configs/e10_s02.json --target iqm --mode submit --out runs/garnet_e10_s02
python scripts/run_hardware.py --config configs/e10_s02.json --target iqm --mode status --out runs/garnet_e10_s02
python scripts/run_hardware.py --config configs/e10_s02.json --target iqm --mode collect --out runs/garnet_e10_s02
python scripts/fetch_calibration_ids.py --runs runs/garnet_e10_s02
git add runs/garnet_e10_s02
git commit -m "e10_s02 data"
git push
```

## Round H7: Garnet, about 22 credits

### e10_s03: E10 localized two-sided change on one qubit (about 10 credits, 56000 shots)

```
python scripts/run_hardware.py --config configs/e10_s03.json --target iqm --mode plan
python scripts/run_hardware.py --config configs/e10_s03.json --target iqm --mode submit --out runs/garnet_e10_s03
python scripts/run_hardware.py --config configs/e10_s03.json --target iqm --mode status --out runs/garnet_e10_s03
python scripts/run_hardware.py --config configs/e10_s03.json --target iqm --mode collect --out runs/garnet_e10_s03
python scripts/fetch_calibration_ids.py --runs runs/garnet_e10_s03
git add runs/garnet_e10_s03
git commit -m "e10_s03 data"
git push
```

### e11_s01: E11 correlated pair change (about 6 credits, 28000 shots)

```
python scripts/run_hardware.py --config configs/e11_s01.json --target iqm --mode plan
python scripts/run_hardware.py --config configs/e11_s01.json --target iqm --mode submit --out runs/garnet_e11_s01
python scripts/run_hardware.py --config configs/e11_s01.json --target iqm --mode status --out runs/garnet_e11_s01
python scripts/run_hardware.py --config configs/e11_s01.json --target iqm --mode collect --out runs/garnet_e11_s01
python scripts/fetch_calibration_ids.py --runs runs/garnet_e11_s01
git add runs/garnet_e11_s01
git commit -m "e11_s01 data"
git push
```

### e11_s02: E11 correlated pair change (about 6 credits, 28000 shots)

```
python scripts/run_hardware.py --config configs/e11_s02.json --target iqm --mode plan
python scripts/run_hardware.py --config configs/e11_s02.json --target iqm --mode submit --out runs/garnet_e11_s02
python scripts/run_hardware.py --config configs/e11_s02.json --target iqm --mode status --out runs/garnet_e11_s02
python scripts/run_hardware.py --config configs/e11_s02.json --target iqm --mode collect --out runs/garnet_e11_s02
python scripts/fetch_calibration_ids.py --runs runs/garnet_e11_s02
git add runs/garnet_e11_s02
git commit -m "e11_s02 data"
git push
```

## Round H8: Garnet, about 24 credits

### e11_s03: E11 correlated pair change (about 6 credits, 28000 shots)

```
python scripts/run_hardware.py --config configs/e11_s03.json --target iqm --mode plan
python scripts/run_hardware.py --config configs/e11_s03.json --target iqm --mode submit --out runs/garnet_e11_s03
python scripts/run_hardware.py --config configs/e11_s03.json --target iqm --mode status --out runs/garnet_e11_s03
python scripts/run_hardware.py --config configs/e11_s03.json --target iqm --mode collect --out runs/garnet_e11_s03
python scripts/fetch_calibration_ids.py --runs runs/garnet_e11_s03
git add runs/garnet_e11_s03
git commit -m "e11_s03 data"
git push
```

### e12_s01: E12 state-dependent change (about 6 credits, 28000 shots)

```
python scripts/run_hw2.py --config configs/e12_s01.json --target iqm --mode plan
python scripts/run_hw2.py --config configs/e12_s01.json --target iqm --mode submit --out runs/garnet_e12_s01
python scripts/run_hw2.py --config configs/e12_s01.json --target iqm --mode status --out runs/garnet_e12_s01
python scripts/run_hw2.py --config configs/e12_s01.json --target iqm --mode collect --out runs/garnet_e12_s01
python scripts/fetch_calibration_ids.py --runs runs/garnet_e12_s01
git add runs/garnet_e12_s01
git commit -m "e12_s01 data"
git push
```

### e12_s02: E12 state-dependent change (about 6 credits, 28000 shots)

```
python scripts/run_hw2.py --config configs/e12_s02.json --target iqm --mode plan
python scripts/run_hw2.py --config configs/e12_s02.json --target iqm --mode submit --out runs/garnet_e12_s02
python scripts/run_hw2.py --config configs/e12_s02.json --target iqm --mode status --out runs/garnet_e12_s02
python scripts/run_hw2.py --config configs/e12_s02.json --target iqm --mode collect --out runs/garnet_e12_s02
python scripts/fetch_calibration_ids.py --runs runs/garnet_e12_s02
git add runs/garnet_e12_s02
git commit -m "e12_s02 data"
git push
```

### e12_s03: E12 state-dependent change (about 6 credits, 28000 shots)

```
python scripts/run_hw2.py --config configs/e12_s03.json --target iqm --mode plan
python scripts/run_hw2.py --config configs/e12_s03.json --target iqm --mode submit --out runs/garnet_e12_s03
python scripts/run_hw2.py --config configs/e12_s03.json --target iqm --mode status --out runs/garnet_e12_s03
python scripts/run_hw2.py --config configs/e12_s03.json --target iqm --mode collect --out runs/garnet_e12_s03
python scripts/fetch_calibration_ids.py --runs runs/garnet_e12_s03
git add runs/garnet_e12_s03
git commit -m "e12_s03 data"
git push
```

## Analyses (Claude runs these from the pushed data)

```
python scripts/analyze_hw2.py e8 --runs runs/garnet_e8_s01 runs/garnet_e8_s02 runs/garnet_e8_s03 runs/garnet_e8_s04 --configs configs/e8_s01.json configs/e8_s02.json configs/e8_s03.json configs/e8_s04.json
python scripts/analyze_hw2.py e9 --runs runs/garnet_e9_s01 runs/garnet_e9_s02 --configs configs/e9_s01.json configs/e9_s02.json
python scripts/analyze_hw2.py period2 --runs runs/garnet_p2_g01 runs/garnet_p2_g02 runs/garnet_p2_g03 runs/garnet_p2_g04 runs/emerald_p2_m01 runs/emerald_p2_m02 runs/emerald_p2_m03 runs/emerald_p2_m04
python scripts/analyze_hw2.py local --runs runs/garnet_e10_s01 runs/garnet_e10_s02 runs/garnet_e10_s03 runs/garnet_e11_s01 runs/garnet_e11_s02 runs/garnet_e11_s03 runs/garnet_e12_s01 runs/garnet_e12_s02 runs/garnet_e12_s03 --configs configs/e10_s01.json configs/e10_s02.json configs/e10_s03.json configs/e11_s01.json configs/e11_s02.json configs/e11_s03.json configs/e12_s01.json configs/e12_s02.json configs/e12_s03.json
```
