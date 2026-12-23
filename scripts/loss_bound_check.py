"""Numerical check of Proposition 4 (accumulated calibration loss of a restart controller).

One channel with m sentinel shots per batch and an initial block of m0 shots, rate p before the
change batch tau and p + delta from tau on, T batches. The restart estimator uses all counts since
the start of its segment, including the current batch; an alarm at batch a ends the segment after
batch a (batch a is still mitigated with the old segment) and a new segment starts at a + 1.
Detectors: the production ExactChangeDetector (fresh restart, the threshold of a six-qubit block,
24 split channels) and the plug-in SRDetector at a deliberately loose alpha, to show the false-alarm
term. For each setting the script reports the mean accumulated squared error of the rate estimate,
its two parts, and the bound

    E L <= 2 s2 (1 + ln T) / m * E[number of segments] + 2 delta^2 E[min(D + 1, T - tau + 1)],

with s2 = max_t p_t (1 - p_t) (at most 1/4 under A3)

with the expectations on the right estimated from the same runs.

    python scripts/loss_bound_check.py
Output: results/loss_bound_check.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.monitor import ExactChangeDetector, SRDetector  # noqa: E402

P, T, TAU, M0, SIMS = 0.03, 12, 6, 400, 2000


def loc(k, m):
    x = np.zeros((1, 2, 2))
    x[0, 1, 0], x[0, 1, 1], x[0, 0, 0] = k, m - k, 1
    return x


def run(det_kind, delta, m, rng):
    if det_kind == "certified":
        d = ExactChangeDetector(n=1, alpha_run=0.024, reset_mode="fresh", channels=24)
    else:
        d = SRDetector(n=1, alpha=0.2, warmup=2, reset_mode="fresh")
    k0 = rng.binomial(M0, P)
    d.seed(loc(k0, M0))
    seg_k, seg_n = float(k0), float(M0)
    loss = segs = 0.0
    segs = 1
    first_after = None
    for t in range(1, T + 1):
        p = P + (delta if t >= TAU else 0.0)
        k = rng.binomial(m, p)
        seg_k += k
        seg_n += m
        loss += (seg_k / seg_n - p) ** 2
        alarm = bool(d.update(loc(k, m))["alarm"])
        if alarm and t < T:
            seg_k, seg_n = 0.0, 0.0
            segs += 1
            # the next batch starts the segment: handled by adding its counts before use
        if alarm and first_after is None and t >= TAU:
            first_after = t
        if seg_n == 0.0:
            pass
    D = (first_after - TAU) if first_after is not None else np.inf
    return loss, segs, min(D + 1, T - TAU + 1)


def main():
    rng = np.random.default_rng(4)
    rows = []
    for kind in ("certified", "plug-in, alpha 0.2"):
        for delta in (0.0, 0.04, 0.08):
            for m in (200, 400):
                r = np.array([run("certified" if kind == "certified" else "plugin", delta, m, rng) for _ in range(SIMS)])
                L, S, B = r[:, 0], r[:, 1], r[:, 2]
                s2 = (P + delta) * (1 - P - delta)
                bound = 2 * s2 * (1 + np.log(T)) / m * S.mean() + 2 * delta ** 2 * (B.mean() if delta > 0 else 0)
                rows.append({"detector": kind, "delta": delta, "m": m, "mean_loss": L.mean(), "mean_segments": S.mean(),
                             "mean_bias_batches": B.mean() if delta > 0 else 0.0, "bound": bound, "ratio_bound_to_loss": bound / L.mean(),
                             "holds": bool(L.mean() <= bound)})
                print(rows[-1], flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(ROOT / "results" / "loss_bound_check.csv", index=False)


if __name__ == "__main__":
    main()
