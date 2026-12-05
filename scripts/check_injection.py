"""Cheap hardware check of the drift injection strength.

Measures P(read 0 | prepared 1) on the session layout with and without the
pre-measurement delay, so delay_us can be set to give a clear but realistic shift
(target: mean e1 up by roughly 0.03-0.10).

Detached use (close the laptop after submit):
    python scripts/check_injection.py --config configs/iqm_free_tier.json --target iqm --mode submit --delays 0 4 8 --shots 300
    python scripts/check_injection.py --config configs/iqm_free_tier.json --target iqm --mode collect

Dry run:
    python scripts/check_injection.py --config configs/iqm_free_tier.json --target fake-garnet --mode run
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.circuits import pick_layout, sentinel_circuit  # noqa: E402

STORE = Path("runs/injection_check")


def report(counts, delays, n):
    for dly in delays:
        c = counts[f"ones:{dly}"]
        tot = sum(c.values())
        e1 = np.zeros(n)
        for k, v in c.items():
            for q in range(n):
                if k[-1 - q] == "0":
                    e1[q] += v
        e1 /= tot
        print(f"delay {dly:5.1f} us   mean e1 = {e1.mean():.4f}   per qubit = {np.round(e1, 3).tolist()}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--target", choices=["iqm", "fake-garnet"], default="fake-garnet")
    ap.add_argument("--mode", choices=["submit", "status", "collect", "run"], default="run")
    ap.add_argument("--delays", type=float, nargs="+", default=[0, 4, 8])
    ap.add_argument("--shots", type=int, default=300)
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    hw, dz = cfg["hardware"], cfg["design"]
    n = dz["n"]
    STORE.mkdir(parents=True, exist_ok=True)
    jf = STORE / "jobs.json"

    stored = json.loads(jf.read_text()) if jf.exists() else None
    layout = (stored or {}).get("layout") or hw.get("layout")
    if a.target == "iqm":
        from sentinel_rem.backends import IQMAdapter
        ad = IQMAdapter(layout or [0], quantum_computer=hw["quantum_computer"], url=hw["url"])
    else:
        from sentinel_rem.backends import FakeIQMAdapter
        ad = FakeIQMAdapter(layout or [0])
    if not layout:
        layout = pick_layout(ad.coupling_edges(), n, start=hw.get("start_qubit"), avoid=hw.get("avoid_qubits", []))
    ad.layout = list(layout)

    if a.mode in ("status", "collect"):
        if not stored:
            sys.exit("No submitted check found (runs/injection_check/jobs.json). Run --mode submit first.")
        for e in stored["entries"]:
            st, counts, _ = ad.fetch(e)
            if counts is None:
                print(f"job {e['job_id']}: {st} (not finished yet; run collect again later)")
                return
            if a.mode == "status":
                print(f"job {e['job_id']}: {st}")
                return
            print("physical layout", stored["layout"])
            report(counts, stored["delays"], n)
            (STORE / "result.json").write_text(json.dumps(counts))
        return

    jobs = [(f"ones:{d}", sentinel_circuit([1] * n, {"on": d > 0, "mode": "delay", "delay_us": d}), a.shots)
            for d in a.delays]
    if a.mode == "submit":
        if a.target != "iqm":
            sys.exit("submit is for real hardware; use --mode run with fake-garnet")
        if stored:
            sys.exit(f"A check was already submitted (job {stored['entries'][0]['job_id']}). "
                     "Use --mode collect, or delete runs/injection_check to start over.")
        entries = ad.submit(jobs, 0)
        jf.write_text(json.dumps({"layout": list(layout), "delays": a.delays, "entries": entries}, indent=1))
        print(f"submitted job {entries[0]['job_id']}; saved to {jf}. You can close the laptop now.")
        return
    counts, _ = ad.run(jobs, 0)
    print("physical layout", layout)
    report(counts, a.delays, n)


if __name__ == "__main__":
    main()
