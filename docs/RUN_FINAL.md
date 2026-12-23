# Final hardware list (as of 23 Dec 2026)

Done: R1 (e10_s01r, e10_s02r, Garnet, 22 Dec). Remaining: 12 sessions, about 133 credits.

| Round | Session | Device / block | Credits | Notes |
|---|---|---|---|---|
| R2 | p2_m02r | Emerald B | ~10 | rerun of an unaudited session |
| R2 | p2_m03r | Emerald C | ~10 | rerun of an unaudited session |
| R3 | p2_m01r | Emerald A | ~10 | rerun; block A failing since 19 Dec |
| R3 | p2_m04r | Emerald D | ~10 | rerun; block D failing |
| R4 | e14_m02 | Emerald D | ~11 | after 24 Dec a deviation moves it to the best usable block |
| H12 | e13_live_a | Garnet E | ~21 | 4 h natural-drift run, one job every 20 min |
| H13 | e13_live_b | Garnet E | ~21 | same, on a different day from H12 |
| R5 | e16_g01 | Garnet E | ~5 | E16: one-qubit change, channel-local restarts (docs/PLAN_E16.md) |
| R5 | e16_g02 | Garnet E | ~5 | E16; a different day from e16_g01 |
| R6 | e16_m01 | Emerald B | ~10 | E16 |
| R6 | e16_m02 | Emerald C | ~10 | E16 |
| R6 | e16_m03 | Emerald D | ~10 | E16 |
| | **Total** | | **~133** | reruns and e14_m02 ~51, live runs ~42, E16 ~40 |


## Today, 23 Dec 2026: order from the provider snapshots

Snapshots (planning only; the guard re-checks the live set at submission):
Garnet set d46ea140 at 02:55 UTC, block E readout error 0.034 (limit 0.04); QB11 and QB16 have
P(0|1) of 0.094 and 0.070, so block E is a good place to look for natural drift.
Emerald set 023d35ff at 05:14 UTC: A 0.019, B 0.016, C 0.015, D 0.029; all four blocks have
readout data again (A and D had none since 19 Dec). D includes QB40 with P(0|1) = 0.10.

1. Commit and push update 69 first (E16 must be in the repository before any E16 session).
2. Emerald, while A and D are usable: p2_m01r (A), p2_m04r (D), then p2_m02r (B), p2_m03r (C),
   then e14_m02 (D, as planned; the move after 24 Dec is not needed if D is usable).
3. Garnet: start e13_live_a (4 h, one job every 20 min). Do not run other Garnet sessions while
   it runs; run e16_g01 before or after it.
4. Emerald E16: e16_m01 (B), e16_m02 (C), e16_m03 (D).
Each Emerald session needs its own check_hw2_day.py output showing the block usable.
About 107 credits if all of it runs today; stop at any point and continue on the next day in
the same order.

## Every new cmd window

```
cd /d "C:\Users\Raman R\Downloads\sentinel-rem"
.venv\Scripts\activate
set IQM_TOKEN=<your token>
git pull
```

## Every hardware day, before any session (no credits)

```
python scripts/verify_freeze_e16.py
python scripts/check_hw2_day.py --device emerald
```

`verify_freeze_e16.py` also runs every earlier freeze check; all lines must say OK.

Use `--device garnet` on a Garnet day. Paste the output to Claude. Run only sessions whose block shows `usable`; the guard checks again at submission and refuses with no credits spent.

## Rules

* `plan` first; check `total_shots` and `layout_physical`.
* Balance must cover the session plus 2 credits; one session at a time.
* `NOT SUBMITTED` from the guard: nothing spent; paste it to Claude, go to the next session.
* A failed job: never resubmit it; paste the status output to Claude.
* Never open `injection_sealed.json`.

## R2: p2_m02r (Emerald block B, ~10 credits, 28000 shots)

```
python scripts/run_guarded.py --config configs/p2_m02r.json --target iqm --mode plan
python scripts/run_guarded.py --config configs/p2_m02r.json --target iqm --mode submit --out runs/emerald_p2_m02r
python scripts/run_guarded.py --config configs/p2_m02r.json --target iqm --mode status --out runs/emerald_p2_m02r
python scripts/run_guarded.py --config configs/p2_m02r.json --target iqm --mode collect --out runs/emerald_p2_m02r
python scripts/fetch_calibration_ids.py --runs runs/emerald_p2_m02r
git add runs/emerald_p2_m02r runs/hw2_day_check_emerald.json
git commit -m "p2_m02r data"
git push
```

## R2: p2_m03r (Emerald block C, ~10 credits, 28000 shots)

```
python scripts/run_guarded.py --config configs/p2_m03r.json --target iqm --mode plan
python scripts/run_guarded.py --config configs/p2_m03r.json --target iqm --mode submit --out runs/emerald_p2_m03r
python scripts/run_guarded.py --config configs/p2_m03r.json --target iqm --mode status --out runs/emerald_p2_m03r
python scripts/run_guarded.py --config configs/p2_m03r.json --target iqm --mode collect --out runs/emerald_p2_m03r
python scripts/fetch_calibration_ids.py --runs runs/emerald_p2_m03r
git add runs/emerald_p2_m03r runs/hw2_day_check_emerald.json
git commit -m "p2_m03r data"
git push
```

## R3: p2_m01r (Emerald block A, ~10 credits, 28000 shots)

```
python scripts/run_guarded.py --config configs/p2_m01r.json --target iqm --mode plan
python scripts/run_guarded.py --config configs/p2_m01r.json --target iqm --mode submit --out runs/emerald_p2_m01r
python scripts/run_guarded.py --config configs/p2_m01r.json --target iqm --mode status --out runs/emerald_p2_m01r
python scripts/run_guarded.py --config configs/p2_m01r.json --target iqm --mode collect --out runs/emerald_p2_m01r
python scripts/fetch_calibration_ids.py --runs runs/emerald_p2_m01r
git add runs/emerald_p2_m01r runs/hw2_day_check_emerald.json
git commit -m "p2_m01r data"
git push
```

## R3: p2_m04r (Emerald block D, ~10 credits, 28000 shots)

```
python scripts/run_guarded.py --config configs/p2_m04r.json --target iqm --mode plan
python scripts/run_guarded.py --config configs/p2_m04r.json --target iqm --mode submit --out runs/emerald_p2_m04r
python scripts/run_guarded.py --config configs/p2_m04r.json --target iqm --mode status --out runs/emerald_p2_m04r
python scripts/run_guarded.py --config configs/p2_m04r.json --target iqm --mode collect --out runs/emerald_p2_m04r
python scripts/fetch_calibration_ids.py --runs runs/emerald_p2_m04r
git add runs/emerald_p2_m04r runs/hw2_day_check_emerald.json
git commit -m "p2_m04r data"
git push
```

## R4: e14_m02 (Emerald block D, ~11 credits, 32800 shots)

```
python scripts/run_guarded.py --config configs/e14_m02.json --target iqm --mode plan
python scripts/run_guarded.py --config configs/e14_m02.json --target iqm --mode submit --out runs/emerald_e14_m02
python scripts/run_guarded.py --config configs/e14_m02.json --target iqm --mode status --out runs/emerald_e14_m02
python scripts/run_guarded.py --config configs/e14_m02.json --target iqm --mode collect --out runs/emerald_e14_m02
python scripts/fetch_calibration_ids.py --runs runs/emerald_e14_m02
git add runs/emerald_e14_m02 runs/hw2_day_check_emerald.json
git commit -m "e14_m02 data"
git push
```

## H12: e13_live_a (Garnet block E, ~21 credits, 4 hours)

Keep the laptop on, plugged in and online. If interrupted, run the same command again; it resumes. If the balance falls below 2 credits, stop with Ctrl+C.

```
python scripts/check_hw2_day.py --device garnet
python scripts/run_live.py --config configs/e13_live_a.json --target iqm --out runs/garnet_e13_live_a
python scripts/fetch_calibration_ids.py --runs runs/garnet_e13_live_a
git add runs/garnet_e13_live_a runs/hw2_day_check_garnet.json
git commit -m "e13_live_a data"
git push
```

## H13: e13_live_b (Garnet block E, ~21 credits, 4 hours)

Keep the laptop on, plugged in and online. If interrupted, run the same command again; it resumes. If the balance falls below 2 credits, stop with Ctrl+C. Run on a different day from H12.

```
python scripts/check_hw2_day.py --device garnet
python scripts/run_live.py --config configs/e13_live_b.json --target iqm --out runs/garnet_e13_live_b
python scripts/fetch_calibration_ids.py --runs runs/garnet_e13_live_b
git add runs/garnet_e13_live_b runs/hw2_day_check_garnet.json
git commit -m "e13_live_b data"
git push
```

## After the data are pushed (Claude runs these)

```
python scripts/audit_submission_checks.py
python scripts/analyze_reruns.py period2
python scripts/clustered_summary.py
python scripts/hierarchical_summary.py
python scripts/analyze_hw3.py qaoa
python scripts/analyze_hw3.py live
```

E13 already compares static, periodic recalibration (every 4 batches), fixed windows, the conventional window + alarm, S-PRE and S-CERT on the same counts; no change to the frozen plan is needed.

## E16 (rounds R5 and R6): before the first E16 session

E16 must be committed and pushed before any E16 session (plan before data). Run e16_g01 and
e16_g02 on two different Garnet days. Emerald E16 sessions may share a day with R2 to R4 sessions
if their blocks are usable.

## R5: e16_g01 (Garnet block E, ~5 credits, 28000 shots)

```
python scripts/run_guarded.py --config configs/e16_g01.json --target iqm --mode plan
python scripts/run_guarded.py --config configs/e16_g01.json --target iqm --mode submit --out runs/garnet_e16_g01
python scripts/run_guarded.py --config configs/e16_g01.json --target iqm --mode status --out runs/garnet_e16_g01
python scripts/run_guarded.py --config configs/e16_g01.json --target iqm --mode collect --out runs/garnet_e16_g01
python scripts/fetch_calibration_ids.py --runs runs/garnet_e16_g01
git add runs/garnet_e16_g01 runs/hw2_day_check_garnet.json
git commit -m "e16_g01 data"
git push
```

## R5: e16_g02 (Garnet block E, ~5 credits, 28000 shots)

```
python scripts/run_guarded.py --config configs/e16_g02.json --target iqm --mode plan
python scripts/run_guarded.py --config configs/e16_g02.json --target iqm --mode submit --out runs/garnet_e16_g02
python scripts/run_guarded.py --config configs/e16_g02.json --target iqm --mode status --out runs/garnet_e16_g02
python scripts/run_guarded.py --config configs/e16_g02.json --target iqm --mode collect --out runs/garnet_e16_g02
python scripts/fetch_calibration_ids.py --runs runs/garnet_e16_g02
git add runs/garnet_e16_g02 runs/hw2_day_check_garnet.json
git commit -m "e16_g02 data"
git push
```

## R6: e16_m01 (Emerald block B, ~10 credits, 28000 shots)

```
python scripts/run_guarded.py --config configs/e16_m01.json --target iqm --mode plan
python scripts/run_guarded.py --config configs/e16_m01.json --target iqm --mode submit --out runs/emerald_e16_m01
python scripts/run_guarded.py --config configs/e16_m01.json --target iqm --mode status --out runs/emerald_e16_m01
python scripts/run_guarded.py --config configs/e16_m01.json --target iqm --mode collect --out runs/emerald_e16_m01
python scripts/fetch_calibration_ids.py --runs runs/emerald_e16_m01
git add runs/emerald_e16_m01 runs/hw2_day_check_emerald.json
git commit -m "e16_m01 data"
git push
```

## R6: e16_m02 (Emerald block C, ~10 credits, 28000 shots)

```
python scripts/run_guarded.py --config configs/e16_m02.json --target iqm --mode plan
python scripts/run_guarded.py --config configs/e16_m02.json --target iqm --mode submit --out runs/emerald_e16_m02
python scripts/run_guarded.py --config configs/e16_m02.json --target iqm --mode status --out runs/emerald_e16_m02
python scripts/run_guarded.py --config configs/e16_m02.json --target iqm --mode collect --out runs/emerald_e16_m02
python scripts/fetch_calibration_ids.py --runs runs/emerald_e16_m02
git add runs/emerald_e16_m02 runs/hw2_day_check_emerald.json
git commit -m "e16_m02 data"
git push
```

## R6: e16_m03 (Emerald block D, ~10 credits, 28000 shots)

```
python scripts/run_guarded.py --config configs/e16_m03.json --target iqm --mode plan
python scripts/run_guarded.py --config configs/e16_m03.json --target iqm --mode submit --out runs/emerald_e16_m03
python scripts/run_guarded.py --config configs/e16_m03.json --target iqm --mode status --out runs/emerald_e16_m03
python scripts/run_guarded.py --config configs/e16_m03.json --target iqm --mode collect --out runs/emerald_e16_m03
python scripts/fetch_calibration_ids.py --runs runs/emerald_e16_m03
git add runs/emerald_e16_m03 runs/hw2_day_check_emerald.json
git commit -m "e16_m03 data"
git push
```
