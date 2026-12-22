# Running the reruns (Windows cmd)

Plan: `docs/PLAN_RERUNS.md`. Four rounds, about 71 credits in all. **Every submit goes through
`scripts/run_guarded.py`**, which checks the block and the calibration set right before
submitting and refuses if either fails, with no credits spent. `plan`, `status` and
`collect` pass straight through the same script.

## Every new cmd window

```
cd /d "C:\Users\Raman R\Downloads\sentinel-rem"
.venv\Scripts\activate
set IQM_TOKEN=<your token>
```

## Once, before anything else: freeze and push

Extract the update zip into the project folder (replace files when asked), then:

```
git pull
python scripts/verify_freeze_reruns.py
git add -A
git commit -m "Rerun plan: submission audit, guard, reruns of six unverified sessions, frozen"
git push
```

`verify_freeze_reruns.py` must print four OK lines: code, programme 2, programme 3 and reruns.

## Rules

* Run `plan` first, check `total_shots` and `layout_physical`, and put `calculator_entries` in the calculator.
* One session at a time, with the balance covering its cost plus 2 credits.
* If the guard prints `NOT SUBMITTED`, nothing was spent; paste the output to Claude and move to the next session.
* A failed job: do not resubmit it and do not use `--resubmit-failed`. Paste the output to Claude.
* Never open `injection_sealed.json`.

## Round R1: Garnet, about 20 credits

```
python scripts/verify_freeze_reruns.py
python scripts/check_hw2_day.py --device garnet
```

### e10_s01r (about 10 credits, 56000 shots)

```
python scripts/run_guarded.py --config configs/e10_s01r.json --target iqm --mode plan
python scripts/run_guarded.py --config configs/e10_s01r.json --target iqm --mode submit --out runs/garnet_e10_s01r
python scripts/run_guarded.py --config configs/e10_s01r.json --target iqm --mode status --out runs/garnet_e10_s01r
python scripts/run_guarded.py --config configs/e10_s01r.json --target iqm --mode collect --out runs/garnet_e10_s01r
python scripts/fetch_calibration_ids.py --runs runs/garnet_e10_s01r
git add runs/garnet_e10_s01r
git commit -m "e10_s01r data"
git push
```

### e10_s02r (about 10 credits, 56000 shots)

```
python scripts/run_guarded.py --config configs/e10_s02r.json --target iqm --mode plan
python scripts/run_guarded.py --config configs/e10_s02r.json --target iqm --mode submit --out runs/garnet_e10_s02r
python scripts/run_guarded.py --config configs/e10_s02r.json --target iqm --mode status --out runs/garnet_e10_s02r
python scripts/run_guarded.py --config configs/e10_s02r.json --target iqm --mode collect --out runs/garnet_e10_s02r
python scripts/fetch_calibration_ids.py --runs runs/garnet_e10_s02r
git add runs/garnet_e10_s02r
git commit -m "e10_s02r data"
git push
```

## Round R2: Emerald, about 20 credits

```
python scripts/verify_freeze_reruns.py
python scripts/check_hw2_day.py --device emerald
```

### p2_m02r (about 10 credits, 28000 shots)

```
python scripts/run_guarded.py --config configs/p2_m02r.json --target iqm --mode plan
python scripts/run_guarded.py --config configs/p2_m02r.json --target iqm --mode submit --out runs/emerald_p2_m02r
python scripts/run_guarded.py --config configs/p2_m02r.json --target iqm --mode status --out runs/emerald_p2_m02r
python scripts/run_guarded.py --config configs/p2_m02r.json --target iqm --mode collect --out runs/emerald_p2_m02r
python scripts/fetch_calibration_ids.py --runs runs/emerald_p2_m02r
git add runs/emerald_p2_m02r
git commit -m "p2_m02r data"
git push
```

### p2_m03r (about 10 credits, 28000 shots)

```
python scripts/run_guarded.py --config configs/p2_m03r.json --target iqm --mode plan
python scripts/run_guarded.py --config configs/p2_m03r.json --target iqm --mode submit --out runs/emerald_p2_m03r
python scripts/run_guarded.py --config configs/p2_m03r.json --target iqm --mode status --out runs/emerald_p2_m03r
python scripts/run_guarded.py --config configs/p2_m03r.json --target iqm --mode collect --out runs/emerald_p2_m03r
python scripts/fetch_calibration_ids.py --runs runs/emerald_p2_m03r
git add runs/emerald_p2_m03r
git commit -m "p2_m03r data"
git push
```

## Round R3: Emerald, about 20 credits

```
python scripts/verify_freeze_reruns.py
python scripts/check_hw2_day.py --device emerald
```

### p2_m01r (about 10 credits, 28000 shots)

```
python scripts/run_guarded.py --config configs/p2_m01r.json --target iqm --mode plan
python scripts/run_guarded.py --config configs/p2_m01r.json --target iqm --mode submit --out runs/emerald_p2_m01r
python scripts/run_guarded.py --config configs/p2_m01r.json --target iqm --mode status --out runs/emerald_p2_m01r
python scripts/run_guarded.py --config configs/p2_m01r.json --target iqm --mode collect --out runs/emerald_p2_m01r
python scripts/fetch_calibration_ids.py --runs runs/emerald_p2_m01r
git add runs/emerald_p2_m01r
git commit -m "p2_m01r data"
git push
```

### p2_m04r (about 10 credits, 28000 shots)

```
python scripts/run_guarded.py --config configs/p2_m04r.json --target iqm --mode plan
python scripts/run_guarded.py --config configs/p2_m04r.json --target iqm --mode submit --out runs/emerald_p2_m04r
python scripts/run_guarded.py --config configs/p2_m04r.json --target iqm --mode status --out runs/emerald_p2_m04r
python scripts/run_guarded.py --config configs/p2_m04r.json --target iqm --mode collect --out runs/emerald_p2_m04r
python scripts/fetch_calibration_ids.py --runs runs/emerald_p2_m04r
git add runs/emerald_p2_m04r
git commit -m "p2_m04r data"
git push
```

## Round R4: Emerald, about 11 credits

```
python scripts/verify_freeze_reruns.py
python scripts/check_hw2_day.py --device emerald
```

### e14_m02 (about 11 credits, 32800 shots)

```
python scripts/run_guarded.py --config configs/e14_m02.json --target iqm --mode plan
python scripts/run_guarded.py --config configs/e14_m02.json --target iqm --mode submit --out runs/emerald_e14_m02
python scripts/run_guarded.py --config configs/e14_m02.json --target iqm --mode status --out runs/emerald_e14_m02
python scripts/run_guarded.py --config configs/e14_m02.json --target iqm --mode collect --out runs/emerald_e14_m02
python scripts/fetch_calibration_ids.py --runs runs/emerald_e14_m02
git add runs/emerald_e14_m02
git commit -m "e14_m02 data"
git push
```

## Analyses (Claude runs these from the pushed data)

```
python scripts/audit_submission_checks.py
python scripts/analyze_reruns.py period2
python scripts/analyze_reruns.py local
python scripts/analyze_hw3.py qaoa
```
