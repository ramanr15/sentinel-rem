# Running the IQM sessions (free tier, 30 credits a month)

Commands are for Windows Command Prompt inside the project folder with `.venv`
active. In PowerShell use `$env:IQM_TOKEN="..."` instead of `set`.

## 0. Every time you open a new terminal

```
.venv\Scripts\activate
set IQM_TOKEN=your-token
```

Never put the token in a file in this folder.

## 1. Check the cost with the Resonance calculator (free)

The session is sent as **two jobs** (`"pack": true`): the calibration block and
all batches, so the fixed per-job overhead (~3.7 s) is paid twice, and each job
stays under the 100-circuit limit. Enter in the calculator of the device you use
(set `"quantum_computer"` to `"garnet"` or `"emerald"` in the config):

| entry | jobs | circuits per job | shots per circuit |
|---|---|---|---|
| calibration block | 1 | 4 | 2800 |
| batches | 1 | 84 | 200 |
| injection check | 1 | 3 | 300 |

Pre-registered shots rule: use 200 shots if session + check + 2-credit margin
fits your balance; otherwise try 175, then 150 (change `"shots"` in the config and
re-enter the session line in the calculator). `--mode plan` prints the exact
calculator entry for the current config.

## 2. Choose the qubits (free)

```
python scripts/pick_layout.py --config configs/iqm_free_tier.json --target iqm --save
python scripts/run_hardware.py --config configs/iqm_free_tier.json --target iqm --mode plan
```

`pick_layout.py` reads IQM's calibration data, ranks every connected 2×3 block and
writes the best one into the config (the pre-registered layout rule). Keep the
printed table and `runs/layout_choice.json`, and take a dashboard screenshot.
If it cannot read the calibration data, it says so: then pick a 2×3 block by hand
from the benchmarking page and enter its indices (QB number minus 1).

The plan should show your layout and `"packed_submission"` with 2 jobs.

## 3. Injection check (about 1–1.3 credits)

```
python scripts/check_injection.py --config configs/iqm_free_tier.json --target iqm --mode submit --delays 0 4 8 --shots 300
```

You can close the laptop now. Later:

```
python scripts/check_injection.py --config configs/iqm_free_tier.json --target iqm --mode collect
```

Choose the delay whose mean e1 is **0.08–0.12 above** the 0-µs value and put it in
`"delay_us"`. If even 8 µs raises e1 by less than 0.05, set `"mode": "xx"` in the
`inject` block and repeat the check with that mode. Compare the credits actually
used with what `fit_cost.py` predicted; if they differ by more than 20%, rerun
`fit_cost.py` before the session.

## 4. Freeze the plan (free, required)

Fill the injection table and layout in `docs/PREREGISTRATION.md`, then push the
whole folder to a GitHub repository (or upload to Zenodo) **before** step 5.
The timestamp is your proof that nothing was tuned on the hardware data.

## 5. Run the session

```
python scripts/run_hardware.py --config configs/iqm_free_tier.json --target iqm --mode submit --out runs/emerald_s1
```

When it prints "You can close the laptop now", you can. Later, any number of times:

```
python scripts/run_hardware.py --config configs/iqm_free_tier.json --target iqm --mode status  --out runs/emerald_s1
python scripts/run_hardware.py --config configs/iqm_free_tier.json --target iqm --mode collect --out runs/emerald_s1
```

`collect` never submits and cannot spend credits. If it reports a failed job:

```
python scripts/run_hardware.py --config configs/iqm_free_tier.json --target iqm --mode submit --out runs/emerald_s1 --resubmit-failed
```

This resends only the failed batches. Do not open `injection_sealed.json` before
the analysis.

## 6. Analyse

```
python scripts/analyze_run.py --run runs/emerald_s1 --config configs/iqm_free_tier.json
```

Results: `runs/emerald_s1/analysis/summary.json` (numbers), `primary_product_post.csv`
(the pre-registered test), PDF figures and `circuit_complexity.csv`.

## 7. Next months

New month, new 30 credits. Change `"seed"` (any new number) and keep the layout if
the qubits are still healthy (otherwise choose and record a new patch). No
injection check is needed again, so:

```
python scripts/run_hardware.py --config configs/iqm_free_tier.json --target iqm --mode submit --out runs/emerald_s2
```

After two or three sessions:

```
python scripts/pool_sessions.py --runs runs/emerald_s1 runs/emerald_s2 runs/emerald_s3
```

## Session sizes

| config | qubits | batches | shots | est. credits | use |
|---|---|---|---|---|---|
| `iqm_free_tier.json` | 6 | 12 | 28k (1 job, 140 circuits × 200) | check with the calculator (expected ~20) | the paper's hardware sessions |
| `iqm_emerald_main.json` | 8 | 16 | ~154k | ~120 | only with paid or research credits |
