"""Detection power against false-alarm probability, certified vs plug-in detector (review request).

Both production detectors on a whole six-qubit block, as on the hardware: base rates
P(1|0) = 0.015 and P(0|1) = 0.03, a calibration block of two batches, then 13 batches.
  * certified (plug-in-free, split channels): 24 channels of m shots per batch;
  * plug-in Shiryaev-Roberts (pooled channels): 12 channels of 2m shots per batch.
Thresholds are swept: alpha_run in {0.0024, 0.024, 0.1, 0.3} for the certified detector (only
0.024 is the operating point; others are shown for the trade-off, and every value keeps its
own proven bound) and alpha in {0.0002, 0.002, 0.02, 0.1} for the plug-in (0.002 is the
operating point; no value has a proof).
False alarm: probability of any alarm in a session with no change. Power: probability of an
alarm within 7 batches of a change of P(0|1) by delta on one qubit at batch 7, with no alarm
before it.

    python scripts/detector_tradeoff.py
Output: results/detector_tradeoff/{tradeoff.csv, fig_tradeoff.pdf}
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from sentinel_rem.monitor import ExactChangeDetector, SRDetector  # noqa: E402

P10, P01, CHANGE, T, SIMS = 0.015, 0.03, 7, 13, 400
CERT_A, PLUG_A = (0.0024, 0.024, 0.1, 0.3), (0.0002, 0.002, 0.02, 0.1)


def counts(rng, nq, m, delta_qubits=(), delta=0.0):
    x = np.zeros((nq, 2, 2))
    e1 = np.full(nq, P01)
    e1[list(delta_qubits)] += delta
    k0 = rng.binomial(m, P10, nq)
    k1 = rng.binomial(m, e1)
    x[:, 0, 0], x[:, 0, 1], x[:, 1, 0], x[:, 1, 1] = m - k0, k0, k1, m - k1
    return x


def run(kind, a, m, delta, rng):
    if kind == "certified":          # 12 pseudo-qubits x 2 rows = 24 split channels of m shots
        d = ExactChangeDetector(n=12, alpha_run=a, reset_mode="fresh", channels=24)
        nq, mm, changed = 12, m, (0, 1)         # one qubit's P(0|1) appears in two split channels
    else:                             # 6 qubits x 2 rows = 12 pooled channels of 2m shots
        d = SRDetector(n=6, alpha=a, reset_mode="fresh")
        nq, mm, changed = 6, 2 * m, (0,)
    d.seed(counts(rng, nq, 2 * mm))
    for t in range(1, T + 1):
        on = delta > 0 and t >= CHANGE
        if d.update(counts(rng, nq, mm, changed if on else (), delta))["alarm"]:
            return t
    return np.inf


def main():
    rng = np.random.default_rng(23)
    rows = []
    for kind, alphas in (("certified", CERT_A), ("plug-in", PLUG_A)):
        for a in alphas:
            for m in (200, 400):
                fa = np.mean([run(kind, a, m, 0.0, rng) < np.inf for _ in range(SIMS)])
                for delta in (0.02, 0.04, 0.08):
                    t = np.array([run(kind, a, m, delta, rng) for _ in range(SIMS)])
                    rows.append({"detector": kind, "alpha": a, "shots": m, "delta": delta, "false_alarm": fa,
                                 "power7": float(((t >= CHANGE) & (t <= CHANGE + 6)).mean()),
                                 "mean_delay": float(np.mean(t[(t >= CHANGE) & (t < np.inf)] - CHANGE))
                                 if ((t >= CHANGE) & (t < np.inf)).any() else np.nan})
                print(kind, a, m, round(fa, 3), flush=True)
    r = pd.DataFrame(rows)
    out = ROOT / "results" / "detector_tradeoff"
    out.mkdir(parents=True, exist_ok=True)
    r.to_csv(out / "tradeoff.csv", index=False)
    plot(r, out / "fig_tradeoff.pdf")
    print(r.round(3).to_string())


def plot(r, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 7, "axes.spines.top": False, "axes.spines.right": False})
    col = {"certified": "#1b4f72", "plug-in": "#e67e22"}
    fig, ax = plt.subplots(1, 3, figsize=(7.0, 2.3), sharey=True)
    for a_, delta in zip(ax, (0.02, 0.04, 0.08)):
        for det in ("certified", "plug-in"):
            for m, ls in ((200, "-"), (400, "--")):
                g = r[(r.detector == det) & (r.shots == m) & (r.delta == delta)].sort_values("false_alarm")
                a_.plot(g.false_alarm.clip(lower=1e-3), g.power7, ls, marker="o", ms=3, lw=1.1, color=col[det],
                        label=f"{det}, {m} shots")
                op = g[g.alpha == (0.024 if det == "certified" else 0.002)]
                a_.plot(op.false_alarm.clip(lower=1e-3), op.power7, marker="*", ms=8, color=col[det], ls="none")
        a_.set_xscale("log")
        a_.set_xlim(8e-4, 1.0)
        a_.axvline(0.024, color="0.6", lw=0.6, ls=":")
        a_.set_title(rf"Change of {delta} on one qubit", fontsize=7.5)
        a_.set_xlabel("False-alarm probability per session")
    ax[0].set_ylabel("Detected within 7 batches")
    ax[0].legend(frameon=False, fontsize=6, loc="upper left")
    fig.tight_layout()
    fig.savefig(path)


if __name__ == "__main__":
    main()
