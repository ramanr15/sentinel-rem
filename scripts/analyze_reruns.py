"""Frozen analyses with the reruns substituted for the unverified sessions (docs/PLAN_RERUNS.md).

    python scripts/analyze_reruns.py period2     # second calibration period with p2_m01r-m04r
    python scripts/analyze_reruns.py local       # E10-E12 with e10_s01r, e10_s02r

Each calls the frozen function of scripts/analyze_hw2.py unchanged, on the session list given
in the plan, and writes to its own results folder; the original results stay as they are.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze_hw2 as a2  # noqa: E402


class A:
    pass


R = ROOT / "runs"
C = ROOT / "configs"
a = A()
if sys.argv[1] == "period2":
    a.runs = [str(R / f"garnet_p2_g0{k}") for k in range(1, 5)] + [str(R / f"emerald_p2_m0{k}r") for k in range(1, 5)]
    a.configs, a.out = None, str(ROOT / "results" / "certified_period2_reruns")
    a2.period2(a)
elif sys.argv[1] == "local":
    names = ["e10_s01r", "e10_s02r", "e10_s03"] + [f"e11_s0{k}" for k in (1, 2, 3)] + [f"e12_s0{k}" for k in (1, 2, 3)]
    a.runs = [str(R / f"garnet_{n}") for n in names]
    a.configs = [str(C / f"{n}.json") for n in names]
    a.out = str(ROOT / "results" / "local_changes_reruns")
    a2.local(a)
