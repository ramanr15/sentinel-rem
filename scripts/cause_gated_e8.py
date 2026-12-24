"""Cause-gated certified controller on the E8 hardware sessions (post hoc; review request).

E8 (four prospective Garnet block-E sessions) carried the double-X check in every batch: two
sessions with a readout change (pre-measurement delay), two with a preparation change (X gates
over-rotated from a hidden batch). Here the anytime-valid cause detector of
src/sentinel_rem/cause.py is applied to the check counts, and the gated controller (recalibrate only
when the cause is READOUT) is replayed beside static and certified calibration on the same counts.
The cause detector and the gate see only the check and sentinel counts, never the sealed truth.

    python scripts/cause_gated_e8.py
Output: results/cause_gated_e8/{sessions.csv, states.csv}
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import sentinel_rem.evaluate as ev  # noqa: E402
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.cause import CauseGatedSentinel, cause_sequence  # noqa: E402
from sentinel_rem.policies import Sentinel  # noqa: E402

RUNS = {"garnet_e8_s01": "readout", "garnet_e8_s02": "preparation", "garnet_e8_s03": "readout", "garnet_e8_s04": "preparation"}
_frozen = ev.default_policies
CTX = {}


def _with_gate(n, pairs, cfg, truth_fn=None):
    pols = _frozen(n, pairs, cfg, truth_fn)
    pc = cfg.get("policy", {})
    mp = list(pairs) if pc.get("model", "local") == "pair" else []
    inner = Sentinel(n, mp, reset_on_alarm=True, detector="exact", reset_mode="fresh", split_circuits=True,
                     alpha_run=pc.get("alpha_run", 0.024), bank_restart="shrink:0.5",
                     lambdas=pc.get("lambdas", (1.0, 0.9, 0.7, 0.4)), share=pc.get("share", 0.05))
    g = CauseGatedSentinel(n, mp, inner, CTX["first"], CTX["onset"], CTX["per"])
    CTX["gate"] = g
    pols.append(g)
    return [p for p in pols if p.name in ("static", "sentinel_certified", "sentinel_certified_gated", "unmitigated")]


ev.default_policies = _with_gate


def main():
    out = ROOT / "results" / "cause_gated_e8"; out.mkdir(parents=True, exist_ok=True)
    rows, srows = [], []
    for r, kind in RUNS.items():
        run = ROOT / "runs" / r
        design, recs = load_records(run)
        cfg = json.loads((ROOT / "configs" / f"{r.split('_', 1)[1]}.json").read_text())
        CTX["first"], CTX["onset"], CTX["per"] = cause_sequence(recs, design)
        df, _ = ev.evaluate_session(design, recs, cfg=cfg, R=200, seed=0)
        tau = json.loads((run / "injection_sealed.json").read_text())["change_batch"]
        post = df[(df.t >= tau) & (df.kind == "product")]
        e = post.groupby(["policy", "t"]).abs_err.mean().groupby("policy").mean()
        st = CTX["gate"].states
        rows.append({"run": r, "true_cause": kind, "tau": tau, "first_cause_alarm": CTX["first"], "estimated_onset": CTX["onset"],
                     "state_at_end": st[max(st)], "first_state_after_signal": next((v for v in st.values() if v not in ("NO-CHANGE",)), None),
                     "static": round(e["static"], 4), "certified": round(e["sentinel_certified"], 4),
                     "gated": round(e["sentinel_certified_gated"], 4)})
        srows += [{"run": r, "t": t, "state": s} for t, s in st.items()]
        print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv(out / "sessions.csv", index=False)
    pd.DataFrame(srows).to_csv(out / "states.csv", index=False)


if __name__ == "__main__":
    main()
