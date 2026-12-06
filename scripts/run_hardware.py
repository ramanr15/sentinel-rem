"""Acquire one SENTINEL session on IQM hardware (or a dry run).

Detached workflow for real hardware (you can close the laptop after `submit`):

    python scripts/run_hardware.py --config configs/iqm_free_tier.json --target iqm --mode plan
    python scripts/run_hardware.py --config configs/iqm_free_tier.json --target iqm --mode submit  --out runs/emerald_s1
    python scripts/run_hardware.py --config configs/iqm_free_tier.json --target iqm --mode status  --out runs/emerald_s1
    python scripts/run_hardware.py --config configs/iqm_free_tier.json --target iqm --mode collect --out runs/emerald_s1

* submit  : sends the calibration block and every batch as separate jobs, writes
            each job ID to <out>/jobs.json the moment it is accepted, then exits.
            Running it again only submits batches that have no job yet.
* status  : shows each job's state. Costs nothing.
* collect : downloads finished jobs into <out>/records.jsonl. Safe to repeat;
            it never submits anything.

Dry run on IQM's fake Garnet (waits in-process, nothing to collect):

    python scripts/run_hardware.py --config configs/iqm_free_tier.json --target fake-garnet --mode run --out runs/dry

Note: all batches are queued at once, so they run back to back. That is right for
the injected-drift experiment (the change is switched on at the hidden batch,
whatever the clock time). For natural-drift sessions, submit on different days.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.acquisition import Design, hidden_change_batch, run_session, sealed_record  # noqa: E402
from sentinel_rem.circuits import logical_edges, pick_layout  # noqa: E402
from sentinel_rem.credits import estimate_credits  # noqa: E402


def make_adapter(target, hw, layout):
    if target == "iqm":
        from sentinel_rem.backends import IQMAdapter
        return IQMAdapter(layout or [0], quantum_computer=hw["quantum_computer"], url=hw["url"],
                          calibration_set_id=hw.get("calibration_set_id"))
    from sentinel_rem.backends import FakeIQMAdapter
    return FakeIQMAdapter(layout or [0], which="garnet")


def build_design(cfg, adapter):
    hw, dz = cfg["hardware"], cfg["design"]
    layout = hw.get("layout")
    cpl = adapter.coupling_edges()
    if not layout:
        layout = pick_layout(cpl, dz["n"], start=hw.get("start_qubit"), avoid=hw.get("avoid_qubits", []))
    adapter.layout = list(layout)
    design = Design(edges=logical_edges(layout, cpl), layout=list(layout), **dz).build()
    return design


cfg_cost = None
pack_mode = True
max_circ = 100


def plan(design, adapter):
    p = design.shot_budget()
    tq = adapter.transpile([qc for _, qc, _ in design.batch_jobs(True)])
    if not pack_mode:
        p["jobs"] = design.T + 1
        p["credits_estimate"] = round(estimate_credits(design, cfg_cost), 1)
    if pack_mode:
        ch = packed_chunks(design, None, max_circ)
        p["packed_submission"] = {"jobs": len(ch), "calculator_entries": [
            f"1 job, {len(c)} circuits, {c[0][2]} shots" for c in ch]}
    p["credits_note"] = "enter the calculator_entries in the Resonance calculator and add them up"
    p["layout_physical"] = design.layout
    p["logical_edges"] = design.edges
    p["max_depth"] = max(c.depth() for c in tq)
    p["max_twoq"] = max(sum(v for k, v in c.count_ops().items() if k in ("cz", "cx", "move")) for c in tq)
    p["native_ops"] = sorted({k for c in tq for k in c.count_ops()})
    return p


def load_jobs(out: Path):
    f = out / "jobs.json"
    return json.loads(f.read_text()) if f.exists() else []


def save_jobs(out: Path, entries):
    tmp = out / "jobs.json.tmp"
    tmp.write_text(json.dumps(entries, indent=1))
    tmp.replace(out / "jobs.json")


FAILED = {"ERROR", "FAILED", "CANCELLED", "CANCELED", "ABORTED"}


def do_submit(cfg, adapter, out: Path, resubmit_failed: bool = False):
    out.mkdir(parents=True, exist_ok=True)
    dfile = out / "design.json"
    if dfile.exists():
        # Resume: reuse the stored layout so a re-run cannot silently move qubits.
        stored = json.loads(dfile.read_text())
        cfg = json.loads(json.dumps(cfg))
        cfg["hardware"]["layout"] = stored["layout"]
    design = build_design(cfg, adapter)
    if not dfile.exists():
        dfile.write_text(json.dumps(design.to_json(), indent=1))
    tau = hidden_change_batch(design)
    sealed = out / "injection_sealed.json"
    if tau is not None and not sealed.exists():
        sealed.write_text(json.dumps(sealed_record(design, tau)))
    entries = load_jobs(out)
    if resubmit_failed:
        keep = []
        for e in entries:
            st = getattr(adapter.backend.retrieve_job(e["job_id"]).status(), "name", "?")
            if st in FAILED:
                print(f"batch {e['t']}: job {e['job_id']} is {st}; it will be resubmitted")
                (out / "replaced_jobs.jsonl").open("a").write(json.dumps({**e, "status": st}) + "\n")
            else:
                keep.append(e)
        entries = keep
        save_jobs(out, entries)
    have = {e["t"] for e in entries}
    for t in range(design.T + 1):
        if t in have:
            continue
        on = design.inject_state(t, tau)
        jobs = design.t0_jobs() if t == 0 else design.batch_jobs(on)
        new = adapter.submit(jobs, t)
        for e in new:
            e["inject_on"] = bool(on)
        entries += new
        save_jobs(out, entries)  # saved immediately: safe to close after this line
        print(f"submitted batch {t}/{design.T}: job {new[0]['job_id']}")
    print(f"\nAll {design.T + 1} batches submitted. Job IDs are in {out / 'jobs.json'}.")
    print("You can close the laptop now. Later run --mode status, then --mode collect.")


def packed_chunks(design, tau, max_circuits=100):
    """The session as few jobs as the device allows, each with one shot count.

    Job 1: the initial calibration block (n_sent circuits at its own shot count).
    Job 2+: all batches in time order at the batch shot count, split only at batch
    boundaries when a job would exceed max_circuits (IQM Emerald/Garnet: 100).
    Labels carry the batch: "t00|sent:2", "t07|prod:1", ...
    """
    chunks = [[(f"t00|{lab}", qc, sh) for lab, qc, sh in design.t0_jobs()]]
    # Circuits are grouped by shot count (a job has one shot count), then packed in
    # time order, splitting only at batch boundaries.
    groups = {}
    for t in range(1, design.T + 1):
        on = design.inject_state(t, tau)
        for lab, qc, sh in design.batch_jobs(on):
            groups.setdefault(sh, {}).setdefault(t, []).append((f"t{t:02d}|{lab}", qc, sh))
    for sh in sorted(groups, reverse=True):
        cur = []
        for t in sorted(groups[sh]):
            batch = groups[sh][t]
            if len(batch) > max_circuits:
                raise ValueError("one batch has more circuits than the device allows per job")
            if len(cur) + len(batch) > max_circuits:
                chunks.append(cur)
                cur = []
            cur += batch
        if cur:
            chunks.append(cur)
    for ch in chunks:
        if len({sh for _, _, sh in ch}) != 1:
            raise ValueError("packed mode needs one shot count per job (no TREX twirl arm)")
    return chunks


def do_submit_packed(cfg, adapter, out: Path, max_circuits: int = 100, resubmit_failed: bool = False):
    out.mkdir(parents=True, exist_ok=True)
    dfile = out / "design.json"
    if dfile.exists():
        stored = json.loads(dfile.read_text())
        cfg = json.loads(json.dumps(cfg))
        cfg["hardware"]["layout"] = stored["layout"]
    design = build_design(cfg, adapter)
    if not dfile.exists():
        dfile.write_text(json.dumps(design.to_json(), indent=1))
    tau = hidden_change_batch(design)
    sealed = out / "injection_sealed.json"
    if tau is not None and not sealed.exists():
        sealed.write_text(json.dumps(sealed_record(design, tau)))
    entries = load_jobs(out)
    if resubmit_failed and entries:
        keep = []
        for e in entries:
            st = getattr(adapter.backend.retrieve_job(e["job_id"]).status(), "name", "?")
            if st in FAILED:
                print(f"chunk {e['chunk']}: job {e['job_id']} is {st}; it will be resubmitted")
                (out / "replaced_jobs.jsonl").open("a").write(json.dumps({**e, "status": st}) + "\n")
            else:
                keep.append(e)
        entries = keep
        save_jobs(out, entries)
    chunks = packed_chunks(design, tau, max_circuits)
    have = {e["chunk"] for e in entries}
    for c, jobs in enumerate(chunks):
        if c in have:
            continue
        new = adapter.submit(jobs, -1)
        for e in new:
            e["chunk"] = c
            e["packed"] = True
            e["tau_hidden"] = None  # never stored with the job list
        entries += new
        save_jobs(out, entries)
        print(f"submitted job {new[0]['job_id']} ({len(jobs)} circuits, {sum(s for *_, s in jobs)} shots)")
    on_map = {t: bool(tau is not None and t >= tau) for t in range(design.T + 1)}
    (out / "inject_flags.json").write_text(json.dumps(on_map))
    print(f"\nWhole session submitted as {len(chunks)} job(s). Job IDs are in {out / 'jobs.json'}.")
    print("You can close the laptop now. Later run --mode status, then --mode collect.")


def do_collect_packed(adapter, out: Path):
    entries = load_jobs(out)
    rec_path = out / "records.jsonl"
    if rec_path.exists() and rec_path.read_text().strip():
        print("records.jsonl already complete for this packed session.")
        return
    flags = {int(k): v for k, v in json.loads((out / "inject_flags.json").read_text()).items()}
    per_t, metas, circ, pending = {}, [], {}, []
    for e in entries:
        st, c, m = adapter.fetch(e)
        if c is None:
            pending.append((e["chunk"], st))
            continue
        metas.append(m)
        for lab, cnt in c.items():
            tpart, rest = lab.split("|", 1)
            t = int(tpart[1:])
            base = rest.split("#")[0]
            d = per_t.setdefault(t, {}).setdefault(base, {})
            for k, v in cnt.items():
                d[k] = d.get(k, 0) + v
        for lab, stt in e.get("circuits", {}).items():
            circ[lab] = stt
    if pending:
        for ch, st in pending:
            print(f"  job chunk {ch}: {st}")
        if any(st in FAILED for _, st in pending):
            print("A job failed. Resubmit it with: --mode submit --resubmit-failed")
        else:
            print("Not finished yet; run collect again later.")
        return
    with rec_path.open("w") as fh:
        for t in sorted(per_t):
            rec = {"t": t, "inject_on": flags.get(t, False), "time_start": entries[0]["submitted"],
                   "time_end": time.time(), "counts": per_t[t],
                   "meta": {"backend": adapter.name, "layout": adapter.layout, "jobs": metas,
                            "circuits": {k.split("|", 1)[1]: v for k, v in circ.items()
                                         if k.startswith(f"t{t:02d}|")}}}
            fh.write(json.dumps(rec) + "\n")
    print(f"collected {len(per_t)} batches into {rec_path}")
    print("Session complete. Next: python scripts/analyze_run.py --run", out, "--config <your config>")


def do_status(adapter, out: Path):
    for e in load_jobs(out):
        job = adapter.backend.retrieve_job(e["job_id"])
        st = job.status()
        try:
            qp = job.queue_position()
        except Exception:
            qp = None
        tag = f"chunk {e['chunk']}" if e.get("packed") else f"batch {e['t']:>2}"
        print(f"{tag}  {getattr(st, 'name', st):<12}  queue={qp}  {e['job_id']}")


def do_collect(adapter, out: Path):
    entries = load_jobs(out)
    rec_path = out / "records.jsonl"
    done = set()
    if rec_path.exists():
        done = {json.loads(l)["t"] for l in rec_path.read_text().splitlines() if l.strip()}
    by_t = {}
    for e in entries:
        by_t.setdefault(e["t"], []).append(e)
    pending = []
    with rec_path.open("a") as fh:
        for t in sorted(by_t):
            if t in done:
                continue
            counts, metas, circ, ok = {}, [], {}, True
            for e in by_t[t]:
                st, c, m = adapter.fetch(e)
                if c is None:
                    ok = False
                    pending.append((t, st))
                    break
                counts.update(c)
                metas.append(m)
                circ.update(e.get("circuits", {}))
            if not ok:
                continue
            rec = {"t": t, "inject_on": by_t[t][0].get("inject_on", False),
                   "time_start": by_t[t][0]["submitted"], "time_end": time.time(), "counts": counts,
                   "meta": {"backend": adapter.name, "layout": adapter.layout, "jobs": metas, "circuits": circ}}
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
            print(f"collected batch {t}")
    total = len(by_t)
    n_done = len(done) + sum(1 for t in by_t if t not in done and t not in {p[0] for p in pending})
    print(f"\n{n_done}/{total} batches collected.")
    for t, st in pending:
        print(f"  batch {t}: {st}")
    if any(st in FAILED for _, st in pending):
        print("Some jobs failed. Resubmit only those with: --mode submit --resubmit-failed")
    if not pending and total:
        print("Session complete. Next: python scripts/analyze_run.py --run", out, "--config <your config>")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--target", choices=["iqm", "fake-garnet"], default="fake-garnet")
    ap.add_argument("--mode", choices=["plan", "submit", "status", "collect", "run"], default="plan")
    ap.add_argument("--out", default="runs/session")
    ap.add_argument("--plan-only", action="store_true", help="same as --mode plan")
    ap.add_argument("--resubmit-failed", action="store_true",
                    help="with --mode submit: resubmit only batches whose job IQM reports as failed/cancelled")
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    out = Path(a.out)
    mode = "plan" if a.plan_only else a.mode

    stored_layout = None
    if mode in ("status", "collect") and (out / "design.json").exists():
        stored_layout = json.loads((out / "design.json").read_text())["layout"]
    adapter = make_adapter(a.target, cfg["hardware"], stored_layout or cfg["hardware"].get("layout"))

    global cfg_cost, pack_mode, max_circ
    cfg_cost = cfg.get("cost_model")
    pack_mode = bool(cfg["hardware"].get("pack", True))
    max_circ = int(cfg["hardware"].get("max_circuits_per_job", 100))
    if mode == "plan":
        print(json.dumps(plan(build_design(cfg, adapter), adapter), indent=1))
    elif mode == "submit":
        if a.target != "iqm":
            sys.exit("submit/collect are for real hardware; use --mode run with fake-garnet")
        if pack_mode:
            do_submit_packed(cfg, adapter, out, max_circuits=max_circ, resubmit_failed=a.resubmit_failed)
        else:
            do_submit(cfg, adapter, out, resubmit_failed=a.resubmit_failed)
    elif mode == "status":
        do_status(adapter, out)
    elif mode == "collect":
        jl = load_jobs(out)
        if jl and jl[0].get("packed"):
            do_collect_packed(adapter, out)
        else:
            do_collect(adapter, out)
    else:
        design = build_design(cfg, adapter)
        run_session(design, adapter, out)
        print("session written to", out)


if __name__ == "__main__":
    main()
