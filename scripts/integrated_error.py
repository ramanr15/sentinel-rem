"""Accumulated mitigation error of the whole controller against its alternatives (review request).

The question is not how often each detector alarms but how much calibration error each complete
controller accumulates over a session, at the same calibration budget. Model-level simulation of
the hardware session shape: six qubits, the four hardware sentinel patterns at 200 shots each per
batch (400 per prepared bit; split counts kept per circuit), T = 12 batches, an initial block of
800 shots per prepared bit for the adaptive policies and the whole budget (800 + 12 x 400 per bit)
for static calibration, rates drawn as in scripts/memory_study.py, change batch tau drawn from 5..8.

Policies (production classes from sentinel_rem.policies unless noted):
  static          budget-matched static calibration
  window3         interleaved calibration, window of 3 batches, no alarm
  bank_only       forgetting bank without alarm (Sentinel, reset_on_alarm=False)
  cert_window3    window of 3 restarted by the certified detector (split channels, fresh restart) [here]
  conv_window3    window of 3 restarted by the plug-in Shiryaev-Roberts alarm (the conventional design)
  s_pre           S-PRE: bank + plug-in alarm, pooled channels, alarm-batch restart
  s_cert          S-CERT: bank + certified alarm, split channels, fresh restart, half-weight bank restart
  oracle_window3  window of 3 restarted exactly at the true change batch (not realisable) [here]

Metric per batch: error of a mitigated single-qubit <Z> due to calibration alone, averaged over
qubits and true <Z> in {-1, -0.5, 0, 0.5, 1}. Reported per scenario: mean over post-change batches
(the accumulated error divided by its length), worst post-change batch, mean pre-change error,
sessions with an alarm before the change, and mean first-alarm delay.

    python scripts/integrated_error.py --reps 300
Output: results/integrated_error/{sessions.csv, summary.csv}
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.model import SentinelStats  # noqa: E402
from sentinel_rem.monitor import ExactChangeDetector  # noqa: E402
from sentinel_rem.policies import Sentinel, StaticMatched, Window, WindowAlarm  # noqa: E402

N, T, M, M0 = 6, 12, 200, 800
PAT = np.array([[0] * 6, [1] * 6, [0, 1, 0, 1, 0, 1], [1, 0, 1, 0, 1, 0]])
ZS = np.array([-1.0, -0.5, 0.0, 0.5, 1.0])
SCEN = {"none": (0.0, "all", "step"), "step_all_0.08": (0.08, "all", "step"), "step_all_0.04": (0.04, "all", "step"),
        "step_all_0.02": (0.02, "all", "step"), "step_one_0.08": (0.08, "one", "step"),
        "step_one_0.04": (0.04, "one", "step"), "ramp_all_0.04": (0.04, "all", "ramp")}


class CertWindowAlarm(WindowAlarm):
    """Window of W restarted by the certified detector (split channels, fresh restart)."""

    def __init__(self, n, pairs, W=3):
        super().__init__(n, pairs, W)
        self.name = f"cert_window{W}"

    def start(self, t0_full, t0_sub):
        Window.start(self, t0_full, t0_sub)
        c = 4 * self.n
        self.det = ExactChangeDetector(c, alpha_run=0.024, reset_mode="fresh", channels=c)
        self.det.seed(t0_sub.circ.reshape(-1, 2, 2))
        self.fresh = False

    def step(self, t, st):
        rec = self.det.update(st.circ.reshape(-1, 2, 2))
        if rec["alarm"]:
            self.buf, self.fresh = [], True
        self.alarmed = bool(rec["alarm"])
        return self._view(st)

    def _view(self, st):
        self.buf = (self.buf + [st])[-self.W:]
        post = self._new()
        if len(self.buf) < self.W and not self.fresh:
            post.add(self.t0)
        for b in self.buf:
            post.add(b)
        from sentinel_rem.policies import ModelView
        return ModelView([post], np.ones(1))


class OracleWindow(CertWindowAlarm):
    """Window of W restarted exactly at the true change batch (simulation only)."""

    def __init__(self, n, pairs, tau, W=3):
        super().__init__(n, pairs, W)
        self.tau, self.name = tau, f"oracle_window{W}"

    def start(self, t0_full, t0_sub):
        Window.start(self, t0_full, t0_sub)
        self.fresh = False

    def step(self, t, st):
        if t == self.tau:
            self.buf, self.fresh = [], True
        self.alarmed = t == self.tau
        return self._view(st)


def stats(e0, e1, m, rng):
    circ = np.zeros((4, N, 2, 2))
    for c, s in enumerate(PAT):
        for q in range(N):
            p = e1[q] if s[q] else e0[q]
            f = rng.binomial(m, p)
            circ[c, q, s[q], 1 - s[q]] = f
            circ[c, q, s[q], s[q]] = m - f
    return SentinelStats(circ.sum(0), np.zeros((0, 4, 4)), circ)


def path(scen, rng):
    delta, extent, shape = SCEN[scen]
    e0, e1 = rng.uniform(0.005, 0.03, N), rng.uniform(0.015, 0.06, N)
    E0, E1 = np.tile(e0, (T + 1, 1)), np.tile(e1, (T + 1, 1))
    tau = int(rng.integers(5, 9))
    mask = np.ones(N, bool) if extent == "all" else np.eye(N, dtype=bool)[rng.integers(N)]
    if shape == "step":
        E1[tau:, mask] += delta
    else:  # ramp from tau to the end
        k = np.clip((np.arange(T + 1) - tau + 1) / (T - tau + 1), 0, 1)[:, None]
        E1 = E1 + delta * k * mask[None, :]
    return E0, E1, tau


def policies(tau):
    s_pre = Sentinel(N, [], alpha=0.002, warmup=2)
    s_pre.name = "s_pre"
    s_cert = Sentinel(N, [], detector="exact", reset_mode="fresh", split_circuits=True, alpha_run=0.024,
                      bank_restart="shrink:0.5", alpha=0.002, warmup=2)
    s_cert.name = "s_cert"
    bank = Sentinel(N, [], reset_on_alarm=False)
    bank.name = "bank_only"
    conv = WindowAlarm(N, [], W=3, alpha=0.002, warmup=2)
    conv.name = "conv_window3"
    return [StaticMatched(N, []), Window(N, [], W=3), bank, CertWindowAlarm(N, [], 3), conv, s_pre, s_cert,
            OracleWindow(N, [], tau, 3)]


def alarm_of(p):
    if hasattr(p, "alarmed"):
        return p.alarmed
    if p.name in ("conv_window3",):
        return bool(getattr(p, "_last_alarm", False))
    info = p.info() if hasattr(p, "info") else {}
    return bool(info.get("alarm", False))


def run_one(scen, rng):
    E0, E1, tau = path(scen, rng)
    t0_sub = stats(E0[0], E1[0], M0 // 2, rng)          # 800 per prepared bit
    t0_full = stats(E0[0], E1[0], (M0 + T * 2 * M) // 2, rng)
    pols = policies(tau)
    for p in pols:
        p.start(t0_full, t0_sub)
    err = {p.name: np.zeros(T) for p in pols}
    first = {p.name: None for p in pols}
    for t in range(1, T + 1):
        st = stats(E0[t], E1[t], M, rng)
        for p in pols:
            if p.name == "conv_window3":
                rec_alarm = None
                old = p.det.update

                def upd(x, _old=old):
                    r = _old(x)
                    p._last_alarm = bool(r["alarm"])
                    return r
                p.det.update = upd
            view = p.step(t, st)
            if p.name == "conv_window3":
                p.det.update = old
            L, _ = view.mean()
            e0h, e1h = L[:, 0, 1], L[:, 1, 0]
            zobs = (1 - E0[t] - E1[t])[:, None] * ZS[None, :] + (E1[t] - E0[t])[:, None]
            zhat = (zobs - (e1h - e0h)[:, None]) / (1 - e0h - e1h)[:, None]
            err[p.name][t - 1] = np.abs(zhat - ZS[None, :]).mean()
            if first[p.name] is None and p.name not in ("static", "window3", "bank_only") and alarm_of(p):
                first[p.name] = t
    rows = []
    for name, e in err.items():
        f = first[name]
        rows.append({"scenario": scen, "policy": name, "tau": tau,
                     "pre_err": float(e[:tau - 1].mean()) if tau > 1 else np.nan,
                     "post_err": float(e[tau - 1:].mean()), "post_worst": float(e[tau - 1:].max()),
                     "early_alarm": f is not None and f < tau,
                     "delay": (f - tau) if (f is not None and f >= tau) else np.nan})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=300)
    ap.add_argument("--scen", nargs="*", default=list(SCEN))
    ap.add_argument("--out", default="results/integrated_error")
    a = ap.parse_args()
    rng = np.random.default_rng(20261222 + sum(map(ord, "".join(a.scen))))
    out = []
    for scen in a.scen:
        for _ in range(a.reps):
            out += run_one(scen, rng)
        print(scen, flush=True)
    o = Path(a.out)
    o.mkdir(parents=True, exist_ok=True)
    tag = "_".join(a.scen) if a.scen != list(SCEN) else "all"
    pd.DataFrame(out).to_csv(o / f"sessions_{tag}.csv", index=False)


def summarise(o=Path("results/integrated_error")):
    df = pd.concat([pd.read_csv(p) for p in sorted(o.glob("sessions_*.csv"))], ignore_index=True)
    g = df.groupby(["scenario", "policy"])
    s = pd.DataFrame({"post_err_x1e3": 1e3 * g.post_err.mean(), "post_worst_x1e3": 1e3 * g.post_worst.mean(),
                      "pre_err_x1e3": 1e3 * g.pre_err.mean(), "early_alarm": g.early_alarm.mean(),
                      "detected_frac": g.delay.apply(lambda x: x.notna().mean()), "mean_delay": g.delay.mean(),
                      "sessions": g.size()}).round(3).reset_index()
    s.to_csv(o / "summary.csv", index=False)
    return s


if __name__ == "__main__":
    if sys.argv[1:] == ["--summarise"]:
        print(summarise().to_string(index=False))
    else:
        main()
