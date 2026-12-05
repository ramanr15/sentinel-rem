"""Fit the IQM credit model from the Resonance dashboard calculator, then check a config.

Enter these four cases in the calculator (Emerald) and note "Estimated runtime" (s)
and "Estimated credits":

    A: 1 job,  10 circuits, 1000 shots      (you already have: 10.8 s, 8.10 credits)
    B: 1 job,   1 circuit,  1000 shots
    C: 1 job,  10 circuits,  100 shots
    D: 10 jobs,  1 circuit,  1000 shots

Then:

    python scripts/fit_cost.py --A 10.8 8.10 --B <s> <cr> --C <s> <cr> --D <s> <cr> --config configs/iqm_free_tier.json --save

It fits seconds = a*shots + b*circuits + c*jobs, prints the credits for the
injection check and the session, and with --save writes the model into the config.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.acquisition import Design  # noqa: E402
from sentinel_rem.credits import check_credits, estimate_credits, session_counts  # noqa: E402

CASES = {"A": (1, 10, 1000), "B": (1, 1, 1000), "C": (1, 10, 100), "D": (10, 1, 1000)}


def main():
    ap = argparse.ArgumentParser()
    for k in CASES:
        ap.add_argument(f"--{k}", nargs=2, type=float, metavar=("SECONDS", "CREDITS"))
    ap.add_argument("--config", default="configs/iqm_free_tier.json")
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--budget", type=float, default=30.0, help="credits available now")
    ap.add_argument("--reserve-check", action="store_true",
                    help="keep credits for the injection check (first month only)")
    ap.add_argument("--margin", type=float, default=2.0, help="safety margin in credits")
    a = ap.parse_args()
    rows, sec, cr = [], [], []
    for k, (jobs, circ, shots) in CASES.items():
        v = getattr(a, k)
        if v:
            rows.append([jobs * circ * shots, jobs * circ, jobs])
            sec.append(v[0])
            cr.append(v[1])
    if len(rows) < 3:
        sys.exit("need at least 3 of the 4 calculator readings")
    X, y = np.array(rows, float), np.array(sec)
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    coef = np.clip(coef, 0, None)
    rate = float(np.sum(cr) / np.sum(sec))
    model = {"credits_per_s": rate, "s_per_shot": coef[0], "s_per_circuit": coef[1], "s_per_job": coef[2]}
    pred = X @ coef
    print("fitted:", {k: round(v, 6) for k, v in model.items()})
    for (k, _), p, s in zip([kv for kv in CASES.items() if getattr(a, kv[0])], pred, sec):
        print(f"  case {k}: calculator {s:.2f} s, model {p:.2f} s")
    cfg = json.loads(Path(a.config).read_text())
    d = Design(n=cfg["design"]["n"], edges=[(0, 1), (0, 2), (1, 3), (2, 3), (2, 4), (2, 5)],
               **{k: v for k, v in cfg["design"].items() if k != "n"}).build()
    print("session counts:", session_counts(d))
    print(f"session credits: {estimate_credits(d, model):.1f}")
    print(f"injection check (3 circuits x 300 shots): {check_credits(3, 300, 1, model):.2f}")
    # Pre-registered choice rule: the largest shot count in (200, 175, 150) whose
    # session cost fits the budget after the check reserve and the safety margin.
    # (Power study, results/power_grid: shots per circuit buy more power than extra batches.)
    avail = a.budget - a.margin - (check_credits(3, 300, 1, model) if a.reserve_check else 0.0)
    chosen = None
    for shots in (200, 175, 150):
        dd = dict(cfg["design"], shots=shots)
        d2 = Design(n=dd["n"], edges=[(0, 1), (0, 2), (1, 3), (2, 3), (2, 4), (2, 5)],
                    **{k: v for k, v in dd.items() if k != "n"}).build()
        c = estimate_credits(d2, model)
        print(f"  shots {shots}: {c:.1f} credits (available after reserve/margin: {avail:.1f})")
        if chosen is None and c <= avail:
            chosen = shots
    if chosen is None:
        print("Nothing fits: wait for the monthly credit refresh, or lower T (keep >= 12).")
    else:
        print(f"-> use shots = {chosen}")
    if a.save:
        cfg["cost_model"] = {k: float(v) for k, v in model.items()}
        if chosen is not None:
            cfg["design"]["shots"] = chosen
        Path(a.config).write_text(json.dumps(cfg, indent=2))
        print("saved cost_model" + (f" and shots={chosen}" if chosen else "") + " into", a.config)


if __name__ == "__main__":
    main()
