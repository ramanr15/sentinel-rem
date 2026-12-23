"""Channel-local restarts for the certified controller (Corollary 3.2; plan docs/PLAN_E16.md).

A new module: it subclasses the frozen controller and changes nothing in the frozen files
(src/sentinel_rem/monitor.py, policies.py, model.py, evaluate.py stay byte-identical).

ChannelLocalDetector  the plug-in-free e-detector of ExactChangeDetector, with one segment per
                      channel: a channel whose statistic reaches log(C/alpha_run) is restarted
                      fresh (its next batch seeds it); every other channel keeps its history.
                      Before any restart its statistic equals ExactChangeDetector's.
LocalCertifiedSentinel the certified controller (split channels, fresh restarts, Jeffreys bank,
                      fixed-share weights) with restarts confined to the alarmed channels: the
                      bank entries of the alarmed (qubit, prepared state) pairs are reset to the
                      prior and receive the alarm batch at weight 1/2, as the production bank
                      does for every entry; the other entries and the bank weights are kept.
"""
from __future__ import annotations

import numpy as np
from scipy.special import logsumexp

from .monitor import _log_jeffreys, _log_mle
from .policies import ModelView, Sentinel


class ChannelLocalDetector:
    def __init__(self, alpha_run: float, channels: int):
        self.alpha_run, self.channels = alpha_run, channels
        self.log_threshold = float(np.log(channels / alpha_run))
        self.history = []

    @staticmethod
    def _split(local):
        k = np.stack([local[:, 0, 1], local[:, 1, 0]], axis=1).astype(float)
        m = local.sum(-1).astype(float)
        return k.reshape(-1), m.reshape(-1)

    def seed(self, local_counts):
        k, m = self._split(local_counts)
        self.Kh, self.Mh = [k], [m]
        self.start = np.zeros(k.size, dtype=int)
        self.pending = np.zeros(k.size, dtype=bool)
        self.shape = local_counts.shape[0], 2

    def log_stat(self):
        t = len(self.Kh) - 1
        C = self.Kh[0].size
        Kc = np.vstack([np.zeros(C), np.cumsum(np.stack(self.Kh), 0)])
        Mc = np.vstack([np.zeros(C), np.cumsum(np.stack(self.Mh), 0)])
        s, idx = self.start, np.arange(C)
        bK, bM = Kc[s, idx], Mc[s, idx]
        Kt, Mt = Kc[t + 1] - bK, Mc[t + 1] - bM
        terms = []
        for j in range(1, t + 1):
            i = j - s
            ok = i >= 1
            kp, mp = Kc[j] - bK, Mc[j] - bM
            lw = -np.log(np.where(ok, i * (i + 1.0), 1.0))
            v = lw + _log_jeffreys(kp, mp) + _log_jeffreys(Kt - kp, Mt - mp)
            terms.append(np.where(ok, v, -np.inf))
        if not terms:
            return np.full(C, -np.inf)
        stat = logsumexp(np.stack(terms), axis=0) - _log_mle(Kt, Mt)
        return np.where(t - s >= 1, stat, -np.inf)

    def update(self, local_add) -> dict:
        k, m = self._split(local_add)
        self.Kh.append(k); self.Mh.append(m)
        t = len(self.Kh) - 1
        self.start[self.pending] = t
        self.pending[:] = False
        stat = self.log_stat()
        mask = stat >= self.log_threshold
        self.pending |= mask
        rec = {"monitoring": True, "alarm": bool(mask.any()), "max_logR": float(np.max(stat)),
               "log_threshold": self.log_threshold, "mask": mask.reshape(self.shape)}
        self.history.append(rec)
        return rec


class LocalCertifiedSentinel(Sentinel):
    name = "sentinel_certified_local"

    def __init__(self, n, pairs, alpha_run=0.024, **kw):
        super().__init__(n, pairs, reset_on_alarm=True, detector="exact", reset_mode="fresh",
                         split_circuits=True, alpha_run=alpha_run, bank_restart="shrink:0.5", **kw)
        self.name = "sentinel_certified_local"

    def start(self, t0_full, t0_sub):
        super().start(t0_full, t0_sub)
        ns = t0_sub.circ.shape[0]
        self.det = ChannelLocalDetector(self.alpha_run, channels=ns * self.n)
        self.det.seed(self._det_counts(t0_sub))

    def step(self, t, st):
        for lam, p in zip(self.lambdas, self.bank):
            p.decay(lam)
        ll = np.array([p.log_predictive(st) for p in self.bank])
        lw = self.logw + ll
        lw -= np.logaddexp.reduce(lw)
        w = (1 - self.share) * np.exp(lw) + self.share / len(lw)
        self.logw = np.log(w)
        rec = self.det.update(self._det_counts(st))
        for p in self.bank:
            p.add(st)
        if rec["alarm"]:
            rows, preps = np.nonzero(rec["mask"])
            for r, s in zip(rows, preps):
                q = int(r) % self.n
                for p in self.bank:
                    p.local[q, s, :] = self.prior + 0.5 * st.local[q, s, :]
        self.last = {"alarm": rec["alarm"], "max_logR": rec["max_logR"], "log_threshold": rec["log_threshold"],
                     "alarmed_qubits": sorted({int(r) % self.n for r in np.nonzero(rec["mask"])[0]}),
                     "weights": np.exp(self.logw).round(4).tolist()}
        return ModelView([p.copy() for p in self.bank], np.exp(self.logw))
