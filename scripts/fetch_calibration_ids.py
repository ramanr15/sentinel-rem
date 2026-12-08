"""Look up the provider calibration-set identifier of every hardware job, after the fact.

run_hardware.py does not keep it from the job result, so this asks IQM Resonance for each
job in runs/<run>/jobs.json and writes runs/<run>/calibration_ids.json. Needs IQM_TOKEN.

    python scripts/fetch_calibration_ids.py --runs runs/garnet_e1_s09 runs/garnet_e1_s10 ...
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.backends import IQMAdapter  # noqa: E402


def find_cal(job):
    """Try the places different iqm-client versions keep the calibration set id."""
    cands = []
    try:
        res = job.result()
        cands += [getattr(res, "calibration_set_id", None), (getattr(res, "_metadata", None) or {}).get("calibration_set_id")]
        for r in getattr(res, "results", []) or []:
            cands.append(getattr(r, "calibration_set_id", None))
            md = getattr(r, "metadata", None)
            if isinstance(md, dict):
                cands.append(md.get("calibration_set_id"))
    except Exception:
        pass
    try:
        client = getattr(job, "_client", None) or getattr(job, "_iqm_client", None)
        run = client.get_run(job.job_id()) if client else None
        md = getattr(run, "metadata", None)
        cands += [getattr(md, "calibration_set_id", None), getattr(run, "calibration_set_id", None)]
    except Exception:
        pass
    for c in cands:
        if c:
            return str(c)
    return None


ap = argparse.ArgumentParser()
ap.add_argument("--runs", nargs="+", required=True)
a = ap.parse_args()
for r in a.runs:
    run = Path(r)
    design = json.loads((run / "design.json").read_text())
    qc = run.name.split("_")[0]
    adapter = IQMAdapter(design.get("layout") or [0], quantum_computer=qc, url="https://resonance.meetiqm.com")
    out = {}
    if (run / "jobs.json").exists():
        entries = json.loads((run / "jobs.json").read_text())
    else:  # live runs keep job IDs in records.jsonl only
        entries = [j for line in (run / "records.jsonl").read_text().splitlines() if line.strip()
                   for j in (json.loads(line).get("meta") or {}).get("jobs", [])]
    for e in entries:
        try:
            job = adapter.backend.retrieve_job(e["job_id"])
            out[e["job_id"]] = find_cal(job)
        except Exception as err:
            out[e["job_id"]] = None
            print("  ", e["job_id"], "not retrievable:", type(err).__name__)
    (run / "calibration_ids.json").write_text(json.dumps(out, indent=1))
    print(run.name, sorted(set(v for v in out.values() if v)) or "not found")
    seq = [v for v in out.values()]
    changes = [i for i in range(1, len(seq)) if seq[i] and seq[i - 1] and seq[i] != seq[i - 1]]
    if changes:
        print("   calibration set changes before job number(s):", changes)
