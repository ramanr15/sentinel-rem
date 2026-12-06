"""Paper figure: injected sessions aligned on the hidden change, plus the no-drift control.

(a) product probes, static vs SENTINEL, sessions aligned on tau
(b) Bell pairs, same
(c) control session without injection: largest detector statistic per batch and threshold

    python scripts/make_aligned_figure.py --runs runs/garnet_s1 runs/garnet_s2 runs/garnet_s3 \
        --null runs/garnet_s4 --out paper/figs/fig_sessions_aligned.pdf
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

LS = ["-", "--", ":", "-.", (0, (1, 3))]
MK = ["o", "s", "^", "D", "v"]


def tau_of(run: Path) -> int:
    d = json.loads((run / "injection_sealed.json").read_text())
    return int(d.get("change_batch", d.get("tau")))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--null", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--labels", nargs="*", default=None)
    a = ap.parse_args()

    plt.rcParams.update({"font.size": 8, "axes.titlesize": 8, "legend.fontsize": 6.5})
    fig, ax = plt.subplots(1, 3, figsize=(7.16, 2.2), constrained_layout=True)

    for j, kind in enumerate(("product", "bell")):
        for i, r in enumerate(a.runs):
            run = Path(r)
            tau = tau_of(run)
            pb = pd.read_csv(run / "analysis" / f"per_batch_{kind}.csv", index_col=0)
            x = pb.index.values - tau
            lab = f"S{i + 1}"
            ax[j].plot(x, pb["static"], color="#c0392b", ls=LS[i], marker=MK[i], ms=2.5, lw=1,
                       label=None)
            ax[j].plot(x, pb["sentinel"], color="#1f4e9c", ls=LS[i], marker=MK[i], ms=2.5, lw=1,
                       label=None)
        ax[j].axvline(-0.5, color="k", lw=0.6, ls=":")
        ax[j].set_xlabel("batch $-$ change batch")
        ax[j].set_ylabel("mean |error|")
        ax[j].set_title("(a) Product probes" if j == 0 else "(b) Bell pairs", loc="left")
    from matplotlib.lines import Line2D
    h = [Line2D([], [], color="#c0392b", lw=1.2, label="static"),
         Line2D([], [], color="#1f4e9c", lw=1.2, label="SENTINEL")]
    h += [Line2D([], [], color="0.3", ls=LS[i], marker=MK[i], ms=2.5, lw=1, label=a.labels[i] if a.labels else f"S{i + 1}")
          for i in range(len(a.runs))]
    for j in range(2):
        lo, hi = ax[j].get_ylim()
        ax[j].set_ylim(lo, hi + 0.6 * (hi - lo))
    ax[0].legend(handles=h, ncol=3, frameon=False, loc="upper left")

    det = pd.read_csv(Path(a.null) / "analysis" / "detector.csv")
    det = det[det.policy == "sentinel"]
    ax[2].plot(det.t, det.max_logR, color="#1f4e9c", marker="o", ms=2.5, lw=1, label="S4 max $\\log R$")
    for i, r in enumerate(a.runs):
        run = Path(r)
        tau = tau_of(run)
        d = pd.read_csv(run / "analysis" / "detector.csv")
        d = d[(d.policy == "sentinel") & (d.t < tau)]
        ax[2].plot(d.t, d.max_logR, color="0.55", ls=LS[i], lw=0.8,
                   label="injected, pre-change" if i == 0 else None)
    ax[2].axhline(det.log_threshold.iloc[0], color="#c0392b", lw=1, ls="--", label="threshold")
    ax[2].set_ylim(0, det.log_threshold.iloc[0] + 1.5)
    ax[2].set_xlabel("batch")
    ax[2].set_ylabel("$\\log R$")
    ax[2].set_title("(c) No-drift control", loc="left")
    ax[2].legend(frameon=False, loc="upper right", bbox_to_anchor=(1, 0.84))

    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
