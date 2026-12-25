"""Second-provider replication R1 on Rigetti Cepheus-1-108Q through Open Quantum.

    python scripts/run_rigetti.py cost                       # tasks and dollars, offline
    python scripts/run_rigetti.py dry                        # everything on a simulated device
    python scripts/run_rigetti.py tidy                       # moves provider exports out of old records
    python scripts/run_rigetti.py topology --topology FILE   # free: writes the coupled pairs to FILE
    python scripts/run_rigetti.py first  --topology FILE     # ONE small paid task: format and bit order
    python scripts/run_rigetti.py pilot1 --topology FILE     # readout of all qubits, twice
    python scripts/run_rigetti.py select --topology FILE     # frozen rule -> configs/r1_layouts.json
    python scripts/run_rigetti.py pilot2 --topology FILE     # rotation and Bell check on the blocks
    python scripts/run_rigetti.py session --config configs/r1_s01.json --topology FILE

Keys: environment variables OPENQUANTUM_CLIENT_ID and OPENQUANTUM_CLIENT_SECRET, set in the
cmd window only. Never write them to a file.

Paid commands print the cost and ask you to type yes. Each task is saved under runs/ as soon as
it returns, with the provider's raw output, so an interruption never loses a paid result: run
the same command again and it continues with the next task. Tasks are sent one after another in
time order, so the computer must stay on during a session.

FILE is a JSON list of coupled qubit pairs, [[0,1],[0,3],...], in the provider's own numbering.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.bits import counts_to_arrays  # noqa: E402
from sentinel_rem.rigetti import (choose_blocks, eps_of, grid_device, session_blocks, session_tasks,  # noqa: E402
                                  to_qasm, write_block_runs)

LAY = ROOT / "configs" / "r1_layouts.json"
PILOT_SHOTS = 1000


class OpenQuantum:
    """Thin client written from the public documentation (docs.openquantum.com, December 2026)."""

    def __init__(self, backend):
        from openquantum_sdk.auth import ClientCredentials, ClientCredentialsAuth
        from openquantum_sdk.clients import JobSubmissionConfig, SchedulerClient
        cid, sec = os.environ.get("OPENQUANTUM_CLIENT_ID"), os.environ.get("OPENQUANTUM_CLIENT_SECRET")
        if not cid or not sec:
            sys.exit("Set OPENQUANTUM_CLIENT_ID and OPENQUANTUM_CLIENT_SECRET first (this cmd window only).")
        self.s = SchedulerClient(auth=ClientCredentialsAuth(creds=ClientCredentials(client_id=cid, client_secret=sec)))
        self.Cfg, self.backend = JobSubmissionConfig, backend

    def run(self, qasm, shots, name):
        cfg = self.Cfg(backend_class_id=self.backend, name=name, job_subcategory_id="phys:oth",
                       configuration_data={"shots": int(shots)}, execution_plan="public", job_timeout_seconds=7200)
        job = self.s.submit_job(cfg, file_content=qasm.encode("utf-8"))   # waits until the job ends
        raw = {"job_id": str(job.id), "status": str(job.status), "output": self.s.download_job_output(job)}
        try:
            if getattr(job, "calibration_data_url", None):
                raw["calibration"] = self.s.download_job_calibration(job)
        except Exception as e:  # optional data: never lose the result over it
            raw["calibration_error"] = repr(e)
        return raw


def topology(backend, path):
    """Coupled pairs from the platform's Qiskit target. Submits nothing."""
    from openquantum_sdk_qiskit import OpenQuantumService
    tg = OpenQuantumService().return_target(backend)
    cm = tg.build_coupling_map()
    e = sorted({tuple(sorted(map(int, x))) for x in cm.get_edges()}) if cm is not None else []
    print("qubits", tg.num_qubits, " pairs", len(e), " operations", sorted(tg.operation_names))
    if not e or len(e) > 3 * (tg.num_qubits or 0):
        sys.exit("The platform gives no usable qubit map. Paste this output to Claude; nothing was spent.")
    path.write_text(json.dumps(e))
    print("written to", path)


class Simulated:
    def __init__(self, dev):
        self.dev = dev

    def run_circuit(self, qc, phys, shots):
        return {"job_id": "sim", "status": "Completed", "output": self.dev.run(qc, phys, shots)}


def verbatim(qasm):
    """Wrap the native gates in a Braket verbatim box, which forbids remapping and rewriting.

    The device's capabilities (first task) say that rewiring cannot be disabled by option but that
    verbatim boxes on physical qubits are supported. Measured qubits without a gate get a virtual
    rz(0), so every qubit of the program is named inside the box.
    """
    L = qasm.strip().split("\n")
    head, gates, meas = L[:3], [x for x in L[3:] if " = measure " not in x], [x for x in L[3:] if " = measure " in x]
    used = {q for g in gates for q in re.findall(r"\$\d+", g)}
    idle = [q for m in meas for q in re.findall(r"\$\d+", m) if q not in used]
    gates = [g.replace("1.570796326795", "pi/2").replace("3.141592653590", "pi") if g.startswith("rx") else g for g in gates]
    head = [h for h in head if not h.startswith("include")]     # Braket knows the native gates itself
    return "\n".join(head + ["#pragma braket verbatim", "box {"] + [f"rz(0.0) {q};" for q in idle] + gates + ["}"] + meas) + "\n"


def strip_calibration(raw):
    """Move the provider's calibration export out of the task record.

    The export goes to runs/provider_rigetti/ (ignored by git), once per distinct snapshot; the task
    keeps only its time stamp, a hash and the median readout error.
    """
    cal = raw.pop("calibration", None)
    if not cal:
        return raw
    txt = json.dumps(cal, sort_keys=True)
    h = hashlib.sha256(txt.encode()).hexdigest()
    info = {"sha256": h}
    try:
        info["updated_at"] = cal["snapshot"]["captured_at"]
        info["median_readout_error"] = float(np.median([1 - v for v in provider_fidelity(cal).values()]))
        d = ROOT / "runs" / "provider_rigetti"
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"{h[:16]}.json"
        if not f.exists():
            f.write_text(txt)
    except Exception as e:  # never lose a paid result over the optional export
        info["error"] = repr(e)
    raw["calibration_info"] = info
    return raw


def provider_fidelity(cal):
    return {int(k.lstrip("$")): float(v["readout"]["fidelity"]["value"]) for k, v in cal["qubits"].items()
            if (v.get("readout") or {}).get("fidelity")}


def find_counts(o, n):
    """The bitstring counts map inside the provider's JSON, wherever it is nested."""
    if isinstance(o, dict):
        ks = list(o)
        if ks and all(isinstance(k, str) and len(k.replace(" ", "")) == n and set(k.replace(" ", "")) <= {"0", "1"}
                      for k in ks) and all(isinstance(v, (int, float)) for v in o.values()):
            return {k.replace(" ", ""): v for k, v in o.items()}
        for v in o.values():
            r = find_counts(v, n)
            if r:
                return r
    if isinstance(o, list):
        for v in o:
            r = find_counts(v, n)
            if r:
                return r
    return None


def ordered(c, shots, msb_first):
    """Qiskit order (right-most = bit 0), integer counts."""
    tot = sum(c.values())
    if tot <= 1.0001 and shots > 1:   # probabilities
        c = {k: v * shots for k, v in c.items()}
        tot = shots
    if abs(tot - shots) > 0.02 * shots:
        raise RuntimeError(f"provider returned {tot} shots, asked for {shots}")
    return {(k if msb_first else k[::-1]): int(round(v)) for k, v in c.items()}


def bit_order():
    f = ROOT / "runs" / "rigetti_first" / "bit_order.json"
    if not f.exists():
        sys.exit("Run the 'first' command before anything else.")
    return json.loads(f.read_text())["msb_first"]


def cost(tasks, r):
    return sum(r["usd_per_task"] + sh * r["usd_per_shot"] for *_, sh in tasks)


def confirm(tasks, r, what, yes=False):
    c = cost(tasks, r)
    print(f"{what}: {len(tasks)} tasks, {sum(t[-1] for t in tasks)} shots, about ${c:.2f}")
    if c > r["max_usd"]:
        sys.exit("Above the spending limit in the config; nothing submitted.")
    if not yes and input("Type yes to submit: ").strip().lower() != "yes":
        sys.exit("Nothing submitted.")


def execute(tasks, phys, dev, out, msb_first):
    """Run tasks strictly in order; resume from whatever is already saved."""
    out.mkdir(parents=True, exist_ok=True)
    counts, stamps = [], []
    for i, (t, lab, qc, sh) in enumerate(tasks):
        f = out / f"task{i:03d}.json"
        q = None if isinstance(dev, Simulated) else verbatim(to_qasm(qc, phys))
        h = hashlib.sha256((q or "sim").encode()).hexdigest()
        if f.exists():
            d = json.loads(f.read_text())
            if "calibration" in d["raw"]:       # record made before exports were kept apart
                d["raw"] = strip_calibration(d["raw"])
                f.write_text(json.dumps(d, default=str))
            if d["sha256"] != h:
                sys.exit(f"{f.name} was made by a different circuit; do not mix sessions.")
        else:
            a = time.time()
            raw = dev.run_circuit(qc, phys, sh) if q is None else dev.run(q, sh, f"sentinel-{out.name}-{i:03d}")
            d = {"i": i, "t": t, "sha256": h, "shots": sh, "start": a, "end": time.time(), "raw": strip_calibration(raw)}
            tmp = f.with_suffix(".tmp")
            tmp.write_text(json.dumps(d, default=str))
            tmp.replace(f)
            print(f"  task {i + 1}/{len(tasks)}  batch {t}  {d['end'] - a:.0f} s  {raw['status']}", flush=True)
        c = find_counts(d["raw"]["output"], qc.num_clbits)
        if c is None:
            sys.exit(f"No counts found in {f}. Stop and paste that file to Claude; nothing else was sent.")
        counts.append(ordered(c, sh, msb_first))
        stamps.append((d["start"], d["end"]))
    return counts, stamps


# ------------------------------------------------------------------ circuits of the gate checks
def pattern(n, bits):
    from qiskit import QuantumCircuit
    qc = QuantumCircuit(n, n)
    for q, b in enumerate(bits):
        if b:
            qc.x(q)
    qc.measure(range(n), range(n))
    return qc


def one_rates(c, n):
    b, w = counts_to_arrays(c, n)
    return (b * w[:, None]).sum(0) / w.sum()


def first(dev, edges, out, r, yes):
    """Six qubits, pattern 110100: reads the output format and the bit order."""
    qs = sorted({q for e in edges for q in e})[:6]
    pat = [1, 1, 0, 1, 0, 0]
    tasks = [(0, "order", pattern(6, pat), 200)]
    confirm(tasks, r, "First task", yes)
    c, _ = execute(tasks, qs, dev, out, True)
    p = one_rates(c[0], 6)
    fit = {True: float(np.abs(p - pat).mean()), False: float(np.abs(p - pat[::-1]).mean())}
    ok = min(fit.values()) < 0.2 and abs(fit[True] - fit[False]) > 0.3
    print("error if bit 0 is right-most:", round(fit[True], 3), " if left-most:", round(fit[False], 3))
    if not ok:
        sys.exit("NOT CLEAR. Stop; paste this output to Claude.")
    (out / "bit_order.json").write_text(json.dumps({"msb_first": fit[True] < fit[False], "fit": [fit[True], fit[False]]}))
    print("Bit order recorded. Gate 0 passed: physical-qubit programs are accepted.")


def usable_qubits(edges):
    """Connected qubits whose number is below the count of working qubits.

    The platform compares (highest qubit number + 1) with the number of working qubits, so with one
    dead qubit any program naming the last qubit is refused ("Used 108 qubits ... count of 107").
    """
    qs = sorted({q for e in edges for q in e})
    return [q for q in qs if q < len(qs)]


def pilot1(dev, edges, out, r, msb, yes):
    """All zeros and all ones on every qubit, twice, to rank qubits and test fixed placement."""
    qs = usable_qubits(edges)
    n = len(qs)
    tasks = [(k, lab, pattern(n, [v] * n), PILOT_SHOTS) for k, (lab, v) in
             enumerate([("zeros", 0), ("ones", 1), ("zeros", 0), ("ones", 1)])]
    confirm(tasks, r, "Pilot 1", yes)
    c, _ = execute(tasks, qs, dev, out, msb)
    R = [one_rates(x, n) for x in c]
    e01, e10 = (R[0] + R[2]) / 2, 1 - (R[1] + R[3]) / 2
    a = np.concatenate([R[0], 1 - R[1]])
    b = np.concatenate([R[2], 1 - R[3]])
    rho = float(np.corrcoef(np.log(a + .002), np.log(b + .002))[0, 1])
    ok = rho >= 0.8
    res = {"qubits": qs, "e01": e01.tolist(), "e10": e10.tolist(), "repeat_correlation": rho, "gate1_passed": ok,
           "median_error": float(np.median((e01 + e10) / 2))}
    try:   # descriptive: do the named qubits show the errors the provider lists for them?
        info = json.loads((out / "task000.json").read_text())["raw"]["calibration_info"]
        F = provider_fidelity(json.loads((ROOT / "runs" / "provider_rigetti" / f"{info['sha256'][:16]}.json").read_text()))
        k = [i for i, q in enumerate(qs) if q in F]
        m, v = np.log(((e01 + e10) / 2)[k] + .002), np.log(1 - np.array([F[qs[i]] for i in k]) + .002)
        res["provider_correlation"] = float(np.corrcoef(m, v)[0, 1])
        r0 = np.random.default_rng(0)
        res["provider_correlation_if_shuffled_95pct"] = float(np.quantile(
            [np.corrcoef(m, r0.permutation(v))[0, 1] for _ in range(2000)], .95))
        print(f"correlation with the provider's own list {res['provider_correlation']:.3f} "
              f"(chance level {res['provider_correlation_if_shuffled_95pct']:.3f})")
    except (KeyError, OSError):
        pass
    (out / "readout.json").write_text(json.dumps(res, indent=1))
    print(f"median readout error {res['median_error']:.3f}; repeat correlation {rho:.3f} (needs 0.8)")
    print("GATE 1 PASSED: the same qubits answer each time." if ok else
          "GATE 1 FAILED: the platform moves qubits between tasks. Do not run the sessions.")
    return res


def select(edges, readout, r):
    if not readout["gate1_passed"]:
        sys.exit("Gate 1 did not pass; no layout is chosen.")
    err = {q: (a + b) / 2 for q, a, b in zip(readout["qubits"], readout["e01"], readout["e10"])}
    s = choose_blocks(edges, err, per_session=r["blocks_per_session"])
    if s is None or min(len(x) for x in s) < r["min_change"] + r["min_sham"]:
        sys.exit("Too few usable blocks today; no layout is written.")
    d = {"sessions": s, "mean_error": [[float(np.mean([err[q] for q in b])) for b in x] for x in s]}
    print(json.dumps(d))
    return d


def pilot2(dev, edges, lays, out, r, msb, p, yes):
    """On all chosen blocks: an X pattern with the rotation on, and Bell pairs."""
    from sentinel_rem.rigetti import block_design, joint_circuit
    dz = json.loads((ROOT / "configs" / "r1_s01.json").read_text())["design"]
    blocks = [b for s in lays["sessions"] for b in s]
    ds = [block_design(dz, b, edges, 1, False) for b in blocks]
    on = [k % 2 == 0 for k in range(len(ds))]
    z = [False] * len(ds)
    tasks = [(0, "sent:2", joint_circuit(ds, "sent:2", z, 0.0), PILOT_SHOTS),
             (1, "sent:2", joint_circuit(ds, "sent:2", on, eps_of(p)), PILOT_SHOTS),
             (2, "bell", joint_circuit(ds, "bell", z, 0.0), PILOT_SHOTS)]
    confirm(tasks, r, "Pilot 2", yes)
    phys = [q for b in blocks for q in b]
    c, _ = execute(tasks, phys, dev, out, msb)
    n = len(phys)
    s = np.concatenate([d.sentinels[2] for d in ds])
    wrong = [np.where(s == 1, 1 - x, x) for x in (one_rates(c[0], n), one_rates(c[1], n))]
    d = (wrong[1] - wrong[0]).reshape(-1, 6).mean(1)
    shift_on, shift_off = float(d[on].mean()), float(d[[not x for x in on]].mean())
    b, w = counts_to_arrays(c[2], n)
    zz = [float((w * (1 - 2 * (b[:, 6 * k + i] ^ b[:, 6 * k + j]).astype(float))).sum() / w.sum())
          for k, dd in enumerate(ds) for i, j in dd.pairs]
    ok_r = 0.5 * p <= shift_on <= 1.5 * p and abs(shift_off) <= 0.02
    ok_b = float(np.median(zz)) >= 0.6
    res = {"error_shift_rotated_blocks": shift_on, "error_shift_other_blocks": shift_off, "planned_shift": p,
           "bell_zz_median": float(np.median(zz)), "gate2_passed": bool(ok_r), "gate3_passed": ok_b}
    (out / "checks.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))
    print("GATES 2 AND 3 PASSED" if ok_r and ok_b else "A GATE FAILED. Do not run the sessions; paste this to Claude.")
    return res


def session(cfg, dev, edges, lays, root, msb, yes, simulated=False):
    name = f"rigetti_r1_s0{cfg['session_index'] + 1}"
    layouts = lays["sessions"][cfg["session_index"]]
    ds = session_blocks(cfg, edges, layouts)
    tasks = session_tasks(ds, cfg["design"]["inject"]["p"])
    confirm(tasks, cfg["rigetti"], name, yes)
    phys = [q for b in layouts for q in b]
    c, st = execute(tasks, phys, dev, root / f"{name}_raw", msb)
    dirs = write_block_runs(root, name, ds, tasks, c, st,
                            {"backend": "simulated" if simulated else cfg["rigetti"]["backend"]})
    print(f"{name} complete: {len(dirs)} block folders written. Session time {(st[-1][1] - st[0][0]) / 60:.0f} min.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["cost", "dry", "tidy", "topology", "first", "pilot1", "select", "pilot2", "session"])
    ap.add_argument("--config", default=str(ROOT / "configs" / "r1_s01.json"))
    ap.add_argument("--topology")
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    r, p = cfg["rigetti"], cfg["design"]["inject"]["p"]
    if a.cmd in ("cost", "dry"):
        g = grid_device(3)
        s = choose_blocks(g.edges, {q: (g.e01[q] + g.e10[q]) / 2 for q in g.e01}, tries=200)
        t = session_tasks(session_blocks(cfg, g.edges, s[0]), p)
        ck = r["usd_per_task"] * 8 + r["usd_per_shot"] * (200 + 7 * PILOT_SHOTS)
        print(f"checks: 8 tasks ${ck:.2f}; each session: {len(t)} tasks, {sum(x[-1] for x in t)} shots ${cost(t, r):.2f}; "
              f"checks and two sessions ${ck + 2 * cost(t, r):.2f}")
        if a.cmd == "cost":
            return
        import tempfile
        root = Path(tempfile.mkdtemp(prefix="r1_dry_"))
        dev = Simulated(g)
        first(dev, g.edges, root / "first", r, True)
        ro = pilot1(dev, g.edges, root / "p1", r, True, True)
        lays = select(g.edges, ro, r)
        pilot2(dev, g.edges, lays, root / "p2", r, True, p, True)
        for k in (1, 2):
            session(json.loads((ROOT / "configs" / f"r1_s0{k}.json").read_text()), dev, g.edges, lays, root, True, True, True)
        print("dry run written to", root)
        return
    if a.cmd == "tidy":
        for f in (ROOT / "runs").glob("rigetti_*/task*.json"):
            d = json.loads(f.read_text())
            if "calibration" in d["raw"]:
                d["raw"] = strip_calibration(d["raw"])
                f.write_text(json.dumps(d, default=str))
                print("moved the provider export out of", f.relative_to(ROOT))
        return
    if not a.topology:
        sys.exit("--topology is needed")
    if a.cmd == "topology":
        return topology(r["backend"], Path(a.topology))
    edges = [tuple(map(int, e)) for e in json.loads(Path(a.topology).read_text())]
    runs = ROOT / "runs"
    if a.cmd == "select":
        if LAY.exists():
            sys.exit("configs/r1_layouts.json already exists; the layout is chosen once.")
        LAY.write_text(json.dumps(select(edges, json.loads((runs / "rigetti_pilot1" / "readout.json").read_text()), r), indent=1))
        return
    dev = OpenQuantum(r["backend"])
    if a.cmd == "first":
        return first(dev, edges, runs / "rigetti_first", r, False)
    msb = bit_order()
    if a.cmd == "pilot1":
        return pilot1(dev, edges, runs / "rigetti_pilot1", r, msb, False)
    lays = json.loads(LAY.read_text())
    if a.cmd == "pilot2":
        return pilot2(dev, edges, lays, runs / "rigetti_pilot2", r, msb, p, False)
    ck = json.loads((runs / "rigetti_pilot2" / "checks.json").read_text())
    if not (ck["gate2_passed"] and ck["gate3_passed"]):
        sys.exit("A gate did not pass; the session is not submitted.")
    session(cfg, dev, edges, lays, runs, msb, False)


if __name__ == "__main__":
    main()
