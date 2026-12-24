"""Cause attribution for an alarm: readout change, preparation change, or unresolved
(review request: make the preparation check a standard part of the controller).

The |1> sentinels are prepared with an X gate, so a drifting X gate moves the effective channel
exactly as readout drift would. A pattern prepared with two X gates (ideally |0>) is read with the
same P(1|0) as the plain |0> sentinel, so among the flips of the two patterns, the fraction that
came from the XX pattern is 1/2 whatever the readout does, and rises when preparation degrades.

Cause detector. Per qubit, the number of XX flips out of all flips of the two check patterns in a
batch is binomial with a rate r that is constant unless preparation changes (a readout change of
P(0|1), the relaxation studied here, does not touch either pattern; a change of P(1|0) leaves r near
1/2). The certified plug-in-free change detector (Proposition 2) is applied to this rate, one
channel per qubit, at level alpha_c; so the probability that it ever attributes a change to
preparation when preparation did not change is at most alpha_c, at any time (Ville's inequality,
under A1-A3 for the check channels). Its threshold is log(n / alpha_c).

States after a main alarm at batch t_a (or after a cause alarm, whichever comes first):
  PREPARATION  the cause detector has alarmed;
  READOUT      at least one batch after t_a, no cause alarm, and the upper 95% bound on the rise
               of the XX flip rate since t_a is below tol: a preparation change large enough to
               matter is excluded;
  UNRESOLVED   otherwise.
The gated controller recalibrates only in READOUT; in PREPARATION and UNRESOLVED it keeps the
calibration it had before the change was signalled.
"""
from __future__ import annotations

import numpy as np

from .bits import counts_to_arrays
from .model import ModelView
from .monitor import ExactChangeDetector
from .policies import Policy, Sentinel



def check_counts(rec, n):
    """Per-qubit flips of the XX and plain-zero check patterns, and their shots."""
    out = {}
    for key in ("chk:xx", "chk:zero"):
        if key not in rec["counts"]:          # the calibration block carries no check patterns
            out[key] = (np.zeros(n), 0.0)
            continue
        b, w = counts_to_arrays(rec["counts"][key], n)
        out[key] = ((w[:, None] * (b == 1)).sum(0), float(w.sum()))
    return out


def _sentinel_p01(rec, design):
    """Per-qubit flips and shots of the |1>-prepared sentinel channels in one record."""
    n, S = design["n"], np.asarray(design["sentinels"])
    k, m = np.zeros(n), np.zeros(n)
    for r, s in enumerate(S):
        b, w = counts_to_arrays(rec["counts"][f"sent:{r}"], n)
        for q in range(n):
            if s[q] == 1:
                k[q] += float((w * (b[:, q] == 0)).sum()); m[q] += float(w.sum())
    return k, m


def _change_row(kx, kt):
    """Most likely change batch of a binomial sequence (two-sample likelihood ratio)."""
    def ll(k, m):
        p = np.clip(k / max(m, 1e-9), 1e-9, 1 - 1e-9)
        return k * np.log(p) + (m - k) * np.log(1 - p)
    best, arg = -np.inf, 1
    for j in range(1, len(kx)):
        v = ll(kx[:j].sum(), kt[:j].sum()) + ll(kx[j:].sum(), kt[j:].sum())
        if v > best:
            best, arg = v, j
    return arg


def cause_sequence(records, design, alpha_c=0.01):
    """Causal per-batch information for the gate: the first cause-alarm batch with the change batch
    it estimates (from data up to the alarm only), and per batch the check and sentinel histories."""
    n = design["n"]
    det = ExactChangeDetector(n, alpha_run=alpha_c, reset_mode="fresh", channels=n)

    def loc(c):
        x = np.zeros((n, 2, 2)); kx, _ = c["chk:xx"]; kz, _ = c["chk:zero"]
        x[:, 1, 0], x[:, 1, 1], x[:, 0, 0] = kx, kz, 1
        return x
    det.seed(loc(check_counts(records[0], n)))
    first, onset, hist = None, None, {"xx": [], "sent": []}
    per, KX, KT = {}, [], []
    for rec in records[1:]:
        t = rec["t"]; c = check_counts(rec, n)
        r = det.update(loc(c))
        KX.append(c["chk:xx"][0]); KT.append(c["chk:xx"][0] + c["chk:zero"][0])
        hist["xx"].append(c["chk:xx"]); hist["sent"].append(_sentinel_p01(rec, design))
        if r["alarm"] and first is None:
            first = t
            kx, kt = np.array(KX), np.array(KT)
            q = int(np.argmax(kx[-1] / np.maximum(kt[-1], 1)))
            onset = records[1]["t"] + _change_row(kx[:, q], kt[:, q])
        per[t] = {"xx": list(hist["xx"]), "sent": list(hist["sent"])}
    return first, onset, per


def readout_excluded_prep(h, s, t0=1):
    """After a signal at batch s: is a preparation change that would explain a quarter of the observed
    sentinel shift excluded? An X gate that fails with probability a raises the sentinel P(0|1) by
    about a and the double-X pattern's P(1) by about 2a, so a preparation change explaining a share
    f of a sentinel shift D raises the XX rate by at least about 2fD. READOUT needs the upper 95%
    bound on the XX rise below D/2 (f = 1/4) on every qubit."""
    i = s - t0
    if i < 1 or len(h["xx"]) <= i:
        return False
    def pool(lst):
        k = sum(x[0] for x in lst); m = sum(x[1] for x in lst)
        return np.asarray(k, float), np.maximum(np.asarray(m, float), 1.0)
    kp, mp = pool(h["xx"][:i]); ka, ma = pool(h["xx"][i:])
    sp, np_ = pool(h["sent"][:i]); sa, na = pool(h["sent"][i:])
    a, b = kp / mp, ka / ma
    D = np.max(sa / na - sp / np_)
    se = np.sqrt(a * (1 - a) / mp + b * (1 - b) / ma) + 1e-12
    return bool(D > 0 and np.all(b - a + 1.645 * se < D / 2))


class CauseGatedSentinel(Policy):
    """The certified controller, recalibrating only when the cause is READOUT."""
    name = "sentinel_certified_gated"

    def __init__(self, n, pairs, inner: Sentinel, first_cause, onset, per):
        super().__init__(n, pairs)
        self.inner, self.first_cause, self.onset, self.per = inner, first_cause, onset, per
        self.states = {}

    def start(self, t0_full, t0_sub):
        self.inner.start(t0_full, t0_sub)
        self.views, self.held, self.signal = {}, None, None

    def step(self, t, st):
        view = self.inner.step(t, st)
        alarm = bool(self.inner.info().get("alarm"))
        cause_now = self.first_cause is not None and t >= self.first_cause
        if self.signal is None and (alarm or cause_now):
            self.signal = t
            self.held = self.views.get(t - 1)
        if cause_now and self.onset is not None and not getattr(self, "_reheld", False):
            # hold the calibration from before the change the cause detector estimates
            self.held = self.views.get(self.onset - 1, self.held); self._reheld = True
        if self.signal is None:
            state = "NO-CHANGE"
        elif cause_now:
            state = "PREPARATION"
        elif t > self.signal and readout_excluded_prep(self.per[t], self.signal):
            state = "READOUT"
        else:
            state = "UNRESOLVED"
        self.states[t] = state
        self.views[t] = view
        if state in ("PREPARATION", "UNRESOLVED") and self.held is not None:
            return self.held
        return view
