# SENTINEL-REM

Drift-aware readout calibration for cloud quantum processors, written in Qiskit, with the raw
hardware data behind the article.

Four basis-state circuits ("sentinels") run with every batch of user circuits. Their counts rebuild the
readout calibration and feed a sequential test with a bound on false alarms over the whole run. When the
test alarms, the calibration restarts. Every baseline is replayed on the same recorded counts.

## Check the results (no quantum computer or token needed)
```
pip install -r requirements-analysis-lock.txt
pip install -e .
python -m pytest -q tests
python scripts/verify_freeze.py
python scripts/reproduce_primary.py
```
The last command rebuilds every primary table from the counts in `runs/` in about two minutes. More in
`docs/REPRODUCE.md`.

## Where things are
| Folder | Content |
|---|---|
| `src/sentinel_rem/` | Detector, calibration bank, policies, evaluation |
| `scripts/` | Acquisition, analysis and simulation scripts |
| `configs/` | One file per session: seed, qubits, shots, design |
| `docs/` | Plans committed before the sessions they cover (`PLAN_*`), file hashes (`FREEZE*.json`), deviations (`DEVIATIONS_*`) |
| `runs/` | Raw counts and job identifiers of every session, aborted ones in `runs/aborted/` |
| `results/` | Outputs of the analysis scripts |

## Hardware sessions
`results/session_accounting.csv` lists every IQM session attempted, with its programme, calibration set, status
and the reason for any exclusion or replacement.

* **IQM Garnet and Emerald**: development sessions, two confirmatory periods, and later programmes
  (`PLAN_CERTIFIED`, `PLAN_HW2`, `PLAN_HW3`, `PLAN_E16`, `PLAN_RERUNS`).
* **Natural drift** (`PLAN_NATURAL`): in progress. Results are computed once, after the last session.
* **Rigetti Cepheus-1-108Q** (`PLAN_R1_SHORT`): one session, incomplete (13 of 16 circuits). It has no
  endpoint. The test alarmed in five of nine blocks without an intended change; see
  `results/rigetti_r1_partial/`.

## Notes
* Statement numbers in the code and plans follow an earlier draft of the article; the supplement gives the
  correspondence.
* Per-session records of the simulation studies are not stored. Each script regenerates them from a fixed
  seed. The tag `v2.1.0` keeps the files removed since: row-level
  simulation outputs, superseded replays and the command sheets of finished programmes (`docs/RUN_*.md`)
  that some plans mention.
* New hardware sessions need an IQM Resonance account. The token is read from the environment and is never
  stored in a file (`docs/HARDWARE_GUIDE.md`).

Citation: `CITATION.cff`. License: MIT.
