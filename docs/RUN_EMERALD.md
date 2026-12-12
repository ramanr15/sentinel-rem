# Running the Emerald sessions (Windows cmd)

Rounds 3 and 4 of the prospective certified replication (`docs/PLAN_CERTIFIED.md`).
Each round is four sessions, about 30 credits. Each session is 28,000 shots in 2 jobs.
Once a round is submitted the laptop can be closed; the jobs run on IQM's side.

## 0. Every new cmd window

    cd /d "C:\Users\Raman R\Downloads\sentinel-rem"
    .venv\Scripts\activate
    set IQM_TOKEN=<your token>

Never paste the `set IQM_TOKEN` line anywhere, and never put the token in a file.

## 1. Get the files and check the freeze

Extract the update zip into the project folder (replace files when asked), then:

    git pull
    python scripts/verify_freeze.py

It must print `OK: code matches the freeze`. If not, stop and paste the output.

---

## Round 3: em_s01 to em_s04

### 2. Choose the four blocks (no credits)

    python scripts/pick_emerald_layouts.py --round 3

It runs the layout ranking four times and saves a block into each of `em_s01` to `em_s04`,
each sharing no qubit with the earlier ones; if none is left for a session, it takes the best
block sharing at most one qubit with each earlier one. Run again after a stop, it keeps the
blocks already saved and continues.

**Paste the whole output here and wait for my OK before going on.**

### 3. Plan the four sessions (no credits)

    python scripts/run_hardware.py --config configs/em_s01.json --target iqm --mode plan
    python scripts/run_hardware.py --config configs/em_s02.json --target iqm --mode plan
    python scripts/run_hardware.py --config configs/em_s03.json --target iqm --mode plan
    python scripts/run_hardware.py --config configs/em_s04.json --target iqm --mode plan

Each should show `"total_shots": 28000`, two jobs, and the `layout_physical` that step 2
printed for that session. In the Resonance calculator, choose **Emerald** and enter the two
`calculator_entries` (the same for every session), then multiply by 4. Start only if your
balance covers that total.

### 4. Push before submitting

    git add -A
    git commit -m "Emerald round 3: layouts"
    git push

### 5. Submit, one at a time

    python scripts/run_hardware.py --config configs/em_s01.json --target iqm --mode submit --out runs/emerald_em_s01
    python scripts/run_hardware.py --config configs/em_s02.json --target iqm --mode submit --out runs/emerald_em_s02
    python scripts/run_hardware.py --config configs/em_s03.json --target iqm --mode submit --out runs/emerald_em_s03
    python scripts/run_hardware.py --config configs/em_s04.json --target iqm --mode submit --out runs/emerald_em_s04

Check the balance after each one, and submit the next only if it still covers a whole
session. The folder names must start with `emerald_`: the analysis reads the device from
them. A session not submitted today runs another day with the same config.

Do not open `injection_sealed.json` in any run folder.

### 6. Push the job IDs

    git add -A
    git commit -m "Emerald round 3 submitted"
    git push

### 7. Collect (after the jobs finish)

    python scripts/run_hardware.py --config configs/em_s01.json --target iqm --mode status --out runs/emerald_em_s01
    python scripts/run_hardware.py --config configs/em_s01.json --target iqm --mode collect --out runs/emerald_em_s01

Same for s02, s03 and s04: change both the config and the `--out` folder. One command per
line. If a job shows FAILED or ERROR, paste the status output here first.

### 8. Calibration-set IDs (same day) and push

    python scripts/fetch_calibration_ids.py --runs runs/emerald_em_s01 runs/emerald_em_s02 runs/emerald_em_s03 runs/emerald_em_s04
    git add -A
    git commit -m "Emerald round 3 data"
    git push

---

## Round 4: em_s05 to em_s08 (same blocks, same order)

    python scripts/pick_emerald_layouts.py --round 4

It checks that the four round-3 blocks are still candidates today and copies them into
`em_s05` to `em_s08` (s05 = s01's block, and so on). If it says a block is no longer a
candidate, it changes nothing: paste the output here.

Then steps 3 to 8 again with s05 to s08 and `runs/emerald_em_s05` to `runs/emerald_em_s08`.

---

## After both rounds

Tell me once round 4 is pushed. I'll run the frozen analysis once on all sixteen sessions:

    python scripts/analyze_certified.py --runs runs/garnet_e1_s09 ... runs/emerald_em_s08 --config configs/e1_s09.json --out results/certified_prospective

Please don't run it yourself, and don't look at any per-session results before then.
