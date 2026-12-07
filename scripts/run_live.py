"""Live session: one job per batch, controller updated as each batch returns (experiment E3).

No drift is injected. Every `--interval-min` minutes the script submits one batch
(sentinels and probes), waits for the result, runs the SENTINEL controller on it at
once, and logs: submit time, return time, the job's calibration-set id (it changes
when the provider recalibrates the device), the provider's readout error and T1 for
the six qubits at that moment, the controller's alarm statistic and its processing
time. The laptop must stay on and online for the whole run; if it is interrupted,
run the same command again and it resumes where it stopped.

    set IQM_TOKEN=...
    python scripts/run_live.py --config configs/e3_live1.json --target iqm --out runs/garnet_live1
    python scripts/analyze_live.py --run runs/garnet_live1 --config configs/e3_live1.json

A dry run on IQM's fake Garnet (no queue, no credits):
    python scripts/run_live.py --config configs/e3_live1.json --target fake-garnet --out runs/dry_live --interval-min 0
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from run_hardware import build_design, make_adapter  # noqa: E402
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.bits import thin_counts  # noqa: E402
from sentinel_rem.model import stats_from_counts  # noqa: E402
from sentinel_rem.bits import counts_to_arrays, marginal_counts  # noqa: E402
from sentinel_rem.mitigate import Prepared, augment, estimate  # noqa: E402
from sentinel_rem.policies import Sentinel, default_policies  # noqa: E402


def provider_snapshot(hw, layout):
    """Provider calibration data for the session's qubits (readout error, T1); None offline."""
    try:
        import pick_layout as pl
        be, finder = pl.fetch_metrics(hw)
        names = [f"QB{q + 1}" for q in layout]
        try:
            t1n, _ = finder.get_coherence_times(names)
        except Exception:
            t1n = {}
        out = {}
        for nm in names:
            f = pl.first_fidelity(finder, "measure", (nm,))
            out[nm] = {"readout_err": None if f is None else 1 - f,
                       "t1_us": (t1n.get(nm) * 1e6) if t1n.get(nm) else None}
        return out
    except Exception as ex:  # never let monitoring stop the run
        return {"error": str(ex)[:200]}


def wait_for(adapter, entries, poll_s=10, timeout_s=6 * 3600):
    t0 = time.time()
    counts, metas = {}, []
    pending = list(entries)
    while pending:
        nxt = []
        for e in pending:
            st, c, m = adapter.fetch(e)
            if c is None:
                if st in ("ERROR", "CANCELLED", "FAILED"):
                    raise RuntimeError(f"job {e['job_id']} {st}")
                nxt.append(e)
            else:
                counts.update(c)
                metas.append(m)
        pending = nxt
        if pending:
            if time.time() - t0 > timeout_s:
                raise TimeoutError("batch did not finish in time; rerun the command to resume")
            time.sleep(poll_s)
    return counts, metas


def run_batch(adapter, jobs, t, target):
    t_sub = time.time()
    if target == "iqm":
        entries = adapter.submit(jobs, t)
        counts, metas = wait_for(adapter, entries)
        jobs_meta = [{**{k: v for k, v in e.items() if k != "circuits"}, **m} for e, m in zip(entries, metas)]
    else:
        counts, meta = adapter.run(jobs, t)
        jobs_meta = [meta]
    return counts, jobs_meta, t_sub, time.time()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--target", choices=["iqm", "fake-garnet"], default="fake-garnet")
    ap.add_argument("--out", required=True)
    ap.add_argument("--interval-min", type=float, default=None)
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    live = cfg.get("live", {})
    interval = 60 * (a.interval_min if a.interval_min is not None else live.get("interval_min", 20))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    hw = cfg["hardware"]
    adapter = make_adapter(a.target, hw, hw.get("layout"))
    dfile = out / "design.json"
    if dfile.exists():
        cfg = json.loads(json.dumps(cfg))
        cfg["hardware"]["layout"] = json.loads(dfile.read_text())["layout"]
    design = build_design(cfg, adapter)
    if not dfile.exists():
        dfile.write_text(json.dumps(design.to_json(), indent=1))
    rec_path, log_path = out / "records.jsonl", out / "live_log.jsonl"
    done = {json.loads(l)["t"] for l in rec_path.read_text().splitlines() if l.strip()} if rec_path.exists() else set()

    # 1. calibration block
    if 0 not in done:
        snap = provider_snapshot(hw, design.layout) if a.target == "iqm" else None
        counts, jm, ts, te = run_batch(adapter, design.t0_jobs(), 0, a.target)
        with rec_path.open("a") as fh:
            fh.write(json.dumps({"t": 0, "inject_on": False, "time_start": ts, "time_end": te, "counts": counts,
                                 "meta": {"jobs": jm, "provider": snap, "layout": design.layout}}) + "\n")
        print(f"calibration block done in {te - ts:.0f} s")

    # 2. controller state, rebuilt causally from whatever has been recorded so far
    d, recs = load_records(out)
    S = np.array(d["sentinels"], dtype=np.int8)
    pairs = [tuple(p) for p in d["pairs"]]
    ns = len(S)
    t0c = {r: recs[0]["counts"][f"sent:{r}"] for r in range(ns)}
    t0_full = stats_from_counts(t0c, S, pairs, d["n"])
    sub_rng = np.random.default_rng(1)
    keep = d["c0_blocks"] * (d.get("sentinel_shots") or d["shots"])
    t0_sub = stats_from_counts({r: thin_counts(c, keep, sub_rng) for r, c in t0c.items()}, S, pairs, d["n"])
    # two controllers run online side by side: the pre-registered one (plug-in detector,
    # alarm-batch restart) and the certified one (plug-in-free detector, fresh restart)
    pol = [p for p in default_policies(d["n"], pairs, cfg) if p.name == "sentinel"][0]
    cert = Sentinel(d["n"], [], detector="exact", reset_mode="fresh", split_circuits=True,
                    bank_restart="shrink:0.5")
    cert.name = "sentinel_certified"
    pols = [pol, cert]
    for pp in pols:
        pp.start(t0_full, t0_sub)
    for r in recs[1:]:
        st_r = stats_from_counts({k: r["counts"][f"sent:{k}"] for k in range(ns)}, S, pairs, d["n"])
        for pp in pols:
            pp.step(r["t"], st_r)
    edges = [tuple(e) for e in d["edges"]]
    obs = [(q,) for q in range(d["n"])] + [tuple(sorted(e)) for e in edges]
    mrng = np.random.default_rng(2)
    t_start = recs[0]["time_start"]

    # 3. batches, one job each, on a fixed clock
    for t in range(1, design.T + 1):
        if t in done:
            continue
        due = t_start + t * interval
        if time.time() < due:
            print(f"batch {t}: waiting {due - time.time():.0f} s")
            time.sleep(max(0.0, due - time.time()))
        snap = provider_snapshot(hw, design.layout) if a.target == "iqm" else None
        counts, jm, ts, te = run_batch(adapter, design.batch_jobs(False), t, a.target)
        rec = {"t": t, "inject_on": False, "time_start": ts, "time_end": te, "counts": counts,
               "meta": {"jobs": jm, "provider": snap, "layout": design.layout}}
        with rec_path.open("a") as fh:
            fh.write(json.dumps(rec) + "\n")
        # controller update and mitigated product-probe values with 95% intervals, timed
        c0 = time.perf_counter()
        st = stats_from_counts({k: counts[f"sent:{k}"] for k in range(ns)}, S, pairs, d["n"])
        views = {pp.name: pp.step(t, st) for pp in pols}
        proc_ms = 1000 * (time.perf_counter() - c0)
        m0 = time.perf_counter()
        mitig = {}
        for name, view in views.items():
            prep = Prepared(view, mrng, 400)
            for lab in [k for k in counts if k.startswith("prod:")]:
                bits, w = counts_to_arrays(counts[lab], d["n"])
                for Sx in obs:
                    Sa = augment(Sx, [])
                    pt, lo, hi = estimate(marginal_counts(bits, w, Sa), Sa, prep, mrng, 0.95, n_obs=len(Sx))
                    mitig.setdefault(name, []).append([lab, list(Sx), pt, lo, hi])
        mitig_ms = 1000 * (time.perf_counter() - m0)
        info = pol.info()
        cinfo = cert.info()
        cal = [m.get("calibration_set_id") for m in jm if isinstance(m, dict)]
        with log_path.open("a") as fh:
            fh.write(json.dumps({"t": t, "submitted": ts, "returned": te, "turnaround_s": te - ts,
                                 "controller_ms": proc_ms, "mitigation_ms": mitig_ms,
                                 "alarm": info["alarm"], "max_logR": info["max_logR"], "weights": info["weights"],
                                 "certified_alarm": cinfo["alarm"], "certified_stat": cinfo["max_logR"],
                                 "calibration_set_id": cal, "provider": snap, "mitigated": mitig}) + "\n")
        print(f"batch {t}/{design.T}: turnaround {te - ts:.0f} s, alarm={info['alarm']}, "
              f"logR={info['max_logR']:.2f}, calibration set {cal}")
    print("Live session complete.")


if __name__ == "__main__":
    main()
