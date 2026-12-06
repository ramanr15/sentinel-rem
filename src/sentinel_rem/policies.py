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
                 warmup=2, reset_on_alarm=True, prior=0.5, detector="sr", alpha_run=0.024):
        super().__init__(n, pairs, prior)
        self.detector, self.alpha_run = detector, alpha_run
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
            self.det = ExactChangeDetector(self.n, alpha_run=self.alpha_run)
        else:
            self.det = SRDetector(self.n, alpha=self.alpha, warmup=self.warmup)
        self.det.seed(t0_sub.local)
        self.last = {}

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
        rec = self.det.update(st.local)
        # 3. update / restart
        if rec["alarm"] and self.reset_on_alarm:
            for p in self.bank:
                p.reset()
            self.logw = np.full(len(self.lambdas), -np.log(len(self.lambdas)))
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
    ex = pc.get("extra_baselines", {})
    for W in ex.get("windows", []):
        pols.append(Window(n, mp, W=W))
    for lam in ex.get("forgets", []):
        pols.append(FixedForget(n, mp, lam=lam))
    for W in ex.get("window_alarm", []):
        pols.append(WindowAlarm(n, mp, W=W, alpha=kw["alpha"], warmup=kw["warmup"]))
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
