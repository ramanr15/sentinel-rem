"""Execution adapters with one interface: ``run(jobs, t) -> (counts_by_label, meta)``.

``jobs`` is a list of (label, logical QuantumCircuit, shots). Circuits are
transpiled onto the fixed physical ``layout`` so that logical qubit k always sits
on physical qubit layout[k]; jobs are grouped by shot count into submissions.
"""
from __future__ import annotations

import os
import time

from qiskit import transpile


def _circuit_stats(tqc):
    ops = tqc.count_ops()
    twoq = sum(v for k, v in ops.items() if k in ("cz", "cx", "ecr", "move"))
    return {"depth": tqc.depth(), "twoq": int(twoq), "ops": {k: int(v) for k, v in ops.items()}}


class _QiskitBackendAdapter:
    def __init__(self, backend, layout, seed_transpiler=11, optimization_level=1):
        self.backend, self.layout = backend, list(layout)
        self.seed, self.opt = seed_transpiler, optimization_level
        self.name = getattr(backend, "name", str(backend))

    def coupling_edges(self):
        return [tuple(e) for e in self.backend.coupling_map.get_edges()]

    def transpile(self, circuits):
        tqcs = transpile(circuits, self.backend, initial_layout=self.layout,
                         optimization_level=self.opt, seed_transpiler=self.seed)
        tqcs = tqcs if isinstance(tqcs, list) else [tqcs]
        # Hard guarantee: every circuit must sit on exactly the requested physical
        # qubits (error-aware post-layout passes could otherwise move it silently).
        for qc in tqcs:
            if qc.layout is None:
                continue
            got = qc.layout.final_index_layout()
            if list(got) != list(self.layout):
                raise RuntimeError(f"transpiler moved circuit {qc.name} to qubits {got}, "
                                   f"expected {self.layout}; refusing to submit")
        return tqcs

    def run(self, jobs, t):
        groups = {}
        for label, qc, shots in jobs:
            groups.setdefault(int(shots), []).append((label, qc))
        counts, meta = {}, {"backend": self.name, "layout": self.layout, "jobs": [], "circuits": {}}
        for shots, items in groups.items():
            tqcs = self.transpile([qc for _, qc in items])
            for (label, _), tq in zip(items, tqcs):
                meta["circuits"][label] = _circuit_stats(tq)
            job = self.backend.run(tqcs, shots=shots)
            t0 = time.time()
            res = job.result()
            jm = {"shots": shots, "n_circuits": len(items), "wall_s": round(time.time() - t0, 2)}
            try:
                jm["job_id"] = job.job_id()
            except Exception:
                pass
            for key in ("calibration_set_id", "timestamps"):
                try:
                    v = getattr(res, key, None) or (res._metadata or {}).get(key)
                    if v is not None:
                        jm[key] = str(v)
                except Exception:
                    pass
            meta["jobs"].append(jm)
            for k, (label, _) in enumerate(items):
                counts[label] = {str(a): int(b) for a, b in res.get_counts(k).items()}
        return counts, meta


    # ---- detached mode: submit now, collect later (laptop can be switched off) ----
    def submit(self, jobs, t):
        """Submit without waiting. Returns one entry per submitted job (JSON-serialisable)."""
        groups = {}
        for label, qc, shots in jobs:
            groups.setdefault(int(shots), []).append((label, qc))
        entries = []
        for shots, items in groups.items():
            tqcs = self.transpile([qc for _, qc in items])
            job = self.backend.run(tqcs, shots=shots)
            entries.append({"t": t, "job_id": str(job.job_id()), "shots": shots,
                            "labels": [lab for lab, _ in items], "submitted": time.time(),
                            "circuits": {lab: _circuit_stats(tq) for (lab, _), tq in zip(items, tqcs)}})
        return entries

    def fetch(self, entry):
        """Return (status, counts_by_label or None, meta). Never resubmits anything."""
        job = self.backend.retrieve_job(entry["job_id"])
        st = job.status()
        name = getattr(st, "name", str(st))
        if name != "DONE":
            return name, None, {}
        res = job.result()
        counts = {lab: {str(a): int(b) for a, b in res.get_counts(k).items()}
                  for k, lab in enumerate(entry["labels"])}
        meta = {"job_id": entry["job_id"], "shots": entry["shots"]}
        for key in ("calibration_set_id", "timestamps"):
            try:
                v = getattr(res, key, None) or (res._metadata or {}).get(key)
                if v is not None:
                    meta[key] = str(v)
            except Exception:
                pass
        return name, counts, meta


class IQMAdapter(_QiskitBackendAdapter):
    """Real IQM hardware through IQM Resonance.

    Token: environment variable ``IQM_TOKEN`` (never put it in a config file).
    """

    def __init__(self, layout, quantum_computer="emerald", url="https://resonance.meetiqm.com",
                 calibration_set_id=None, **kw):
        from iqm.qiskit_iqm import IQMProvider
        if not os.environ.get("IQM_TOKEN"):
            raise RuntimeError("Set the IQM_TOKEN environment variable first.")
        # iqm-client reads IQM_TOKEN from the environment itself and refuses a second source
        provider = IQMProvider(url, quantum_computer=quantum_computer)
        backend = provider.get_backend(calibration_set_id=calibration_set_id) if calibration_set_id \
            else provider.get_backend()
        super().__init__(backend, layout, **kw)


class FakeIQMAdapter(_QiskitBackendAdapter):
    """Dry run on IQM's fake backends (same native gates, coupling map and a noise model)."""

    def __init__(self, layout, which="garnet", **kw):
        import iqm.qiskit_iqm as qi
        backend = {"garnet": qi.IQMFakeGarnet, "apollo": qi.IQMFakeApollo,
                   "deneb": qi.IQMFakeDeneb, "adonis": qi.IQMFakeAdonis}[which]()
        super().__init__(backend, layout, **kw)
