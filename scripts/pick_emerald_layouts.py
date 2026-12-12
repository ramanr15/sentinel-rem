"""Choose the Emerald blocks for the certified replication (docs/PLAN_CERTIFIED.md, Deviation 4).

Round 3 (em_s01 to em_s04): four 2x3 blocks that share no qubit. s01 gets the best-ranked
block of the day; s02 the best block sharing no qubit with s01's; s03 the best sharing none
with s01's or s02's; s04 likewise. If no such block is left, the session gets the best block
sharing at most one qubit with each earlier block. Each choice is written into its config.
Run again after a stop, it keeps the blocks already saved and continues.

    python scripts/pick_emerald_layouts.py --round 3

Round 4 (em_s05 to em_s08): the same four blocks again, in the same order (s05 = s01's
block, ..., s08 = s04's). The day's ranking is fetched to check that each block is still a
candidate; the script stops, changing nothing, if one is not.

    python scripts/pick_emerald_layouts.py --round 4

Not frozen: it only calls scripts/pick_layout.py (also not frozen) and edits configs.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / "configs"
RUNS = ROOT / "runs"


TARGET = "iqm"


def pick(config: Path, exclude: list[list[int]], allow_missing_cz: bool, save: bool, overlap: int = 0):
    cmd = [sys.executable, str(ROOT / "scripts" / "pick_layout.py"), "--config", str(config), "--target", TARGET]
    if save:
        cmd.append("--save")
    if exclude:
        cmd += ["--max-overlap", str(overlap)]
        for b in exclude:
            cmd += ["--exclude-block", ",".join(str(q) for q in b)]
    if allow_missing_cz:
        cmd.append("--allow-missing-cz")
    print("\n>>> " + " ".join(Path(c).name if c.endswith(".py") else c for c in cmd[1:]))
    r = subprocess.run(cmd, cwd=ROOT)
    if r.returncode != 0:
        return None
    return json.loads((RUNS / "layout_choice.json").read_text())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, choices=[3, 4], required=True)
    ap.add_argument("--allow-missing-cz", action="store_true",
                    help="as in Deviation 1: rank blocks with a missing CZ fidelity using the median CZ error")
    ap.add_argument("--target", choices=["iqm", "fake-garnet"], default="iqm", help="fake-garnet: offline test only")
    a = ap.parse_args()
    global TARGET
    TARGET = a.target
    RUNS.mkdir(exist_ok=True)
    record = RUNS / "layout_emerald.json"

    if a.round == 3:
        chosen, log = [], {}
        for k in range(1, 5):
            cfg = CFG / f"em_s0{k}.json"
            have = json.loads(cfg.read_text())["hardware"]["layout"]
            if have is not None:
                # resume: a block saved by an earlier run of this script is kept as it is
                chosen.append(have)
                prev = RUNS / f"layout_choice_em_s0{k}.json"
                top = json.loads(prev.read_text())[0] if prev.exists() else {}
                log[f"em_s0{k}"] = {"layout": have, "names": top.get("names"), "rank_metrics": top,
                                    "max_overlap": 0, "kept_from_earlier_run": True}
                print(f"em_s0{k}: keeping the block saved earlier, {have}")
                continue
            used = 0
            ranking = pick(cfg, chosen, a.allow_missing_cz, save=True, overlap=0)
            if ranking is None and chosen:
                # Deviation 4 fallback: no block shares no qubit with the earlier ones, so take
                # the best block sharing at most one qubit with each of them.
                print(f"\nNo block for em_s0{k} shares no qubit with the earlier blocks; "
                      "trying blocks that share at most one qubit with each (Deviation 4).")
                used = 1
                ranking = pick(cfg, chosen, a.allow_missing_cz, save=True, overlap=1)
            if ranking is None:
                sys.exit(f"No block found for em_s0{k} even sharing one qubit. Paste this output; "
                         "configs saved before it keep their layout.")
            lay = json.loads(cfg.read_text())["hardware"]["layout"]
            shutil.copy(RUNS / "layout_choice.json", RUNS / f"layout_choice_em_s0{k}.json")
            chosen.append(lay)
            log[f"em_s0{k}"] = {"layout": lay, "names": ranking[0]["names"], "rank_metrics": ranking[0],
                                "candidates_left": len(ranking), "max_overlap": used}
        record.write_text(json.dumps({"round3": log}, indent=1))
        print("\nRound 3 blocks:")
        for s, v in log.items():
            print(f"  {s}: {v['layout']}  {v['names']}  readout_err_mean={v['rank_metrics'].get('readout_err_mean')}"
                  f"  max shared qubits with earlier blocks: {v['max_overlap']}")
        print(f"Saved into configs/em_s01..s04.json and {record.relative_to(ROOT)}")
        return

    # round 4
    rec = json.loads(record.read_text()) if record.exists() else {}
    blocks = {k: json.loads((CFG / f"em_s0{k}.json").read_text())["hardware"]["layout"] for k in range(1, 5)}
    if any(v is None for v in blocks.values()):
        sys.exit("em_s01..s04 have no layout saved; run --round 3 first.")
    ranking = pick(CFG / "em_s05.json", [], a.allow_missing_cz, save=False)
    shutil.copy(RUNS / "layout_choice.json", RUNS / "layout_choice_em_round4.json")
    cand = {tuple(sorted(r["layout"])): r for r in ranking}
    status, ok = {}, True
    for k, lay in blocks.items():
        r = cand.get(tuple(sorted(lay)))
        status[f"em_s0{k + 4}"] = {"layout": lay, "still_candidate": r is not None,
                                   "readout_err_mean": None if r is None else r.get("readout_err_mean")}
        ok &= r is not None
    print("\nRound 4 check, same blocks as round 3:")
    for s, v in status.items():
        print(f"  {s}: {v['layout']}  still a candidate: {v['still_candidate']}  "
              f"readout_err_mean={v['readout_err_mean']}")
    if not ok:
        sys.exit("A round-3 block is no longer a candidate today. Nothing was changed: paste this output.")
    for k, lay in blocks.items():
        p = CFG / f"em_s0{k + 4}.json"
        c = json.loads(p.read_text())
        c["hardware"]["layout"] = lay
        p.write_text(json.dumps(c, indent=2))
    rec["round4"] = status
    record.write_text(json.dumps(rec, indent=1))
    print(f"Saved into configs/em_s05..s08.json and {record.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
