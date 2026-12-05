"""Publication figures (IEEE single-column width 3.5 in, double 7.16 in)."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

STYLE = {
    "unmitigated": ("#8c8c8c", "Unmitigated", ":"),
    "static": ("#d1495b", "Static (full budget)", "-"),
    "periodic4": ("#edae49", "Periodic recal.", "-"),
    "window3": ("#66a182", "Sliding window", "-"),
    "forget0.8": ("#7b6d8d", "Fixed forgetting", "-"),
    "trex": ("#a05195", "TREX (twirled, static)", "--"),
    "sentinel_noreset": ("#2e86ab", "Sentinel (no detector)", "--"),
    "sentinel_pair": ("#4d908e", "Sentinel (pair model)", "-."),
    "sentinel_local": ("#4d908e", "Sentinel (local model)", "-."),
    "sentinel": ("#00296b", "Sentinel (proposed)", "-"),
    "oracle": ("#000000", "Oracle", (0, (1, 1))),
}


def _setup():
    plt.rcParams.update({"font.size": 8, "axes.titlesize": 8, "legend.fontsize": 6.5,
                         "font.family": "serif", "axes.spines.top": False,
                         "axes.spines.right": False, "savefig.dpi": 300})


def error_timeline(per_batch, change_batch, path, title="", ylabel="Mean |error|"):
    _setup()
    fig, ax = plt.subplots(figsize=(3.5, 3.0))
    for pol in per_batch.columns:
        c, lab, ls = STYLE.get(pol, ("#333333", pol, "-"))
        ax.plot(per_batch.index, per_batch[pol], color=c, ls=ls, lw=1.4 if pol == "sentinel" else 1.0,
                label=lab, marker="o" if pol == "sentinel" else None, ms=2.5)
    if change_batch is not None:
        ax.axvline(change_batch - 0.5, color="k", lw=0.8, ls="--")
        ax.annotate("drift on", (change_batch - 0.5, 1.0), xycoords=("data", "axes fraction"),
                    xytext=(3, -2), textcoords="offset points", fontsize=6.5, va="top")
    ax.set_xlabel("Batch")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.legend(ncol=2, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.22))
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def detector_trace(det, change_batch, path):
    _setup()
    d = det[det.policy == "sentinel"]
    fig, ax = plt.subplots(figsize=(3.5, 2.2))
    ax.plot(d.t, d.max_logR, color="#00296b", marker="o", ms=2.5, lw=1.0, label="max log SR statistic")
    if len(d):
        ax.axhline(d.log_threshold.iloc[0], color="#d1495b", lw=0.9, ls="--", label="threshold log(2n/α)")
    for t in d.t[d.alarm.astype(bool)]:
        ax.axvline(t, color="#edae49", lw=1.2)
    if change_batch is not None:
        ax.axvline(change_batch - 0.5, color="k", lw=0.8, ls="--")
    ax.set_xlabel("Batch")
    ax.set_ylabel("log R")
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.25), ncol=2)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def scenario_bars(summary, path, metric="mean", ylabel="Error(baseline) − Error(sentinel)"):
    _setup()
    scen = list(dict.fromkeys(summary.scenario))
    bases = [b for b in STYLE if b in set(summary.baseline)]
    fig, ax = plt.subplots(figsize=(7.16, 2.4))
    w = 0.8 / max(1, len(bases))
    for k, b in enumerate(bases):
        s = summary[summary.baseline == b].set_index("scenario").reindex(scen)
        x = np.arange(len(scen)) + (k - len(bases) / 2 + 0.5) * w
        ax.bar(x, s[metric], w, color=STYLE[b][0], label=STYLE[b][1])
        ax.errorbar(x, s[metric], yerr=[s[metric] - s.ci_lo, s.ci_hi - s[metric]], fmt="none",
                    ecolor="k", lw=0.7, capsize=1.5)
    ax.axhline(0, color="k", lw=0.6)
    ax.set_xticks(np.arange(len(scen)))
    ax.set_xticklabels(scen)
    ax.set_ylabel(ylabel)
    ax.legend(ncol=4, frameon=False, fontsize=6.5, loc="upper center", bbox_to_anchor=(0.5, -0.15))
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def coverage_plot(cov, path, nominal=0.95):
    _setup()
    fig, ax = plt.subplots(figsize=(3.5, 2.2))
    pols = [p for p in STYLE if p in cov.index and p != "oracle"]
    ax.bar(range(len(pols)), cov.loc[pols], color=[STYLE[p][0] for p in pols])
    ax.axhline(nominal, color="k", ls="--", lw=0.8)
    ax.set_xticks(range(len(pols)))
    ax.set_xticklabels([STYLE[p][1] for p in pols], rotation=35, ha="right")
    ax.set_ylabel("Interval coverage")
    ax.set_ylim(0, 1.02)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
