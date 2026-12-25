import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest
from qiskit.quantum_info import Statevector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from sentinel_rem.rigetti import (block_design, choose_blocks, eps_of, find_blocks, grid_device,  # noqa: E402
                                  joint_circuit, session_blocks, session_tasks, split_counts, to_qasm)

CFG = json.loads((ROOT / "configs" / "r1_s01.json").read_text())
DEV = grid_device(0)
ERR = {q: (DEV.e01[q] + DEV.e10[q]) / 2 for q in DEV.e01}
SESS = choose_blocks(DEV.edges, ERR, tries=100)


@pytest.mark.parametrize("label", ["sent:0", "sent:1", "sent:2", "sent:3", "prod:0", "prod:1", "bell"])
@pytest.mark.parametrize("p", [0.03, 0.08, 0.3])
def test_rotation_is_exactly_an_independent_flip(label, p):
    d = block_design(CFG["design"], SESS[0][0], DEV.edges, 5, True)
    pr = [Statevector(joint_circuit([d], label, [on], eps_of(p)).remove_final_measurements(inplace=False)).probabilities()
          for on in (False, True)]
    M = np.array([[1.0]])
    for _ in range(6):
        M = np.kron(M, [[1 - p, p], [p, 1 - p]])
    assert np.abs(pr[0] @ M - pr[1]).max() < 1e-12


def test_all_blocks_of_the_lattice_are_found():
    assert len(find_blocks(DEV.edges)) == 8 * 10 + 7 * 11


def test_blocks_are_disjoint_and_do_not_touch_within_a_session():
    E = {frozenset(e) for e in DEV.edges}
    allq = [q for s in SESS for b in s for q in b]
    assert len(allq) == len(set(allq))
    for s in SESS:
        for i, a in enumerate(s):
            for b in s[i + 1:]:
                assert not any(frozenset((x, y)) in E for x in a for y in b)


def test_split_counts():
    assert split_counts({"110" + "01": 3, "010" + "01": 2}, [2, 3]) == [{"01": 5}, {"110": 3, "010": 2}]


def test_native_program_reproduces_the_circuit():
    from qiskit import QuantumCircuit
    d = block_design(CFG["design"], SESS[0][0], DEV.edges, 5, True)
    qc = joint_circuit([d], "bell", [True], eps_of(0.08))
    txt = to_qasm(qc, d.layout)
    pos = {q: k for k, q in enumerate(d.layout)}
    r = QuantumCircuit(6)
    for g, ang, qs in re.findall(r"^(rx|rz|cz)(?:\(([^)]+)\))? (.+);$", txt, re.M):
        q = [pos[int(x)] for x in re.findall(r"\$(\d+)", qs)]
        r.cz(*q) if g == "cz" else getattr(r, g)(float(ang), q[0])
    a = Statevector(qc.remove_final_measurements(inplace=False)).probabilities()
    assert np.abs(a - Statevector(r).probabilities()).max() < 1e-9
    assert re.findall(r"c\[(\d)\] = measure \$(\d+)", txt) and all(
        d.layout[int(c)] == int(q) for c, q in re.findall(r"c\[(\d)\] = measure \$(\d+)", txt))


def test_session_size_cost_and_shams():
    ds = session_blocks(CFG, DEV.edges, SESS[0])
    tasks = session_tasks(ds, 0.08)
    assert len(tasks) == 88 and sum(t[-1] for t in tasks) == 28000
    assert sum(d.inject["enabled"] for d in ds) == 4 and len(ds) == 6


def test_gate_one_catches_moving_qubits(tmp_path):
    import run_rigetti as rr
    rng = np.random.default_rng(0)

    class Moving(rr.Simulated):
        def run_circuit(self, qc, phys, shots):
            return super().run_circuit(qc, list(rng.permutation(phys)), shots)
    r = CFG["rigetti"]
    assert rr.pilot1(rr.Simulated(grid_device(0)), DEV.edges, tmp_path / "a", r, True, True)["gate1_passed"]
    assert not rr.pilot1(Moving(grid_device(0)), DEV.edges, tmp_path / "b", r, True, True)["gate1_passed"]


def test_output_parser():
    import run_rigetti as rr
    assert rr.find_counts({"meta": {"shots": 4}, "r": [{"counts": {"01": 3, "11": 1}}]}, 2) == {"01": 3, "11": 1}
    assert rr.ordered({"01": 0.75, "11": 0.25}, 4, False) == {"10": 3, "11": 1}
    with pytest.raises(RuntimeError):
        rr.ordered({"01": 3}, 200, True)


def test_verbatim_program_names_every_qubit_inside_the_box():
    import run_rigetti as rr
    d = block_design(CFG["design"], SESS[0][0], DEV.edges, 5, True)
    for lab in ("sent:0", "sent:2", "prod:0", "bell"):
        v = rr.verbatim(to_qasm(joint_circuit([d], lab, [lab == "bell"], 0.5), d.layout))
        box = v[v.index("box {"):v.index("}")]
        assert {f"${q}" for q in d.layout} == set(re.findall(r"\$\d+", box)) and v.count("measure") == 6
        assert all(x in ("pi", "pi/2") for x in re.findall(r"rx\(([^)]+)\)", v))


def test_last_qubit_is_left_out_when_one_is_dead():
    import run_rigetti as rr
    e = [x for x in DEV.edges if 8 not in x]
    q = rr.usable_qubits(e)
    assert len(q) == 106 and 107 not in q and 8 not in q
    assert len(rr.usable_qubits(DEV.edges)) == 108


def test_short_session_fits_the_credits():
    import run_r1_short as rs
    cfg = rs.config()
    blocks = choose_blocks(DEV.edges, ERR, per_session=9, sessions=1, tries=100)[0]
    ds, tasks = rs.build(cfg, DEV.edges, blocks)
    assert len(tasks) == 16 and max(t[-1] for t in tasks) * 0.000255 + 0.18 < 2.0
    from sentinel_rem.acquisition import hidden_change_batch
    taus = [hidden_change_batch(d) for d in ds]
    assert taus.count(None) == 2 and set(taus) == {None, 2}
