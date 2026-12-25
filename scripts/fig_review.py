"""Figures added or redrawn after the external review: one session over time, detection probability
against change size, and the per-session errors. Text is at least 8 pt at the printed width.

    python scripts/fig_review.py OUTDIR
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
import review_replays as rr  # noqa: E402
from sentinel_rem.acquisition import load_records  # noqa: E402
from sentinel_rem.evaluate import evaluate_session  # noqa: E402

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.size": 8.5, "axes.labelsize": 8.5, "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 8,
                     "axes.spines.top": False, "axes.spines.right": False, "pdf.fonttype": 42, "font.family": "DejaVu Sans"})
BLUE, RED, GREY, GREEN = "#1f5fa8", "#c8502b", "#767676", "#2c7a4b"


def session(run="garnet_e1_s10"):
    d, recs = load_records(ROOT / "runs" / run); tau = rr.tau_of(run)
    df, det = evaluate_session(d, recs, cfg=rr.cfg("unmitigated", "static", rr.CERT, rr.POOL), R=2, seed=0)
    e = df[df.kind == "product"].groupby(["policy", "t"]).abs_err.mean().unstack(0)
    S = d["sentinels"]; r = []
    for x in recs:
        k = m = 0
        for i, s in enumerate(S):
            for b, v in x["counts"][f"sent:{i}"].items():
                for q in range(d["n"]):
                    if s[q]:
                        m += v; k += v * (b[-1 - q] == "0")
        r.append((x["t"], k / m, np.sqrt(k / m * (1 - k / m) / m)))
    r = np.array(r); fig, ax = plt.subplots(3, 1, figsize=(6.0, 5.0), sharex=True, height_ratios=[1, 1.25, 1.15])
    ax[0].errorbar(r[:, 0], r[:, 1], 1.96 * r[:, 2], fmt="o-", ms=4, lw=1.4, color=BLUE); ax[0].set_ylabel("Mean $P(0|1)$\nfrom sentinels"); ax[0].set_ylim(0)
    for p, l, c, mk, h in ((rr.CERT, "one channel per circuit", BLUE, "o", np.log(1000)), (rr.POOL, "pooled channels", RED, "s", np.log(500))):
        x = det[det.policy == p]; ax[1].plot(x.t, x.max_logR.where(np.isfinite(x.max_logR)), mk + "-", ms=4, lw=1.4, color=c, label=l); ax[1].axhline(h, color=c, ls=":", lw=1)
        a = x[x.alarm == True]; ax[1].plot(a.t, a.max_logR, "*", ms=13, color=c, mec="k", mew=.5, zorder=5)  # noqa: E712
        print(run, l, "alarm", a.t.tolist(), a.max_logR.round(1).tolist())
    ax[1].set_yscale("symlog", linthresh=10); ax[1].set_yticks([0, 5, 10, 100]); ax[1].set_yticklabels(["0", "5", "10", "100"]); ax[1].set_ylabel("Largest log\nstatistic")
    ax[1].legend(frameon=False, loc="upper left")
    for p, l, c, mk in (("unmitigated", "unmitigated", GREY, "^"), ("static", "static calibration", RED, "s"), (rr.CERT, "certified controller", BLUE, "o")):
        ax[2].plot(e.index, e[p], mk + "-", ms=4, lw=1.4, color=c, label=l)
    ax[2].set_ylabel("Mean |error|,\nproduct probes"); ax[2].set_xlabel("Batch (0 = initial calibration)"); ax[2].set_ylim(0, e.values[np.isfinite(e.values)].max() * 1.45); ax[2].legend(frameon=False, ncol=3, loc="upper left")
    for i, a in enumerate(ax):
        a.axvspan(tau - .5, 12.5, color="#f0e6d8", zorder=0); a.set_xlim(-.4, 12.5); a.set_xticks(range(13)); a.text(1.01, .93, "abc"[i], transform=a.transAxes, weight="bold")
    ax[0].text(tau - .4, ax[0].get_ylim()[1] * .97, "delay on", va="top", fontsize=8)
    fig.tight_layout(h_pad=.5); fig.savefig(OUT / "session.pdf"); plt.close(fig)


def power():
    c = pd.read_csv(ROOT / "results/pooled_design/curve.csv"); fig, ax = plt.subplots(1, 2, figsize=(6.2, 2.75), sharey=True)
    for a, n in zip(ax, (6, 54)):
        for k, l, col, st in (("split", "certified, one channel per circuit", BLUE, "o-"), ("pooled", "certified, pooled", BLUE, "o--"),
                              ("scaled", "CUSUM, one channel per circuit", RED, "s-"), ("scaled_p", "CUSUM, pooled", RED, "s--")):
            g = c[(c.n == n) & (c.rule == k)]; a.plot(g.delta, g.detect, st, ms=3.5, lw=1.4, color=col, mfc=col if st[-2:] != "--" else "white", label=l)
        a.set_title(f"{n} qubits", fontsize=8.5); a.set_xlabel("Rise of $P(0|1)$ on one qubit"); a.set_ylim(0, 1.03); a.grid(alpha=.25, lw=.5)
    ax[0].set_ylabel("Detected within 7 batches"); h, l = ax[0].get_legend_handles_labels()
    fig.legend(h, l, ncol=2, frameon=False, loc="lower center"); fig.tight_layout(rect=(0, .16, 1, 1)); fig.savefig(OUT / "power_curve.pdf"); plt.close(fig)


def sessions():
    s = pd.read_csv(ROOT / "results/review/sessions.csv").pivot(index="run", columns="policy", values="batch").loc[rr.CONF]
    fig, ax = plt.subplots(figsize=(6.2, 2.6)); x = np.arange(16) + (np.arange(16) > 7) * .8
    ax.vlines(x, s[rr.CERT], s.static, color="#b9b9b9", lw=1.5, zorder=1)
    ax.plot(x, s.unmitigated, "_", ms=11, mew=1.6, color=GREY, label="unmitigated"); ax.plot(x, s.static, "s", ms=5, mfc="white", mec=RED, mew=1.4, label="static calibration"); ax.plot(x, s[rr.CERT], "o", ms=5, color=BLUE, label="certified controller")
    ax.set_xticks(x, [r.split("_")[-1] for r in s.index]); ax.set_ylim(0, .165); ax.set_ylabel("Mean |error| after the change"); ax.legend(frameon=False, ncol=3, loc="upper center")
    ax.text(x[:8].mean(), .006, "IQM Garnet", ha="center"); ax.text(x[8:].mean(), .006, "IQM Emerald", ha="center"); fig.tight_layout(); fig.savefig(OUT / "prospective.pdf"); plt.close(fig)


def sim16():
    c = pd.read_csv(ROOT / "results/sim_full/session_metrics.csv"); c = c[(c.n == 16) & c.kind.isna()]; b = ["static", "trex", "periodic4", "forget0.8", "window3"]
    lab = {"static": "no drift", "ou": "random wander", "telegraph": "two-level switching", "step": "mild step", "step_xt": "step with crosstalk", "step_strong": "strong step"}
    nm = {"static": "static", "trex": "TREX", "periodic4": "periodic", "forget0.8": "forgetting", "window3": "window"}
    fig, ax = plt.subplots(2, 3, figsize=(6.4, 3.7), sharey=True); rng = np.random.default_rng(0); col = "err_post"
    for a, (k, l) in zip(ax.flat, lab.items()):
        p = c[c.scenario == k].pivot(index="seed", columns="policy", values=col)
        for i, q in enumerate(b):
            if q not in p:
                continue
            d = 1e3 * (p[q] - p.sentinel).values; bs = rng.choice(d, (4000, len(d))).mean(1); lo, hi = np.quantile(bs, [.025, .975]); a.errorbar(d.mean(), i, xerr=[[d.mean() - lo], [hi - d.mean()]], fmt="o", color=BLUE, ms=4)
        a.axvline(0, color=GREY, lw=.8); a.set_title(l, fontsize=8.5); a.set_yticks(range(len(b)), [nm[q] for q in b])
    fig.supxlabel("Error of the baseline minus error of the plug-in controller ($10^{-3}$)", fontsize=8.5); fig.tight_layout(); fig.savefig(OUT / "fig_sim_16q.pdf"); plt.close(fig)


def deeper():
    p = pd.read_csv(ROOT / "results/e7/per_session.csv"); w = ["product", "bell", "ghz"] + [x for x in p.workload.unique() if x.startswith("mirror")]
    nm = ["product\nprobes", "Bell\npairs", "GHZ", "mirror,\ndepth 2", "mirror,\ndepth 4"]; x = np.arange(len(w)); g = p.groupby("workload")
    fig, ax = plt.subplots(1, 2, figsize=(6.4, 2.7), width_ratios=[1.15, 1]); cc = [c for c in p.columns if c.startswith("cov")]
    for i, (k, l, c, mk) in enumerate((("unmitigated", "unmitigated", GREY, "^"), ("static", "static", RED, "s"), ("sentinel", "plug-in controller", BLUE, "o"))):
        for j, q in enumerate(w):
            v = p[p.workload == q]["err_" + k]; ax[0].plot([j + .22 * (i - 1)] * len(v), v, mk, ms=3, color=c, alpha=.45); ax[0].plot(j + .22 * (i - 1), v.mean(), mk, ms=6.5, color=c, label=l if j == 0 else None)
    ax[0].set_ylabel("Mean |error|"); ax[0].legend(frameon=False, loc="upper left"); ax[0].set_ylim(0)
    ax[1].plot(x, [0.93, 0.94, 0.83, 0.33, 0.18], "o-", color=BLUE, ms=5); ax[1].axhline(.95, color=GREY, ls="--", lw=1); ax[1].set_ylim(0, 1.03); ax[1].set_ylabel("Coverage of 95% intervals")
    for a, t in zip(ax, "ab"):
        a.set_xticks(x, nm, fontsize=8); a.set_title(f"({t})", loc="left", fontsize=8.5)
    print(p.groupby("workload")[cc].mean().round(3).to_string()); fig.tight_layout(); fig.savefig(OUT / "e7.pdf"); plt.close(fig)


def inflation():
    from scipy import stats
    S = (0.4, 0.6, 1.6, 2.2, 3.0); m = 400; k = np.arange(m + 1); fig, ax = plt.subplots(figsize=(5.2, 3.0)); Ms = np.array([200, 400, 800, 1600, 3200, 6400])

    def factor(p0, ph):
        pk = stats.binom.pmf(k, m, p0); p = np.clip(ph, 1e-4, .5); o = 0
        for s in S:
            q = np.clip(s * ph, 1e-4, .5); o += np.sum(pk * np.exp(k * (np.log(q) - np.log(p)) + (m - k) * (np.log1p(-q) - np.log1p(-p))))
        return o / len(S)
    for p0, c in ((0.013, BLUE), (0.03, RED)):
        mean, med = [], []
        for M in Ms:
            K = np.arange(M + 1); w = stats.binom.pmf(K, M, p0); keep = w > 1e-12; K, w = K[keep], w[keep] / w[keep].sum()
            f = np.array([factor(p0, (x + .5) / (M + 1)) for x in K]); mean.append((w * f).sum()); o = np.argsort(f); med.append(f[o][np.searchsorted(np.cumsum(w[o]), .5)])
        ax.plot(Ms, mean, "o-", color=c, ms=4, lw=1.4, label=f"rate {p0}, mean"); ax.plot(Ms, med, "s--", color=c, ms=3.5, lw=1.2, label=f"rate {p0}, median")
    ax.axhline(1, color=GREY, lw=.8); ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xticks(Ms, [str(x) for x in Ms]); ax.minorticks_off(); ax.set_xlabel("Reference shots per channel"); ax.set_ylabel("Expected e-value, no change")
    ax.legend(frameon=False); fig.tight_layout(); fig.savefig(OUT / "inflation.pdf"); plt.close(fig)


for f in (session, power, sessions, sim16, deeper, inflation):
    f()
