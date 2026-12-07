"""Calibration policies. All receive the same data stream, in time order.

Budget matching (see docs/PREREGISTRATION.md): an initial calibration block of
C0 + T*c shots is acquired before batch 1, and every batch carries c sentinel
shots. ``StaticMatched`` uses the whole initial block and nothing afterwards.
Every sentinel-using policy uses a C0-shot subsample of the initial block plus the
per-batch sentinels. All policies therefore spend exactly C0 + T*c calibration
shots; they differ only in *when* those shots were taken and how they are weighted.
"""
from __future__ import annotations

import numpy as np

from .model import ModelView, ReadoutPosterior, SentinelStats
from .monitor import ExactChangeDetector, SRDetector


class Policy:
    name = "policy"
    uses_sentinels = True

    def __init__(self, n, pairs, prior=0.5):
        self.n, self.pairs, self.prior = n, list(pairs), prior

    def _new(self):
        return ReadoutPosterior(self.n, self.pairs, self.prior)

    def start(self, t0_full: SentinelStats, t0_sub: SentinelStats):
        raise NotImplementedError

    def step(self, t: int, st: SentinelStats) -> ModelView:
        raise NotImplementedError

    def info(self) -> dict:
        return {}


class Unmitigated(Policy):
    name = "unmitigated"
    uses_sentinels = False

    def start(self, t0_full, t0_sub):
        pass

    def step(self, t, st):
        return ModelView([], np.ones(0), pairs=self.pairs, identity=True)


class StaticMatched(Policy):
    """Calibrate once with the full budget, never update (common practice)."""
    name = "static"
    uses_sentinels = False

    def start(self, t0_full, t0_sub):
        self.post = self._new()
        self.post.add(t0_full)

    def step(self, t, st):
        return ModelView([self.post], np.ones(1))


class Window(Policy):
    """Interleaved calibration with a fixed sliding window of W batches."""

    def __init__(self, n, pairs, W=3, prior=0.5):
        super().__init__(n, pairs, prior)
        self.W, self.name = W, f"window{W}"

    def start(self, t0_full, t0_sub):
        self.t0, self.buf = t0_sub, []

    def step(self, t, st):
        self.buf = (self.buf + [st])[-self.W:]
        post = self._new()
        if len(self.buf) < self.W:
            post.add(self.t0)
        for s in self.buf:
            post.add(s)
        return ModelView([post], np.ones(1))


class WindowAlarm(Window):
    """Sliding window plus the same Shiryaev-Roberts alarm: on an alarm the window
    is emptied and restarts from the current block. This is the "sliding window +
    an off-the-shelf change detector" combination."""

    def __init__(self, n, pairs, W=3, prior=0.5, alpha=0.002, warmup=2):
        super().__init__(n, pairs, W, prior)
        self.alpha, self.warmup, self.name = alpha, warmup, f"window{W}_alarm"

    def start(self, t0_full, t0_sub):
        super().start(t0_full, t0_sub)
        self.det = SRDetector(self.n, alpha=self.alpha, warmup=self.warmup)
        self.det.seed(t0_sub.local)
        self.fresh = False

    def step(self, t, st):
        rec = self.det.update(st.local)
        if rec["alarm"]:
            self.buf, self.fresh = [], True
        self.buf = (self.buf + [st])[-self.W:]
        post = self._new()
        if len(self.buf) < self.W and not self.fresh:
            post.add(self.t0)
        for b in self.buf:
            post.add(b)
        return ModelView([post], np.ones(1))


class Periodic(Policy):
    """Full recalibration every P batches, using the P sentinel blocks since the last one."""

    def __init__(self, n, pairs, P=4, prior=0.5):
        super().__init__(n, pairs, prior)
        self.P, self.name = P, f"periodic{P}"

    def start(self, t0_full, t0_sub):
        self.post, self.buf = self._new(), []
        self.post.add(t0_sub)

    def step(self, t, st):
        self.buf.append(st)
        if len(self.buf) == self.P:
            self.post = self._new()
            for s in self.buf:
                self.post.add(s)
            self.buf = []
        return ModelView([self.post], np.ones(1))


class FixedForget(Policy):
    def __init__(self, n, pairs, lam=0.8, prior=0.5):
        super().__init__(n, pairs, prior)
        self.lam, self.name = lam, f"forget{lam:g}"

    def start(self, t0_full, t0_sub):
        self.post = self._new()
        self.post.add(t0_sub)

    def step(self, t, st):
        self.post.decay(self.lam)
        self.post.add(st)
        return ModelView([self.post], np.ones(1))


class Sentinel(Policy):
    """Proposed controller.

    * a bank of exponentially-forgetting posteriors (one per forgetting factor);
    * bank weights updated by each filter's one-step-ahead predictive likelihood of
      the new sentinel block, with a fixed-share step so the bank can re-adapt;
    * a Shiryaev-Roberts e-detector (false-alarm bound exact for a known reference
      rate, verified empirically with the plug-in); on alarm every filter is
      restarted from the current block, so stale calibration is dropped at once.
    """
    name = "sentinel"

    def __init__(self, n, pairs, lambdas=(1.0, 0.9, 0.7, 0.4), share=0.05, alpha=0.002,
                 warmup=2, reset_on_alarm=True, prior=0.5, detector="sr", alpha_run=0.024,
                 reset_mode="alarm_batch", split_circuits=False, bank_restart="alarm_batch"):
        super().__init__(n, pairs, prior)
        self.split_circuits = split_circuits
        # "alarm_batch": after an alarm the bank restarts from the alarm batch's sentinels;
        # "discard": the alarm batch calibrates only its own targets, and the bank restarts
        # empty from the next batch, so no selected batch enters later calibrations
        self.bank_restart = bank_restart
        self.detector, self.alpha_run, self.reset_mode = detector, alpha_run, reset_mode
        self.lambdas, self.share = tuple(lambdas), share
        self.alpha, self.warmup, self.reset_on_alarm = alpha, warmup, reset_on_alarm
        if not reset_on_alarm:
            self.name = "sentinel_noreset"

    def start(self, t0_full, t0_sub):
        self.bank = []
        for _ in self.lambdas:
            p = self._new()
            p.add(t0_sub)
            self.bank.append(p)
        self.logw = np.full(len(self.lambdas), -np.log(len(self.lambdas)))
        if self.detector == "exact":
            if self.split_circuits:
                # one channel per (sentinel circuit, qubit): A2 then holds even with crosstalk;
                # each circuit prepares each qubit in one state, so there are ns * n channels
                ns = t0_sub.circ.shape[0]
                self.det = ExactChangeDetector(ns * self.n, alpha_run=self.alpha_run,
                                               reset_mode=self.reset_mode, channels=ns * self.n)
            else:
                self.det = ExactChangeDetector(self.n, alpha_run=self.alpha_run, reset_mode=self.reset_mode)
        else:
            self.det = SRDetector(self.n, alpha=self.alpha, warmup=self.warmup, reset_mode=self.reset_mode)
        self.det.seed(self._det_counts(t0_sub))
        self.last = {}

    def _det_counts(self, st):
        return st.circ.reshape(-1, 2, 2) if self.split_circuits else st.local

    def step(self, t, st):
        # 1. predictive scoring of the new block under each filter (before seeing it)
        for lam, p in zip(self.lambdas, self.bank):
            p.decay(lam)
        ll = np.array([p.log_predictive(st) for p in self.bank])
        lw = self.logw + ll
        lw -= np.logaddexp.reduce(lw)
        w = (1 - self.share) * np.exp(lw) + self.share / len(lw)
        self.logw = np.log(w)
        # 2. drift test
        rec = self.det.update(self._det_counts(st))
        # 3. update / restart
        if rec["alarm"] and self.reset_on_alarm:
            for p in self.bank:
                p.reset()
            self.logw = np.full(len(self.lambdas), -np.log(len(self.lambdas)))
            if self.bank_restart.startswith("shrink:"):
                # partial discard: the selected alarm batch enters the restarted bank
                # with weight w < 1 (fewer effective shots, wider intervals)
                w = float(self.bank_restart.split(":")[1])
                for p in self.bank:
                    p.add(st, weight=w)
                self.last = {"alarm": True, "max_logR": rec["max_logR"], "log_threshold": rec["log_threshold"],
                             "weights": np.exp(self.logw).round(4).tolist()}
                return ModelView([p.copy() for p in self.bank], np.exp(self.logw))
            if self.bank_restart == "discard":
                own = self._new()
                own.add(st)
                self.last = {"alarm": True, "max_logR": rec["max_logR"], "log_threshold": rec["log_threshold"],
                             "weights": np.exp(self.logw).round(4).tolist()}
                return ModelView([own], np.ones(1))
        for p in self.bank:
            p.add(st)
        self.last = {"alarm": rec["alarm"], "max_logR": rec["max_logR"],
                     "log_threshold": rec["log_threshold"],
                     "weights": np.exp(self.logw).round(4).tolist()}
        return ModelView([p.copy() for p in self.bank], np.exp(self.logw))

    def info(self):
        return self.last


class Oracle(Policy):
    """Simulation only: the true channel of the batch (upper bound)."""
    name = "oracle"
    uses_sentinels = False

    def __init__(self, n, pairs, truth_fn, prior=0.5):
        super().__init__(n, pairs, prior)
        self.truth_fn = truth_fn

    def start(self, t0_full, t0_sub):
        pass

    def step(self, t, st):
        return ModelView([], np.ones(0), pairs=self.pairs, fixed=self.truth_fn(t))


def default_policies(n, pairs, cfg: dict, truth_fn=None):
    """All policies share one readout-model class so the comparison is like-for-like.

    cfg["policy"]["model"] = "local" (pre-registered default: tensored per-qubit
    channels, as in M3-style calibration) or "pair" (adds 4x4 blocks on matched
    coupled pairs). The other model class is always run for the sentinel controller
    as an ablation ("sentinel_pair" or "sentinel_local"), at no hardware cost.
    """
    pc = cfg.get("policy", {})
    model = pc.get("model", "local")
    mp = list(pairs) if model == "pair" else []
    kw = dict(lambdas=pc.get("lambdas", (1.0, 0.9, 0.7, 0.4)), share=pc.get("share", 0.05),
              alpha=pc.get("alpha", 0.002), warmup=pc.get("warmup", 2))
    pols = [
        Unmitigated(n, mp),
        StaticMatched(n, mp),
        Periodic(n, mp, P=pc.get("period", 4)),
        Window(n, mp, W=pc.get("window", 3)),
        FixedForget(n, mp, lam=pc.get("fixed_lambda", 0.8)),
        Sentinel(n, mp, reset_on_alarm=False, **kw),
        Sentinel(n, mp, reset_on_alarm=True, **kw),
    ]
    alt = Sentinel(n, [] if model == "pair" else list(pairs), reset_on_alarm=True, **kw)
    alt.name = "sentinel_local" if model == "pair" else "sentinel_pair"
    pols.append(alt)
    if pc.get("exact_arm"):
        ex = Sentinel(n, mp, reset_on_alarm=True, detector="exact",
                      alpha_run=pc.get("alpha_run", 0.024), **kw)
        ex.name = "sentinel_exact"
        pols.append(ex)
    if pc.get("certified_arm", True):
        # the certified configuration: plug-in-free detector (Prop. 2) with fresh restarts (Prop. 3),
        # one channel per sentinel circuit so that A2 holds under readout crosstalk
        ce = Sentinel(n, mp, reset_on_alarm=True, detector="exact", reset_mode="fresh",
                      split_circuits=pc.get("split_circuits", True), alpha_run=pc.get("alpha_run", 0.024),
                      bank_restart=pc.get("certified_bank_restart", "shrink:0.5"), **kw)
        ce.name = "sentinel_certified"
        pols.append(ce)
    ex = pc.get("extra_baselines", {})
    for W in ex.get("windows", []):
        pols.append(Window(n, mp, W=W))
    for lam in ex.get("forgets", []):
        pols.append(FixedForget(n, mp, lam=lam))
    for W in ex.get("window_alarm", []):
        pols.append(WindowAlarm(n, mp, W=W, alpha=kw["alpha"], warmup=kw["warmup"]))
    for v in ex.get("sentinel_variants", []):   # {"name": ..., "kwargs": {...}}
        kv = dict(kw)
        kv.update(v.get("kwargs", {}))
        sv = Sentinel(n, mp, reset_on_alarm=True, **kv)
        sv.name = v["name"]
        pols.append(sv)
    if truth_fn is not None:
        pols.append(Oracle(n, pairs, truth_fn))
    # drop duplicates by name (an extra baseline may repeat a default one)
    only = set(pc.get("only_policies", []))
    seen, out = set(), []
    for p in pols:
        if only and p.name not in only:
            continue
        if p.name not in seen:
            seen.add(p.name)
            out.append(p)
    return out
