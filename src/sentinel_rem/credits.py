"""IQM Resonance credit estimate for a session design.

Resonance bills QPU seconds. Runtime is modelled as

    seconds = s_per_shot * shots + s_per_circuit * circuits + s_per_job * jobs

and credits = credits_per_s * seconds. The default reproduces the one calculator
reading we have for Emerald (1 job, 10 circuits x 1000 shots -> 10.8 s -> 8.10
credits) with all overhead put on jobs, which is the most expensive assumption
for our design (13+ small jobs). Fit the real split with scripts/fit_cost.py and
store it under "cost_model" in the config; --mode plan then uses it.
"""
from __future__ import annotations

DEFAULT = {"credits_per_s": 0.75, "s_per_shot": 1.0e-3, "s_per_circuit": 0.0, "s_per_job": 0.8}


def session_counts(design) -> dict:
    t0 = design.t0_jobs()
    batch = design.batch_jobs(False)
    shot_groups_t0 = len({s for _, _, s in t0})
    shot_groups_b = len({s for _, _, s in batch})
    return {"shots": design.shot_budget()["total_shots"],
            "circuits": len(t0) + design.T * len(batch),
            "jobs": shot_groups_t0 + design.T * shot_groups_b}


def estimate_credits(design, cost_model: dict | None = None) -> float:
    m = dict(DEFAULT, **(cost_model or {}))
    c = session_counts(design)
    sec = m["s_per_shot"] * c["shots"] + m["s_per_circuit"] * c["circuits"] + m["s_per_job"] * c["jobs"]
    return m["credits_per_s"] * sec


def check_credits(circuits: int, shots_each: int, jobs: int = 1, cost_model: dict | None = None) -> float:
    m = dict(DEFAULT, **(cost_model or {}))
    sec = m["s_per_shot"] * circuits * shots_each * jobs + m["s_per_circuit"] * circuits * jobs + m["s_per_job"] * jobs
    return m["credits_per_s"] * sec
