"""Head-to-head comparison with the alternatives a reviewer names (review request 4.1).

Every method sees the same sentinel counts: an n-qubit block, C = 4n split channels, m shots per
channel and batch, an initial block of 2m per channel, base rate 0.03, T = 24 batches. Changing
sessions carry two changes: P(0|1) of qubit 0 rises by DELTA at batch 9 and of qubit 1 at batch 17
(two split channels each). All alarm-based methods restart fresh (the alarm batch is dropped from
the detector) and their estimator restarts at the alarm batch.

Alarm-based methods
  S-CERT     plug-in-free e-detector, threshold log(C/0.024) from the channel count (no tuning)
  CUSUM      per channel, reference = pooled rate of the current segment before the batch,
             alternative = reference + 0.04; max over channels; threshold tuned by simulation
  SR         Shiryaev-Roberts with the same plug-in likelihood ratio; threshold tuned
  BOCPD      Adams-MacKay Bayesian online change-point detection per channel, Beta(1/2,1/2) prior,
             hazard 1/50; statistic P(1 <= run length <= 3); threshold tuned
  CS         confidence-sequence monitor: Robbins beta-binomial mixture confidence sets for the
             rate of the segment's first batch and of all later batches of the segment, each at
             level alpha/(2C); alarm when they are disjoint. Anytime-valid, untuned; by
             Corollary 3.1 it inherits the restart bound
Estimators without an alarm
  BANK       fixed-share mixture of forgetting memories {1, 0.9, 0.7, 0.4}, never restarted
  DISCOUNT   adaptive Bayesian calibration: Beta posterior discounted by 0.8 per batch

Tuning: each tuned threshold gives 2.4% of change-free 24-batch sessions an alarm at n = 6,
m = 200 (the reference configuration). Reported per method and configuration:
  fa_null       fraction of change-free sessions with any alarm
  fa_per_sess   mean false alarms per changing session (alarm with no change since the restart)
  detect1/2     first and second change caught within 7 batches
  delay1        mean delay to the first change, in batches
  loss          accumulated squared rate error, summed over batches, mean over channels (x 1e3),
                with the restart estimator (pooled since the alarm batch) and with the bank cleared
                at each alarm (loss_bank; the production pairing)
  ms            classical time per batch

    python scripts/method_comparison.py
Output: results/method_comparison.csv
"""
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import betaln, gammaln

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.monitor import ExactChangeDetector  # noqa: E402

P0, T, TAU1, TAU2, DELTA, ALPHA = 0.03, 24, 9, 17, 0.04, 0.024
GRID = np.linspace(1e-4, 0.5, 2000)
LOGG, LOG1G = np.log(GRID), np.log1p(-GRID)


def counts(k, m):
    C = k.size
    x = np.zeros((C // 2, 2, 2))
    k2, m2 = k.reshape(-1, 2), m.reshape(-1, 2)
    x[:, 0, 1], x[:, 0, 0] = k2[:, 0], m2[:, 0] - k2[:, 0]
    x[:, 1, 0], x[:, 1, 1] = k2[:, 1], m2[:, 1] - k2[:, 1]
    return x


def rates(C, change):
    R = np.full((T + 1, C), P0)
    if change:
        R[TAU1:, [0, 1]] += DELTA
        R[TAU2:, [2, 3]] += DELTA
    return R


# ---------------------------------------------------------------- detectors (each: reset(k0,m0), step(k,m)->stat)
class Cert:
    tuned = False

    def __init__(self, C, h=None):
        self.C = C
        self.d = ExactChangeDetector(n=C // 2, alpha_run=ALPHA, reset_mode="fresh", channels=C)
        self.h = self.d.log_threshold

    def reset(self, k, m):
        self.d.reset(counts(k, m) if k is not None else None)
        self.fresh = k is None

    def step(self, k, m):
        if self.fresh:                       # first batch after a fresh restart seeds the detector
            self.d.seed(counts(k, m)); self.fresh = False
            return -np.inf
        self.d.k_hist.append(np.stack([k.reshape(-1, 2)[:, 0], k.reshape(-1, 2)[:, 1]], 1))
        self.d.m_hist.append(np.stack([m.reshape(-1, 2)[:, 0], m.reshape(-1, 2)[:, 1]], 1))
        return float(self.d.log_stat().max())


class PlugIn:
    """CUSUM (kind='cusum') or Shiryaev-Roberts (kind='sr') with a plug-in reference."""
    tuned = True

    def __init__(self, C, h, kind):
        self.C, self.h, self.kind = C, h, kind

    def reset(self, k, m):
        self.K = np.zeros(self.C) if k is None else k.astype(float)
        self.M = np.zeros(self.C) if k is None else m.astype(float)
        self.S = np.zeros(self.C) if self.kind == "cusum" else np.zeros(self.C)

    def step(self, k, m):
        if self.M.min() == 0:
            self.K, self.M = self.K + k, self.M + m
            return -np.inf
        p = np.clip((self.K + 0.5) / (self.M + 1), 1e-4, 0.5)
        q = np.clip(p + DELTA, 1e-4, 0.999)
        llr = k * np.log(q / p) + (m - k) * np.log((1 - q) / (1 - p))
        if self.kind == "cusum":
            self.S = np.maximum(0.0, self.S + llr)
            stat = self.S.max()
        else:
            self.S = np.logaddexp(0.0, self.S) + llr   # log R_t = log(1 + R_{t-1}) + llr
            stat = self.S.max()
        self.K, self.M = self.K + k, self.M + m
        return float(stat)


class BOCPD:
    tuned = True

    def __init__(self, C, h, hazard=1 / 50):
        self.C, self.h, self.H = C, h, hazard

    def reset(self, k, m):
        # run-length distribution over r = 0.. ; sufficient stats per run length
        self.logp = np.zeros((1, self.C))
        self.a = np.full((1, self.C), 0.5) + (0 if k is None else k)
        self.b = np.full((1, self.C), 0.5) + (0 if k is None else m - k)

    def step(self, k, m):
        pred = betaln(self.a + k, self.b + m - k) - betaln(self.a, self.b)   # (R, C)
        grow = self.logp + pred + np.log1p(-self.H)
        cp = np.logaddexp.reduce(self.logp + pred, axis=0) + np.log(self.H)
        logp = np.vstack([cp[None], grow])
        logp -= np.logaddexp.reduce(logp, axis=0)
        self.logp = logp
        self.a = np.vstack([np.full((1, self.C), 0.5) + k, self.a + k])
        self.b = np.vstack([np.full((1, self.C), 0.5) + m - k, self.b + m - k])
        R = logp.shape[0]
        if R < 5:
            return -np.inf
        stat = np.exp(np.logaddexp.reduce(logp[1:4], axis=0))
        return float(stat.max())


class CS:
    tuned = False

    def __init__(self, C, h=None):
        self.C, self.h = C, 0.5
        self.la = np.log(2 * C / ALPHA)

    def _set(self, k, m):
        # Robbins beta-binomial mixture confidence set: {p : log mixture LR(p) < log(2C/alpha)}
        lmix = betaln(0.5 + k, 0.5 + m - k) - betaln(0.5, 0.5)
        ll = k[:, None] * LOGG + (m - k)[:, None] * LOG1G
        return (lmix[:, None] - ll) < self.la

    def reset(self, k, m):
        self.seed = None if k is None else (k.astype(float), m.astype(float))
        self.K = self.M = None

    def step(self, k, m):
        if self.seed is None:
            self.seed = (k.astype(float), m.astype(float)); return -np.inf
        self.K = k.astype(float) if self.K is None else self.K + k
        self.M = m.astype(float) if self.M is None else self.M + m
        s0 = self._set(*self.seed)
        s1 = self._set(self.K, self.M)
        disjoint = ~(s0 & s1).any(axis=1)
        return float(disjoint.any())


from sentinel_rem.monitor import _log_jeffreys, _log_mle  # noqa: E402


class CertLocal:
    """S-CERT statistic per channel with channel-local fresh restarts (Corollary 3.2): only the
    channels whose statistic reaches log(C/alpha) are restarted; the others keep their history."""
    tuned = False
    local = True

    def __init__(self, C, h=None):
        self.C, self.h = C, float(np.log(C / ALPHA))

    def reset(self, k, m):
        self.Kh, self.Mh = [k.astype(float)], [m.astype(float)]
        self.start = np.zeros(self.C, dtype=int)            # row index of each channel's seed
        self.pending = np.zeros(self.C, dtype=bool)          # restarted: next batch seeds

    def step(self, k, m):
        self.Kh.append(k.astype(float)); self.Mh.append(m.astype(float))
        t = len(self.Kh) - 1
        self.start[self.pending] = t; self.pending[:] = False
        Kc = np.vstack([np.zeros(self.C), np.cumsum(np.stack(self.Kh), 0)])    # Kc[r+1] = sum rows<=r
        Mc = np.vstack([np.zeros(self.C), np.cumsum(np.stack(self.Mh), 0)])
        s = self.start
        base_K, base_M = Kc[s, np.arange(self.C)], Mc[s, np.arange(self.C)]
        Kt, Mt = Kc[t + 1] - base_K, Mc[t + 1] - base_M
        stat = np.full(self.C, -np.inf)
        terms = []
        for j in range(1, t + 1):                              # change at row j (> seed row)
            i = j - s
            ok = i >= 1
            kp = Kc[j] - base_K; mp = Mc[j] - base_M
            lw = -np.log(np.where(ok, i * (i + 1.0), 1.0))
            v = lw + _log_jeffreys(kp, np.maximum(mp, 1)) + _log_jeffreys(Kt - kp, np.maximum(Mt - mp, 1))
            terms.append(np.where(ok, v, -np.inf))
        if terms:
            from scipy.special import logsumexp
            stat = logsumexp(np.stack(terms), axis=0) - _log_mle(Kt, Mt)
            stat = np.where(t - s >= 1, stat, -np.inf)
        self.last = stat
        return stat

    def restart(self, mask):
        self.pending |= mask


class CusumLocal(PlugIn):
    local = True

    def __init__(self, C, h):
        super().__init__(C, h, "cusum")

    def step(self, k, m):
        fresh = self.M == 0
        p = np.clip((self.K + 0.5) / (self.M + 1), 1e-4, 0.5)
        q = np.clip(p + DELTA, 1e-4, 0.999)
        llr = k * np.log(q / p) + (m - k) * np.log((1 - q) / (1 - p))
        self.S = np.where(fresh, 0.0, np.maximum(0.0, self.S + llr))
        self.K, self.M = self.K + k, self.M + m
        return self.S

    def restart(self, mask):
        self.K[mask] = 0; self.M[mask] = 0; self.S[mask] = 0


def run_local(det, k0, m0, K, Mm, R, change):
    """Channel-local restarts: an alarm restarts the detector and clears the bank on the alarmed
    channels only. A false alarm is an alarm on a channel with no change since its last restart."""
    C = k0.size
    det.reset(k0, m0)
    last = np.zeros(C, dtype=int)
    chg = {0: TAU1, 1: TAU1, 2: TAU2, 3: TAU2} if change else {}
    Ks = np.tile(k0.astype(float), (4, 1)); Ns = np.tile(m0.astype(float), (4, 1)); w = np.full((4, C), 0.25)
    alarms, fa, lossb = [], 0, 0.0
    t0 = time.perf_counter()
    for t in range(1, T + 1):
        k, m = K[t], Mm[t]
        s = det.step(k, m)
        lp = betaln(Ks + 0.5 + k, Ns - Ks + 0.5 + m - k) - betaln(Ks + 0.5, Ns - Ks + 0.5)
        w = w * np.exp(lp - lp.max(0)); w = 0.95 * w / w.sum(0) + 0.0125
        Ks = LAMS[:, None] * Ks + k; Ns = LAMS[:, None] * Ns + m
        lossb += np.mean(((w * Ks / Ns).sum(0) - R[t]) ** 2)
        hit = np.asarray(s) >= det.h
        if hit.any():
            alarms.append(t)
            for c in np.flatnonzero(hit):
                true = c in chg and last[c] < chg[c] <= t
                fa += not true
            det.restart(hit)
            Ks[:, hit] = k[hit]; Ns[:, hit] = m[hit]; w[:, hit] = 0.25
            last[hit] = t
    ms = (time.perf_counter() - t0) / T * 1e3
    return alarms, fa, np.nan, ms, lossb


# ---------------------------------------------------------------- estimators without an alarm
LAMS = np.array([1.0, 0.9, 0.7, 0.4])


def run_bank(k0, m0, K, Mm, R):
    C = k0.size
    Ks = np.tile(k0.astype(float), (4, 1)); Ns = np.tile(m0.astype(float), (4, 1))
    w = np.full((4, C), 0.25); loss = 0.0
    for t in range(1, T + 1):
        k, m = K[t], Mm[t]
        lp = betaln(Ks + 0.5 + k, Ns - Ks + 0.5 + m - k) - betaln(Ks + 0.5, Ns - Ks + 0.5)
        w = w * np.exp(lp - lp.max(0)); w = 0.95 * w / w.sum(0) + 0.0125
        Ks = LAMS[:, None] * Ks + k; Ns = LAMS[:, None] * Ns + m
        est = (w * Ks / Ns).sum(0)
        loss += np.mean((est - R[t]) ** 2)
    return loss


def run_discount(k0, m0, K, Mm, R, lam=0.8):
    a, b, loss = 0.5 + k0, 0.5 + m0 - k0, 0.0
    for t in range(1, T + 1):
        a = lam * a + K[t]; b = lam * b + Mm[t] - K[t]
        loss += np.mean((a / (a + b) - R[t]) ** 2)
    return loss


# ---------------------------------------------------------------- one session for an alarm method
def run_alarm(det, k0, m0, K, Mm, R, change):
    det.reset(k0, m0)
    C = k0.size
    Ke, Me = k0.astype(float), m0.astype(float)
    Ks = np.tile(k0.astype(float), (4, 1)); Ns = np.tile(m0.astype(float), (4, 1)); w = np.full((4, C), 0.25)
    last_restart, alarms, fa, loss, lossb = 0, [], 0, 0.0, 0.0
    t0 = time.perf_counter()
    for t in range(1, T + 1):
        k, m = K[t], Mm[t]
        s = det.step(k, m)
        Ke, Me = Ke + k, Me + m
        loss += np.mean((Ke / Me - R[t]) ** 2)
        lp = betaln(Ks + 0.5 + k, Ns - Ks + 0.5 + m - k) - betaln(Ks + 0.5, Ns - Ks + 0.5)
        w = w * np.exp(lp - lp.max(0)); w = 0.95 * w / w.sum(0) + 0.0125
        Ks = LAMS[:, None] * Ks + k; Ns = LAMS[:, None] * Ns + m
        lossb += np.mean(((w * Ks / Ns).sum(0) - R[t]) ** 2)
        if s >= det.h:
            true = change and ((last_restart < TAU1 <= t) or (last_restart < TAU2 <= t))
            fa += not true
            alarms.append(t)
            det.reset(None, None)
            Ke, Me = k.astype(float), m.astype(float)   # estimator restarts at the alarm batch
            Ks = np.tile(k.astype(float), (4, 1)); Ns = np.tile(m.astype(float), (4, 1)); w[:] = 0.25
            last_restart = t
    ms = (time.perf_counter() - t0) / T * 1e3
    return alarms, fa, loss, ms, lossb


def sessions(rng, n, m, N, change):
    C = 4 * n
    R = rates(C, change)
    for _ in range(N):
        m0 = np.full(C, 2 * m); Mm = np.full((T + 1, C), m)
        k0 = rng.binomial(m0, P0); K = rng.binomial(Mm, R)
        yield k0, m0, K, Mm, R


def null_stats(make, n, m, N, seed):
    """Max statistic over a change-free session without restarts (for tuning)."""
    rng = np.random.default_rng(seed); out = []
    for k0, m0, K, Mm, R in sessions(rng, n, m, N, False):
        det = make(4 * n, np.inf); det.reset(k0, m0)
        out.append(max(det.step(K[t], Mm[t]) for t in range(1, T + 1)))
    return np.array(out)


MAKERS = {
    "S-CERT": lambda C, h: Cert(C),
    "CUSUM": lambda C, h: PlugIn(C, h, "cusum"),
    "SR": lambda C, h: PlugIn(C, h, "sr"),
    "BOCPD": lambda C, h: BOCPD(C, h),
    "CS": lambda C, h: CS(C),
    "S-CERT-local": lambda C, h: CertLocal(C),
    "CUSUM-local": lambda C, h: CusumLocal(C, h),
}


def main():
    TUNE_N = 2000
    thr = {}
    for name in ("CUSUM", "SR", "BOCPD"):
        s = null_stats(MAKERS[name], 6, 200, TUNE_N, 7)
        thr[name] = float(np.quantile(s, 1 - ALPHA))
        print("tuned", name, thr[name], flush=True)
    rows = []
    configs = [(6, 200, 600, 400), (6, 400, 600, 400), (54, 200, 300, 150), (54, 400, 300, 150)]
    for n, m, NN, NC in configs:
        for name, make in MAKERS.items():
            rng = np.random.default_rng(100 + n + m)
            thr_name = thr.get(name.replace("-local", ""))
            runner = run_local if name.endswith("-local") else run_alarm
            fnull = [len(runner(make(4 * n, thr_name), *s, False)[0]) > 0 for s in sessions(rng, n, m, NN, False)]
            res = [runner(make(4 * n, thr_name), *s, True) for s in sessions(rng, n, m, NC, True)]
            d1 = [min([a for a in r[0] if a >= TAU1], default=np.inf) for r in res]
            d2 = [min([a for a in r[0] if a >= TAU2], default=np.inf) for r in res]
            d1, d2 = np.array(d1), np.array(d2)
            h1 = (d1 <= TAU1 + 6); h2 = (d2 <= TAU2 + 6)
            rows.append({"n": n, "m": m, "method": name, "tuned": MAKERS[name](24, 0).tuned, "restart": "channel" if name.endswith("-local") else "block",
                         "fa_null": float(np.mean(fnull)), "fa_per_sess": float(np.mean([r[1] for r in res])),
                         "detect1": float(h1.mean()), "detect2": float(h2.mean()),
                         "delay1": float((d1[h1] - TAU1).mean()) if h1.any() else np.nan,
                         "loss_x1e3": 1e3 * float(np.mean([r[2] for r in res])),
                         "loss_bank_x1e3": 1e3 * float(np.mean([r[4] for r in res])),
                         "ms": float(np.mean([r[3] for r in res]))})
            print(rows[-1], flush=True)
        rng = np.random.default_rng(100 + n + m)
        for name, fn in (("BANK", run_bank), ("DISCOUNT", run_discount)):
            ss = list(sessions(rng, n, m, NC, True)); t0 = time.perf_counter()
            L = [fn(*s) for s in ss]
            rows.append({"n": n, "m": m, "method": name, "tuned": False, "fa_null": np.nan, "fa_per_sess": np.nan,
                         "detect1": np.nan, "detect2": np.nan, "delay1": np.nan,
                         "loss_x1e3": 1e3 * float(np.mean(L)), "ms": (time.perf_counter() - t0) / len(ss) / T * 1e3})
            print(rows[-1], flush=True)
        pd.DataFrame(rows).to_csv(ROOT / "results" / "method_comparison.csv", index=False)


if __name__ == "__main__":
    main()
