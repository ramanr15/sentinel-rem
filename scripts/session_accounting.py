"""One table of every hardware session attempted (review request).

For each run folder: device, date of first submission (UTC), provider calibration set(s), the
programme and plan it belongs to, its role (primary, secondary, historical, exploratory,
development, operational), its status (valid, excluded, replaced, replacement, aborted) with the
reason, and the analyses that use it. Pending sessions (not yet run) are listed at the end.
Roles and statuses follow docs/PLAN_*.md, docs/DEVIATIONS_*.md and docs/PLAN_RERUNS.md.

The one session on another provider (runs/rigetti_*, docs/PLAN_R1_SHORT.md) is not in this table; it
is incomplete and described by scripts/analyze_r1_partial.py.

    python scripts/session_accounting.py
Output: results/session_accounting.csv and results/session_accounting.tex (supplement table)
"""
import datetime as dt
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
audit = {a["run"]: a for a in json.loads((ROOT / "results/submission_audit.json").read_text())}

RULES = [  # (pattern, programme, role, analyses)
    (r"garnet_s[1-6]$", "development", "development", "none (shaped the protocol)"),
    (r"garnet_e1_s0[1-8]$", "E1 pre-registered", "historical comparator", "E1 sign-flip; replay (secondary)"),
    (r"garnet_e1_s(09|1[0-6])$|emerald_em_s0[1-8]$", "certified prospective", "primary", "certified replication; clustered; hierarchical"),
    (r"garnet_e2_s0[1-3]$", "E2 one-qubit change", "exploratory", "E2 table"),
    (r"garnet_e7_s0[1-3]$", "E7 deeper circuits", "exploratory", "E7 table; coverage"),
    (r"garnet_live1$", "live run", "operational", "live-run description"),
    (r"garnet_coupling1$|garnet_corrmit[12]$", "correlated readout", "exploratory", "coupling and pair-model rounds"),
    (r"garnet_p2_g0[1-4]$|emerald_p2_m0[1-4]$", "second period", "primary", "period-2 test; clustered; hierarchical"),
    (r"garnet_e8_s0[1-4]$", "E8 preparation check", "prospective, secondary", "E8 table; false-alarm count"),
    (r"garnet_e9_s0[12]$", "E9 QAOA", "prospective, secondary", "QAOA table"),
    (r"garnet_e1[0-2]_s0[1-3]r?$", "E10-E12 other changes", "exploratory", "other-changes table"),
    (r"garnet_e14_g0[1-4]$|emerald_e14_m0[12]$", "E14 QAOA (programme 3)", "prospective, secondary", "QAOA analysis (scripts/analyze_e14_final.py)"),
    (r"garnet_e15_s0[1-3]$", "E15 mid-circuit", "exploratory", "E15 analysis"),
    (r"emerald_p2_m0[1-4]r$", "second period", "primary", "period-2 test with reruns (after the cut-off); clustered; hierarchical"),
    (r"emerald_e14_m02b$", "E14 QAOA (programme 3)", "prospective, secondary", "QAOA analysis (replaces e14_m02; DEVIATIONS_HW3 section 2)"),
    (r"garnet_e13_live_[ab]$", "E13 natural drift", "primary for natural drift", "E13 descriptive analysis (N1 to N3)"),
    (r"garnet_na_g0[1-8]$|emerald_na_m0[1-4]$", "natural drift, 12 sessions (PLAN_NATURAL)", "prospective, primary for natural drift", "scripts/analyze_natural.py, run once after the last session"),
    (r"garnet_e16_g0[12]$|emerald_e16_m0[1-3]b?$", "E16 channel-local restarts", "prospective, primary for E16", "E16 analysis, run once on all five sessions"),
]
STATUS = {
    "emerald_p2_m01": ("excluded (rate > 0.5)", "device readout swap, rates up to 0.995; frozen test reported; rerun as p2_m01r"),
    "emerald_p2_m02": ("replaced", "no day check on record; ran under earlier calibration set; replaced by p2_m02r (day check verified)"),
    "emerald_p2_m03": ("pending replacement", "no day check on record; rerun as p2_m03r"),
    "emerald_p2_m04": ("pending replacement", "no day check on record; rerun as p2_m04r"),
    "emerald_p2_m01r": ("run, not yet analysed", "rerun of p2_m01; checks before submission passed; analysis after the 31 Dec cut-off"),
    "emerald_p2_m04r": ("run, not yet analysed", "rerun of p2_m04; checks before submission passed; analysis after the 31 Dec cut-off"),
    "emerald_p2_m03r": ("run, not yet analysed", "rerun of p2_m03; checks before submission passed; analysis after the 31 Dec cut-off"),
    "garnet_e10_s01": ("replaced", "no day check on record; replaced by e10_s01r"),
    "garnet_e10_s02": ("replaced", "no day check on record; replaced by e10_s02r"),
    "garnet_e10_s01r": ("valid (replacement)", "audited rerun, guard passed"),
    "garnet_e10_s02r": ("valid (replacement)", "audited rerun, guard passed"),
}
PENDING = []
MOVED = [("emerald_e14_m02", "E14 QAOA (programme 3)", "prospective, secondary", "planned on Emerald D, which had no readout data on 23 and 24 Dec; run as e14_m02b on Emerald B (docs/DEVIATIONS_HW3.md)"),
         ("emerald_e16_m02", "E16 channel-local restarts", "prospective, primary for E16", "planned on Emerald C, not usable on 23 and 24 Dec; run as e16_m02b on Emerald B (docs/DEVIATIONS_E16.md)"),
         ("emerald_e16_m03", "E16 channel-local restarts", "prospective, primary for E16", "planned on Emerald D, not usable on 23 and 24 Dec; run as e16_m03b on Emerald B (docs/DEVIATIONS_E16.md)")]

LIVE = {"garnet_live1": "2026-12-08", "garnet_e13_live_a": "2026-12-23", "garnet_e13_live_b": "2026-12-24"}  # one job per batch, no jobs.json

rows = []
for d in sorted((ROOT / "runs").iterdir()):
    # the three correlated-readout rounds store their counts in counts.json
    if not d.is_dir() or not ((d / "records.jsonl").exists() or (d / "counts.json").exists()):
        continue
    rule = next((r for r in RULES if re.match(r[0], d.name)), None)
    if rule is None:
        continue
    jobs = json.loads((d / "jobs.json").read_text()) if (d / "jobs.json").exists() else []
    date = dt.datetime.fromtimestamp(min(j["submitted"] for j in jobs), dt.timezone.utc).strftime("%Y-%m-%d") if jobs else LIVE.get(d.name, "")
    cal = sorted({v[:8] for v in json.loads((d / "calibration_ids.json").read_text()).values() if v}) if (d / "calibration_ids.json").exists() else []
    st, why = STATUS.get(d.name, ("valid", ""))
    if "_na_" in d.name and st == "valid":
        why = "checks before submission passed; no endpoint computed before the last session"
    if d.name in audit and st == "valid":
        why = "day check verified" if audit[d.name]["verified"] else "day check not on record"
    rows.append({"session": d.name, "device": d.name.split("_")[0], "date_utc": date, "calibration_set": " ".join(cal) or ("not recorded" if (d / "counts.json").exists() else "not retrievable"),
                 "programme": rule[1], "role": rule[2], "status": st, "reason": why, "analyses": rule[3]})
rows.append({"session": "emerald_em_s04 (first attempt)", "device": "emerald", "date_utc": "", "calibration_set": "",
             "programme": "certified prospective", "role": "primary", "status": "aborted",
             "reason": "credits ran out after the calibration job; set aside unanalysed and rerun whole", "analyses": "none"})
done = {r["session"] for r in rows}
for s, prog, role, why in PENDING:
    if s in done:
        continue
    rows.append({"session": s, "device": s.split("_")[0], "date_utc": "", "calibration_set": "", "programme": prog,
                 "role": role, "status": "pending", "reason": why, "analyses": "will enter on completion"})
for s, prog, role, why in MOVED:
    rows.append({"session": s, "device": "emerald", "date_utc": "", "calibration_set": "", "programme": prog, "role": role,
                 "status": "never submitted", "reason": why, "analyses": "none"})
df = pd.DataFrame(rows)
df.to_csv(ROOT / "results" / "session_accounting.csv", index=False)

esc = lambda s: str(s).replace("_", r"\_").replace("&", r"\&").replace(">", "$>$")
R = r">{\raggedright\arraybackslash}"
lines = [r"\begin{longtable}{@{}" + "".join(R + f"p{{{w}\\textwidth}}" for w in (0.17, 0.06, 0.09, 0.2, 0.12, 0.29)) + "@{}}",
         r"\caption{Every IQM session attempted, and three planned sessions that were moved before submission: date of first submission (UTC), provider calibration set, programme and role, status, and the reason for any exclusion or replacement (\texttt{scripts/session\_accounting.py}; full table with the analyses using each session in \texttt{results/session\_accounting.csv})}\label{tab:accounting}\\",
         r"\toprule Session & Date & Cal.\ set & Programme / role & Status & Reason\\ \midrule \endfirsthead",
         r"\toprule Session & Date & Cal.\ set & Programme / role & Status & Reason\\ \midrule \endhead"]
for r in sorted(rows, key=lambda r: (r["date_utc"] or "9999", r["session"])):
    lines.append(" & ".join(esc(x) for x in (r["session"], r["date_utc"][5:], r["calibration_set"], f'{r["programme"]} / {r["role"]}', r["status"], r["reason"])) + r"\\")
lines += [r"\bottomrule", r"\end{longtable}"]
(ROOT / "results" / "session_accounting.tex").write_text("\n".join(lines) + "\n")
print(df.groupby(["role", "status"]).size().to_string())
print(len(df), "rows")
