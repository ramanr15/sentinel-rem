"""Run the frozen E14 QAOA analysis (analyze_hw3.py qaoa) with e14_m02b in the place of e14_m02.

docs/DEVIATIONS_HW3.md section 2 moved e14_m02 to block B as e14_m02b (same seed). The frozen
function names its sessions e14_m01, e14_m02; this wrapper points its run and config folders at
a temporary view in which emerald_e14_m02 is emerald_e14_m02b and e14_m02.json is e14_m02b.json.
The analysis code itself is imported unchanged.

    python scripts/analyze_e14_final.py
Output: results/e14_qaoa/
"""
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import analyze_hw3 as h  # noqa: E402

tmp = Path(tempfile.mkdtemp())
(tmp / "runs").mkdir(); (tmp / "configs").mkdir(); (tmp / "results").mkdir()
for p in (ROOT / "runs").iterdir():
    if p.name != "emerald_e14_m02":
        (tmp / "runs" / p.name).symlink_to(p)
(tmp / "runs" / "emerald_e14_m02").symlink_to(ROOT / "runs" / "emerald_e14_m02b")
for p in (ROOT / "configs").iterdir():
    if p.name != "e14_m02.json":
        (tmp / "configs" / p.name).symlink_to(p)
(tmp / "configs" / "e14_m02.json").symlink_to(ROOT / "configs" / "e14_m02b.json")
h.R, h.C, h.ROOT = tmp / "runs", tmp / "configs", tmp
h.qaoa()
out = ROOT / "results" / "e14_qaoa"
if out.exists():
    shutil.rmtree(out)
shutil.copytree(tmp / "results" / "e14_qaoa", out)
print("written", out)
