"""Detection power of the certified detector against change size, shots and spatial extent (review request).

The production ExactChangeDetector, one per split channel, with the threshold of a six-qubit
block (C = 24 split channels, alpha_run = 0.024). A change of P(0|1) by delta starts at batch 7
of 13 (6 before, 7 after; calibration block of 2m shots; base rate 0.03). A qubit is prepared in
|1> in two of the four sentinel circuits, so a change on one qubit reaches 2 split channels, on
three qubits 6, and on the whole block 12. Channels are independent given the rates, so the
block alarms when any affected channel does; unaffected channels only add false alarms, which
the threshold already accounts for.

Reported for delta in {0.01, 0.02, 0.04, 0.06, 0.08}, m in {200, 400, 800, 1600} shots per split
channel and batch, and 1, 2, 6 or 12 affected channels: the probability of an alarm within
L = 0..6 batches after the change, with Wilson 95% intervals, the probability of an alarm
before it, and the sentinel shots per batch (4 m for the four-circuit construction).

    python scripts/detection_power.py
Output: results/detection_power/{power.csv, fig_power.pdf}
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.monitor import ExactChangeDetector  # noqa: E402

P0, CHANGE, T, SIMS, KMAX = 0.03, 7, 13, 400, 12
DELTAS, SHOTS, EXTENT = (0.01, 0.02, 0.04, 0.06, 0.08), (200, 400, 800, 1600), (1, 2, 6, 12)


def loc(k, m):
    x = np.zeros((1, 2, 2))
    x[0, 1, 0], x[0, 1, 1], x[0, 0, 0] = k, m - k, 1
    return x


def first_alarm(rng, delta, m):
    d = ExactChangeDetector(n=1, alpha_run=0.024, reset_mode="fresh", channels=24)
    d.seed(loc(rng.binomial(2 * m, P0), 2 * m))
    for t in range(1, T + 1):
        p = P0 + (delta if t >= CHANGE else 0.0)
        if d.update(loc(rng.binomial(m, p), m))["alarm"]:
            return t
    return np.inf


def wilson(k, n, z=1.96):
    if n == 0:
        return np.nan, np.nan
    ph = k / n
    c = (ph + z * z / (2 * n)) / (1 + z * z / n)
    h = z * np.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


def main():
    rng = np.random.default_rng(17)
    rows = []
    for delta in DELTAS:
        for m in SHOTS:
            fa = np.array([[first_alarm(rng, delta, m) for _ in range(KMAX)] for _ in range(SIMS)])
            for k in EXTENT:
                first = fa[:, :k].min(axis=1)
                early = int((first < CHANGE).sum())
                for L in range(7):
                    hit = int(((first >= CHANGE) & (first <= CHANGE + L)).sum())
                    lo, hi = wilson(hit, SIMS)
                    rows.append({"delta": delta, "shots": m, "channels": k, "within": L, "detect": hit / SIMS,
                                 "lo": lo, "hi": hi, "early": early / SIMS, "sentinel_shots_per_batch": 4 * m})
            print(delta, m, flush=True)
    r = pd.DataFrame(rows)
    out = ROOT / "results" / "detection_power"
    out.mkdir(parents=True, exist_ok=True)
    r.to_csv(out / "power.csv", index=False)
    plot(r, out / "fig_power.pdf")
    print(r[r.within == 6].pivot_table(index=["channels", "delta"], columns="shots", values="detect").round(2))


def plot(r, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 7, "axes.spines.top": False, "axes.spines.right": False})
    cols = {200: "#1b4f72", 400: "#2e86c1", 800: "#e67e22", 1600: "#a04000"}
    titles = {2: "One qubit (2 channels)", 6: "Three qubits (6 channels)", 12: "Whole block (12 channels)"}
    fig, ax = plt.subplots(1, 3, figsize=(7.0, 2.2), sharey=True)
    for a, k in zip(ax, (2, 6, 12)):
        g = r[(r.channels == k) & (r.within == 6)]
        for m in SHOTS:
            h = g[g.shots == m].sort_values("delta")
            a.fill_between(h.delta, h.lo, h.hi, color=cols[m], alpha=0.18, lw=0)
            a.plot(h.delta, h.detect, "o-", color=cols[m], ms=3, lw=1.2, label=f"{m} shots")
        a.set_title(titles[k], fontsize=7.5)
        a.set_xlabel(r"Change in $P(0\,|\,1)$")
        a.set_xticks(DELTAS)
        a.set_ylim(-0.03, 1.03)
    ax[0].set_ylabel("Detected within 7 batches")
    ax[0].legend(frameon=False, fontsize=6.5, loc="upper left")
    fig.tight_layout()
    fig.savefig(path)


if __name__ == "__main__":
    main()
