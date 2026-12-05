"""Submit/collect workflow with a mock backend: nothing is ever submitted twice."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from qiskit_aer import AerSimulator  # noqa: E402

import run_hardware as rh  # noqa: E402
from sentinel_rem.backends import _QiskitBackendAdapter  # noqa: E402


class _Status:
    def __init__(self, name):
        self.name = name


class _Job:
    def __init__(self, jid, circuits, shots, finished):
        self.jid, self.circuits, self.shots, self.finished = jid, circuits, shots, finished

    def job_id(self):
        return self.jid

    def status(self):
        if self.finished.get("_failed") and self.jid in self.finished["_failed"]:
            return _Status("ERROR")
        return _Status("DONE" if self.finished[self.jid] else "QUEUED")

    def result(self):
        return AerSimulator().run(self.circuits, shots=self.shots).result()


class _MockBackend:
    name = "mock"

    def __init__(self):
        self.jobs, self.finished, self.submitted = {}, {}, 0
        from qiskit.transpiler import CouplingMap
        self.coupling_map = CouplingMap([(0, 1), (1, 2), (0, 3), (1, 4), (2, 5), (3, 4), (4, 5)])

    def run(self, circuits, shots):
        self.submitted += 1
        jid = f"job{self.submitted}"
        self.jobs[jid] = _Job(jid, circuits, shots, self.finished)
        self.finished[jid] = False
        return self.jobs[jid]

    def retrieve_job(self, jid):
        return self.jobs[jid]


class _MockAdapter(_QiskitBackendAdapter):
    def transpile(self, circuits):
        return circuits


def test_submit_then_collect(tmp_path):
    cfg = json.loads((Path(__file__).resolve().parents[1] / "configs/iqm_free_tier.json").read_text())
    be = _MockBackend()
    ad = _MockAdapter(be, [0, 1, 2, 3, 4, 5])
    rh.do_submit(cfg, ad, tmp_path)
    T = cfg["design"]["T"]
    assert be.submitted == T + 1
    rh.do_submit(cfg, ad, tmp_path)          # re-running submit must not resubmit
    assert be.submitted == T + 1
    for j in list(be.finished)[:3]:
        be.finished[j] = True
    rh.do_collect(ad, tmp_path)              # partial collect
    recs = (tmp_path / "records.jsonl").read_text().splitlines()
    assert len(recs) == 3
    for j in be.finished:
        be.finished[j] = True
    rh.do_collect(ad, tmp_path)
    rh.do_collect(ad, tmp_path)              # repeat collect: no duplicates
    recs = [json.loads(l) for l in (tmp_path / "records.jsonl").read_text().splitlines()]
    assert sorted(r["t"] for r in recs) == list(range(T + 1))
    assert be.submitted == T + 1


def test_resubmit_only_failed(tmp_path):
    cfg = json.loads((Path(__file__).resolve().parents[1] / "configs/iqm_free_tier.json").read_text())
    be = _MockBackend()
    ad = _MockAdapter(be, [0, 1, 2, 3, 4, 5])
    rh.do_submit(cfg, ad, tmp_path)
    T = cfg["design"]["T"]
    first = be.submitted
    be.finished["_failed"] = {"job3"}                 # batch 2 failed on the device
    rh.do_submit(cfg, ad, tmp_path, resubmit_failed=True)
    assert be.submitted == first + 1                  # exactly one job resent
    for j in list(be.finished):
        if j != "_failed":
            be.finished[j] = True
    be.finished["_failed"] = set()
    rh.do_collect(ad, tmp_path)
    recs = [json.loads(l) for l in (tmp_path / "records.jsonl").read_text().splitlines()]
    assert sorted(r["t"] for r in recs) == list(range(T + 1))


def test_packed_single_job_roundtrip(tmp_path):
    cfg = json.loads((Path(__file__).resolve().parents[1] / "configs/iqm_free_tier.json").read_text())
    be = _MockBackend()
    ad = _MockAdapter(be, [0, 1, 2, 3, 4, 5])
    rh.do_submit_packed(cfg, ad, tmp_path)
    assert be.submitted == 2                          # calibration block + all batches
    for jb in be.jobs.values():
        assert len(jb.circuits) <= 100                # device limit
    rh.do_submit_packed(cfg, ad, tmp_path)            # re-run must not resubmit
    assert be.submitted == 2
    rh.do_collect_packed(ad, tmp_path)                # still queued -> nothing written
    assert not (tmp_path / "records.jsonl").exists()
    for j in be.finished:
        if j != "_failed":
            be.finished[j] = True
    rh.do_collect_packed(ad, tmp_path)
    recs = [json.loads(l) for l in (tmp_path / "records.jsonl").read_text().splitlines()]
    T, sh = cfg["design"]["T"], cfg["design"]["shots"]
    assert [r["t"] for r in recs] == list(range(T + 1))
    reps = cfg["design"]["c0_blocks"] + T
    for lab, cnt in recs[0]["counts"].items():        # t0 calibration block
        assert lab.startswith("sent:") and sum(cnt.values()) == reps * sh
    for r in recs[1:]:
        assert all(sum(c.values()) == sh for c in r["counts"].values())
        assert {"sent:0", "prod:0", "bell"} <= set(r["counts"])
    # analysis runs on the reconstructed records
    from sentinel_rem.acquisition import load_records
    from sentinel_rem.evaluate import evaluate_session
    des, rr = load_records(tmp_path)
    df, det = evaluate_session(des, rr, cfg=cfg, R=50)
    assert set(df.kind) == {"product", "bell"}
