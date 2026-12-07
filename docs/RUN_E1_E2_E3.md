# Running E1, E2 and E3 (Windows cmd)

Every time you open a new cmd window:

    cd /d "C:\Users\Raman R\Downloads\sentinel-rem"
    .venv\Scripts\activate
    set IQM_TOKEN=<your token>

Never paste the `set IQM_TOKEN` line anywhere.

## Before the first session

    git pull
    git add -A
    git commit -m "Plan for E1-E3"
    git push

The plan (`docs/PLAN_E1_E2_E3.md`) must be on GitHub before any session is submitted.

## One packed session (E1 or E2), about 5-7 credits

Replace `e1_s01` and `garnet_e1_s01` with the session you are running.

    python scripts/pick_layout.py --config configs/e1_s01.json --target iqm --save
    python scripts/run_hardware.py --config configs/e1_s01.json --target iqm --mode plan
    git add -A && git commit -m "e1_s01 layout" && git push
    python scripts/run_hardware.py --config configs/e1_s01.json --target iqm --mode submit --out runs/garnet_e1_s01

Later:

    python scripts/run_hardware.py --config configs/e1_s01.json --target iqm --mode status  --out runs/garnet_e1_s01
    python scripts/run_hardware.py --config configs/e1_s01.json --target iqm --mode collect --out runs/garnet_e1_s01

## Rounds (at most 30 credits each)

* Round 1 (about 26): e1_s01, e1_s02, e1_s05, e1_s06, e2_s01
* Round 2 (about 29): e1_s03, e1_s04 (these two have TREX), e1_s07, e1_s08, then e2_s02 if at
  least 6 credits are left. Round 2 uses a different block from round 1: add
  `--exclude-block 8,9,10,13,14,15` to every pick_layout command.
* Round 3 (about 21-25): e3_live1
* Round 4 (about 21-25 each): e3_live2 on a different day; e2_s03 with whichever live run has room

Check your balance after each session. If fewer than 6 credits are left in a round,
stop and move the rest to the next round.

## A live session (E3), about 21-25 credits, 8 hours

The laptop must stay on, awake and online. Set Windows power settings so it does not sleep.

    python scripts/pick_layout.py --config configs/e3_live1.json --target iqm --save
    git add -A && git commit -m "e3_live1 layout" && git push
    python scripts/run_live.py --config configs/e3_live1.json --target iqm --out runs/garnet_live1

If it stops (sleep, network), run the last command again; it resumes.
Run e3_live2 on a different day.

## After each session, send these files

From `runs\<session>`: records.jsonl, design.json, jobs.json (packed sessions),
injection_sealed.json (E1, E2), live_log.jsonl (E3).

## E1b and E4 (plan: docs/PLAN_E1B_E4.md)

Same commands as E1, one session at a time:

    python scripts/pick_layout.py --config configs/<name>.json --target iqm --save
    python scripts/run_hardware.py --config configs/<name>.json --target iqm --mode plan
    git add -A && git commit -m "<name> layout" && git push
    python scripts/run_hardware.py --config configs/<name>.json --target iqm --mode submit --out runs/<device>_<name>
    python scripts/run_hardware.py --config configs/<name>.json --target iqm --mode status --out runs/<device>_<name>
    python scripts/run_hardware.py --config configs/<name>.json --target iqm --mode collect --out runs/<device>_<name>

<device> is garnet for e1_s09 to e1_s12 and emerald for em_s01 to em_s05. On Garnet use
`--exclude-block 8,9,10,13,14,15 --exclude-block 8,9,13,14,17,18 --max-overlap 2` with
pick_layout (and for s11, s12 also `--exclude-block` with s09's qubits). Run
`python scripts/verify_freeze.py` first; it must print OK.
