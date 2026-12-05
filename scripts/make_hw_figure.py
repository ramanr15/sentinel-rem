"""Paper Fig. (hardware): four panels from one analysed session.

(a) readout error rates seen by the sentinels per batch (e0, e1 averaged over qubits)
(b) mean |error| of mitigated product-probe observables per batch, by policy
(c) detector statistic (max log Shiryaev-Roberts) and threshold
(d) post-change interval coverage by policy (product and Bell workloads)

    python scripts/make_hw_figure.py --run runs/garnet_s1 --out runs/garnet_s1/analysis/fig_hardware.pdf
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.model import stats_from_counts  # noqa: E402
from sentinel_rem.plots import STYLE  # noqa: E402

ORDER = ["unmitigated", "static", "periodic4", "forget0.8", "window3", "sentinel"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    run = Path(a.run)
    design, recs = load_records(run)
    tau = json.loads((run / "injection_sealed.json").read_text())["change_batch"]
    S = np.array(design["sentinels"])
    pairs = [tuple(p) for p in design["pairs"]]
    e0, e1, ts = [], [], []
    for r in recs[1:]:
        st = stats_from_counts({k: r["counts"][f"sent:{k}"] for k in range(len(S))}, S, pairs, design["n"]).local
        e0.append((st[:, 0, 1] / st[:, 0].sum(-1)).mean())
        e1.append((st[:, 1, 0] / st[:, 1].sum(-1)).mean())
        ts.append(r["t"])
    an = run / "analysis"
    pb = pd.read_csv(an / "per_batch_product.csv", index_col=0)
    det = pd.read_csv(an / "detector.csv")
    obs = pd.read_csv(an / "observables.csv")

    plt.rcParams.update({"font.size": 7.5, "font.family": "serif", "axes.spines.top": False,
                         "axes.spines.right": False, "legend.fontsize": 6.2, "savefig.dpi": 300})
    fig, ax = plt.subplots(2, 2, figsize=(7.16, 5.0))
    A, B, C, D = ax[0, 0], ax[0, 1], ax[1, 0], ax[1, 1]
    for x in (A, B, C):
        x.axvspan(tau - 0.5, max(ts) + 0.5, color="#f2e6d9", lw=0, zorder=0)
        x.set_xlim(0.5, max(ts) + 0.5)
        x.set_xlabel("Batch")
    A.plot(ts, e1, "o-", color="#d1495b", ms=3, label=r"$e_1=P(0\,|\,1)$")
    A.plot(ts, e0, "s-", color="#2e86ab", ms=3, label=r"$e_0=P(1\,|\,0)$")
    A.set_ylabel("Error rate (qubit mean)")
    A.set_title("(a) Readout channel seen by the sentinels", loc="left")
    A.legend(frameon=False, loc="upper left")
    A.annotate("hidden change", (tau - 0.5, 0.5), xycoords=("data", "axes fraction"), xytext=(4, 0),
               textcoords="offset points", fontsize=6.5, rotation=90, va="center")

    for pol in ORDER:
        if pol in pb:
            c, lab, ls = STYLE.get(pol, ("#333", pol, "-"))
            B.plot(pb.index, pb[pol], color=c, ls=ls, lw=1.6 if pol == "sentinel" else 1.0,
                   marker="o" if pol == "sentinel" else None, ms=3, label=lab)
    B.set_ylabel("Mean |error|, product probes")
    B.legend(frameon=False, ncol=1, loc="upper left", fontsize=5.8, handlelength=1.8,
             labelspacing=0.25, borderaxespad=0.2)
    B.set_title("(b) Mitigated-observable error", loc="left")

    d = det[det.policy == "sentinel"].sort_values("t")
    C.plot(d.t, d.max_logR, "o-", color="#00296b", ms=3, label="max log SR statistic")
    C.axhline(d.log_threshold.iloc[0], color="#d1495b", ls="--", lw=0.9, label=r"threshold $\log(2n/\alpha)$")
    for t in d.t[d.alarm.astype(bool)]:
        C.axvline(t, color="#edae49", lw=1.5)
        C.text(t + 0.2, 30, "alarm", fontsize=6.5, color="#b07d1a")
    C.set_yscale("symlog", linthresh=10)
    C.set_ylabel(r"$\log R_t$ (symlog)")
    C.set_title("(c) Drift detector", loc="left")
    C.legend(frameon=False, loc="upper left")

    post = obs[obs.t >= tau]
    pols = [p for p in ORDER if p in set(post.policy)]
    x = np.arange(len(pols))
    cp = [post[(post.policy == p) & (post.kind == "product")].covered.mean() for p in pols]
    cb = [post[(post.policy == p) & (post.kind == "bell")].covered.mean() for p in pols]
    D.bar(x - 0.2, cp, 0.4, color=[STYLE[p][0] for p in pols])
    D.bar(x + 0.2, cb, 0.4, color=[STYLE[p][0] for p in pols], alpha=0.45, hatch="///")
    from matplotlib.patches import Patch
    hd = [Patch(facecolor="#777777", label="product probes"),
          Patch(facecolor="#bbbbbb", hatch="///", label="Bell pairs")]
    D.axhline(0.95, color="k", ls="--", lw=0.8)
    D.set_xticks(x)
    D.set_xticklabels([STYLE[p][1].replace(" (full budget)", "").replace(" (proposed)", "") for p in pols],
                      rotation=30, ha="right")
    D.set_ylim(0, 1.02)
    D.set_ylabel("95% interval coverage after change")
    D.legend(handles=hd, frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2)
    D.set_title("(d) Uncertainty calibration", loc="left", pad=14)
    fig.tight_layout()
    fig.savefig(a.out)
    fig.savefig(str(a.out).replace(".pdf", ".png"), dpi=200)
    print("saved", a.out)


if __name__ == "__main__":
    main()
