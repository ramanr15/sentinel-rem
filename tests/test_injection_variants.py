import json
from pathlib import Path

import numpy as np

from sentinel_rem.acquisition import Design, hidden_qubit, sealed_record


def _design(inject):
    cfg = json.loads((Path(__file__).resolve().parents[1] / "configs" / "iqm_free_tier.json").read_text())
    d = cfg["design"]
    return Design(n=6, T=12, shots=200, edges=[(0, 1), (1, 2), (3, 4), (4, 5), (0, 3), (1, 4), (2, 5)],
                  pairs=[(0, 3), (1, 4), (2, 5)], seed=d["seed"], inject=inject, n_product=2, bell=True)


def test_step_all_qubits_unchanged():
    d = _design({"enabled": True, "mode": "delay", "delay_us": 4.0})
    assert d.inject_state(4, 6) is False
    assert d.inject_state(6, 6) is True


def test_hidden_one_and_ramp():
    d = _design({"enabled": True, "mode": "delay", "delay_us": 4.0, "qubits": "hidden_one"})
    st = d.inject_state(7, 6)
    assert st["qubits"] == [hidden_qubit(d)]
    assert "qubit" in sealed_record(d, 6)
    r = _design({"enabled": True, "mode": "delay", "delay_us": 4.0, "ramp": True})
    delays = [r.inject_state(t, 6)["delay_us"] for t in range(6, 13)]
    assert np.all(np.diff(delays) > 0) and delays[-1] == 4.0
