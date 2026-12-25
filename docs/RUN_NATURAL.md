# Running the natural-drift sessions (Windows cmd)

About 72 credits in all: 8 Garnet sessions of about 4.7 and 4 Emerald sessions of about 8.7. Keep 14 spare.
One session per device per new calibration set, so expect three to four weeks.

## Every new cmd window
```
cd /d "C:\Users\Raman R\Downloads\sentinel-rem"
.venv\Scripts\activate
set IQM_TOKEN=<your token>
```

## Once a day (no credits)
```
python scripts/run_natural.py today
```
It names the next session on each device and says CAN RUN or NOT TODAY. NOT TODAY: stop, try tomorrow.

## When it says CAN RUN (example na_g01)
```
python scripts/run_natural.py submit na_g01
python scripts/run_natural.py status na_g01
python scripts/run_natural.py collect na_g01
git add runs/garnet_na_g01
git commit -m "na_g01 data"
git push
```
Emerald sessions are na_m01 to na_m04 and go to `runs/emerald_na_m01` and so on.

* The balance must cover the session plus 2 credits. Submit once; never submit the same session twice.
* A failed job, or a message "not exactly one" calibration set: stop and paste the output to Claude.
* Do not analyse anything before all 12 are in. Then: `python scripts/analyze_natural.py`.
