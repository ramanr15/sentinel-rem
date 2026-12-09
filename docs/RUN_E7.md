# Running E7 (Windows cmd)

Three sessions, about 20 credits in total, all on the same day. Plan: `docs/PLAN_E7.md`.
Each session is submitted and then runs on IQM's side, so the laptop can be closed once all
three are submitted. Come back later to collect.

## 0. Every new cmd window

    cd /d "C:\Users\Raman R\Downloads\sentinel-rem"
    .venv\Scripts\activate
    set IQM_TOKEN=<your token>

Never paste the `set IQM_TOKEN` line anywhere, and never put the token in a file.

## 1. Get the E7 files and check the freeze

Extract the update zip into the project folder (replace files when asked), then:

    git pull
    python scripts/verify_freeze.py

It must print `OK: code matches the freeze`. If it does not, stop and send the output.

## 2. Check that block E is usable today (no credits)

    python scripts/pick_layout.py --config configs/e7_s01.json --target iqm --allow-missing-cz

Do **not** add `--save`. The configs already hold block E, layout `[5, 10, 15, 6, 11, 16]`
(QB6, QB11, QB16, QB7, QB12, QB17).

Look for the line with `layout=[5, 10, 15, 6, 11, 16]`.

* Listed, and its `readout_err_mean` is 0.04 or less: carry on to step 3.
* Missing from the list, or `readout_err_mean` above 0.04: stop and paste the output here.
  The plan then moves all three sessions to the top-ranked block, and that change has to
  be written into the plan before anything is submitted.

If you're unsure, paste the output here before going on.

## 3. Plan the three sessions (no credits)

    python scripts/run_hardware.py --config configs/e7_s01.json --target iqm --mode plan
    python scripts/run_hardware.py --config configs/e7_s02.json --target iqm --mode plan
    python scripts/run_hardware.py --config configs/e7_s03.json --target iqm --mode plan

Each should show `"total_shots": 35200`, three jobs, and `layout_physical` equal to
`[5, 10, 15, 6, 11, 16]`. Put each session's three `calculator_entries` in the Resonance
calculator. Expect about 6–7 credits per session.

Check your balance. Start only if it covers all three sessions plus 7.

## 4. Push the plan before submitting

    git add -A
    git commit -m "E7 plan, analysis script and layout"
    git push

The plan has to be on GitHub before the first session is submitted.

## 5. Submit, one session at a time

    python scripts/run_hardware.py --config configs/e7_s01.json --target iqm --mode submit --out runs/garnet_e7_s01

Check the balance. If at least 7 credits are left:

    python scripts/run_hardware.py --config configs/e7_s02.json --target iqm --mode submit --out runs/garnet_e7_s02

Check again. If at least 7 are left:

    python scripts/run_hardware.py --config configs/e7_s03.json --target iqm --mode submit --out runs/garnet_e7_s03

If the balance runs short, stop there. A session not submitted today moves to the next
hardware day with the same config and seed.

Do not open `injection_sealed.json` in any run folder. It holds the hidden change batch.

## 6. Collect (after the jobs finish)

    python scripts/run_hardware.py --config configs/e7_s01.json --target iqm --mode status --out runs/garnet_e7_s01
    python scripts/run_hardware.py --config configs/e7_s01.json --target iqm --mode collect --out runs/garnet_e7_s01

Same for s02 and s03 (change both the config and the `--out` folder). If a job shows
FAILED or ERROR, run the submit line again with `--resubmit-failed` added at the end.

## 7. Calibration-set IDs (same day)

    python scripts/fetch_calibration_ids.py --runs runs/garnet_e7_s01 runs/garnet_e7_s02 runs/garnet_e7_s03

Run this on the day: IQM drops old jobs after a while (the 6 December ones are already gone).

## 8. Push the data

    git add -A
    git commit -m "E7 data"
    git push

Then tell me it's pushed. I'll run `scripts/analyze_e7.py` from the pushed data and add the
result to the paper. Please don't run the analysis yourself.
