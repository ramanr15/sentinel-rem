"""Session design and data acquisition (identical for simulation and hardware).

One session = an initial calibration block followed by T batches. Each batch is a
single submission containing the sentinel block and the target workloads, so the
sentinels and targets see the same device state. Raw counts are written one JSON
line per batch, which makes a hardware session resumable after an interruption.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from .circuits import (bell_circuit, ghz_circuit, mirror_circuit, product_circuit, sentinel_circuit)
from .sentinels import check_cover, coloring_sentinels, covering_sentinels, disjoint_matching


@dataclass
class Design:
    n: int
    edges: list
    T: int = 16
    shots: int = 400
    n_product: int = 4
    mirror_depths: list = field(default_factory=lambda: [2])
    n_mirror: int = 1
    ghz: bool = True
    bell: bool = False
    sentinel_shots: int | None = None   # shots per sentinel circuit per batch (default: shots)
    twirl_masks: int = 0
    twirl_cal_shots: int = 0
    sentinel_method: str = "greedy"
    c0_blocks: int = 2
    seed: int = 1234
    inject: dict = field(default_factory=lambda: {"enabled": False})
    layout: list | None = None
    # filled by build()
    pairs: list = field(default_factory=list)
    sentinels: list = field(default_factory=list)
    thetas: list = field(default_factory=list)
    twirl: list = field(default_factory=list)

    def build(self):
        if self.sentinel_shots is None:
            self.sentinel_shots = self.shots
        rng = np.random.default_rng(self.seed)
        self.edges = [tuple(map(int, e)) for e in self.edges]
        self.pairs = disjoint_matching(self.edges, self.n)
        S = (coloring_sentinels(self.n, self.edges) if self.sentinel_method == "coloring"
             else covering_sentinels(self.n, self.edges, seed=self.seed))
        assert check_cover(S, self.edges)
        self.sentinels = S.tolist()
        self.thetas = rng.uniform(0.15 * np.pi, 0.85 * np.pi, (self.n_product, self.n)).tolist()
        if self.twirl_masks:
            self.twirl = rng.integers(0, 2, (self.twirl_masks, self.n)).tolist()
            if self.twirl_cal_shots <= 0:  # budget-matched TREX calibration
                self.twirl_cal_shots = self.n_sent * self.t0_shots_per_sentinel
        return self

    # ------------------------------------------------------------------
    @property
    def n_sent(self):
        return len(self.sentinels)

    @property
    def per_batch_cal_shots(self):
        return self.n_sent * self.sentinel_shots

    @property
    def t0_shots_per_sentinel(self):
        return self.sentinel_shots * (self.c0_blocks + self.T)

    def mirror_specs(self):
        rng = np.random.default_rng(self.seed + 7)
        specs = []
        for d in self.mirror_depths:
            for k in range(self.n_mirror):
                specs.append((d, k, int(rng.integers(2**31))))
        return specs

    def _with_inject(self, inj: dict):
        import copy
        d = copy.copy(self)
        d.inject = inj
        return d

    def inject_state(self, t: int, tau):
        """Injection settings for batch t (False when off).

        Supports the original all-qubit step and two variants:
        inject.qubits = "hidden_one": delay on one qubit drawn from the seed (sealed);
        inject.ramp = true: delay grows linearly from batch tau to the last batch,
        reaching delay_us at batch T (rounded to 0.1 us).
        """
        if tau is None or t < tau or not self.inject.get("enabled"):
            return False
        st = {}
        if self.inject.get("mode") == "flip":
            qs = list(hidden_pair(self)) if self.inject.get("pair") else [hidden_qubit(self)]
            return {"flip_qubits": qs, "flip_fraction": float(self.inject.get("fraction", 0.1))}
        if self.inject.get("qubits") == "hidden_one":
            st["qubits"] = [hidden_qubit(self)]
        elif isinstance(self.inject.get("qubits"), list):
            st["qubits"] = list(self.inject["qubits"])
        if self.inject.get("ramp"):
            frac = (t - tau + 1) / (self.T - tau + 1)
            st["delay_us"] = round(float(self.inject.get("delay_us", 4.0)) * frac, 1)
        return st or True

    def batch_jobs(self, inject_on):
        if isinstance(inject_on, dict) and "flip_qubits" in inject_on:
            # Localized change: each circuit runs as a main copy (1-f of the shots) and a
            # "#flip" copy with X on the hidden qubit before readout (f of the shots).
            # Counts of the two copies are merged when the session is collected.
            f = inject_on["flip_fraction"]
            base = self.batch_jobs(False)
            flip = dict(self.inject, on=True, mode="flip", qubits=inject_on["flip_qubits"])
            alt = Design.batch_jobs(self._with_inject(flip), True)
            out = [(lab, qc, int(round(sh * (1 - f)))) for lab, qc, sh in base]
            out += [(f"{lab}#flip", qc, int(round(sh * f))) for lab, qc, sh in alt]
            return out
        if not self.inject.get("enabled") or not inject_on:
            inj = None
        else:
            inj = dict(self.inject, on=True)
            if isinstance(inject_on, dict):
                inj.update(inject_on)
            if not isinstance(inj.get("qubits"), list):
                inj.pop("qubits", None)
        jobs = []
        for r, s in enumerate(self.sentinels):
            jobs.append((f"sent:{r}", sentinel_circuit(s, inj, name=f"sent{r}"), self.sentinel_shots))
        for k, th in enumerate(self.thetas):
            jobs.append((f"prod:{k}", product_circuit(th, inj, name=f"prod{k}"), self.shots))
            for m, mask in enumerate(self.twirl):
                jobs.append((f"prodtw:{k}:{m}", product_circuit(th, inj, mask=mask, name=f"prodtw{k}_{m}"),
                             max(1, self.shots // len(self.twirl))))
        for d, k, sd in self.mirror_specs():
            qc, _ = mirror_circuit(self.n, self.edges, d, np.random.default_rng(sd), inj, name=f"mirror{d}_{k}")
            jobs.append((f"mirror:{d}:{k}", qc, self.shots))
        if self.ghz:
            jobs.append(("ghz", ghz_circuit(self.n, self.edges, inj), self.shots))
        if self.bell:
            jobs.append(("bell", bell_circuit(self.n, self.pairs, inj), self.shots))
        return jobs

    def mirror_targets(self):
        out = {}
        for d, k, sd in self.mirror_specs():
            _, tgt = mirror_circuit(self.n, self.edges, d, np.random.default_rng(sd), None)
            out[f"mirror:{d}:{k}"] = tgt.tolist()
        return out

    def t0_jobs(self):
        jobs = [(f"sent:{r}", sentinel_circuit(s, name=f"t0sent{r}"), self.t0_shots_per_sentinel)
                for r, s in enumerate(self.sentinels)]
        for m, mask in enumerate(self.twirl):
            jobs.append((f"twcal:{m}", product_circuit([0.0] * self.n, mask=mask, name=f"twcal{m}"),
                         max(1, self.twirl_cal_shots // len(self.twirl))))
        return jobs

    def shot_budget(self) -> dict:
        t0 = sum(s for _, _, s in self.t0_jobs())
        per = sum(s for _, _, s in self.batch_jobs(False))
        return {"sentinel_strings": self.n_sent, "circuits_per_batch": len(self.batch_jobs(False)),
                "t0_shots": t0, "shots_per_batch": per, "total_shots": t0 + self.T * per,
                "calibration_shots_per_policy": self.n_sent * self.t0_shots_per_sentinel}

    def to_json(self):
        d = asdict(self)
        d["mirror_targets"] = self.mirror_targets()
        return d


def hidden_change_batch(design: Design) -> int | None:
    inj = design.inject
    if not inj.get("enabled"):
        return None
    if inj.get("change_batch") is not None:
        return int(inj["change_batch"])
    rng = np.random.default_rng(design.seed + 99)
    return int(rng.integers(design.T // 3 + 1, 2 * design.T // 3 + 1))


def merge_copies(counts: dict) -> dict:
    """Merge counts of circuit copies ("sent:0#flip") into their base label."""
    out = {}
    for lab, c in counts.items():
        d = out.setdefault(lab.split("#")[0], {})
        for k, v in c.items():
            d[k] = d.get(k, 0) + v
    return out


def hidden_qubit(design: Design) -> int:
    """Logical qubit that receives a localized injection; drawn from the seed and sealed."""
    return int(np.random.default_rng(design.seed + 101).integers(design.n))


def hidden_pair(design: Design) -> tuple:
    """Coupled pair that receives a correlated flip (both qubits flipped in the same shots)."""
    edges = sorted(tuple(sorted(e)) for e in design.edges)
    return tuple(int(q) for q in edges[int(np.random.default_rng(design.seed + 102).integers(len(edges)))])


def sealed_record(design: Design, tau) -> dict:
    rec = {"change_batch": tau, "sha256": hashlib.sha256(str(tau).encode()).hexdigest()}
    if design.inject.get("mode") == "flip" and design.inject.get("pair"):
        rec["pair"] = list(hidden_pair(design))
    elif design.inject.get("qubits") == "hidden_one" or design.inject.get("mode") == "flip":
        rec["qubit"] = hidden_qubit(design)
    if design.inject.get("ramp"):
        rec["delays_us"] = {t: design.inject_state(t, tau).get("delay_us") for t in range(tau, design.T + 1)}
    return rec


def run_session(design: Design, adapter, out_dir, resume=True, verbose=True):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "design.json").write_text(json.dumps(design.to_json(), indent=1))
    tau = hidden_change_batch(design)
    if tau is not None:
        # The change batch is stored apart from the data; the policies never read it.
        (out / "injection_sealed.json").write_text(json.dumps(sealed_record(design, tau)))
    rec_path = out / "records.jsonl"
    done = set()
    if resume and rec_path.exists():
        done = {json.loads(l)["t"] for l in rec_path.read_text().splitlines() if l.strip()}
    with rec_path.open("a") as fh:
        for t in range(0, design.T + 1):
            if t in done:
                continue
            on = design.inject_state(t, tau)
            jobs = design.t0_jobs() if t == 0 else design.batch_jobs(on)
            t_start = time.time()
            counts, meta = adapter.run(jobs, t)
            rec = {"t": t, "inject_on": bool(on), "time_start": t_start, "time_end": time.time(),
                   "counts": counts, "meta": meta}
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
            if verbose:
                print(f"[{design.n}q] batch {t}/{design.T} done ({sum(sum(c.values()) for c in counts.values())} shots)")
    return out


def load_records(run_dir):
    run_dir = Path(run_dir)
    recs = [json.loads(l) for l in (run_dir / "records.jsonl").read_text().splitlines() if l.strip()]
    for r in recs:
        if any("#" in k for k in r["counts"]):
            r["counts"] = merge_copies(r["counts"])
    recs.sort(key=lambda r: r["t"])
    design = json.loads((run_dir / "design.json").read_text())
    return design, recs
