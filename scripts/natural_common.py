"""Sessions, references and helpers of the prospective natural-drift programme (docs/PLAN_NATURAL.md)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SESSIONS = {"garnet": [f"garnet_na_g{k:02d}" for k in range(1, 9)], "emerald": [f"emerald_na_m{k:02d}" for k in range(1, 5)]}
# "old" calibration: the last confirmatory session of the article on the same qubits (8 and 12 December 2026).
# "previous" calibration of the first test session: the last December session on the same qubits.
OLD = {"garnet": "garnet_e1_s16", "emerald": "emerald_em_s06"}
LAST = {"garnet": "garnet_e13_live_b", "emerald": "emerald_e16_m03b"}


def calsets(run, root=None):
    f = (root or ROOT / "runs") / run / "calibration_ids.json"
    return sorted({v for v in json.loads(f.read_text()).values() if v}) if f.exists() else []


def previous(run):
    """The session whose calibration `run` carries: the one before it on the same device."""
    dev = run.split("_")[0]; k = SESSIONS[dev].index(run)
    return SESSIONS[dev][k - 1] if k else LAST[dev]


def done(run, root=None):
    f = (root or ROOT / "runs") / run / "records.jsonl"
    return f.exists() and bool(f.read_text().strip())
