"""Expected batch e-value of the plug-in detector under the null when the reference rate is
estimated, Eq. (inflation): mean and median over the sampling of the reference, against the
number of reference shots, for several true rates. m_t = 400 shots per batch.

    python scripts/fig_inflation.py
"""
import numpy as np, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
from scipy import stats
S = np.array([0.4, 0.6, 1.6, 2.2, 3.0]); m = 400
def factor(p0, phat):
    # exact E[E_t | phat] with clipping handled by summing over k
    k = np.arange(m + 1); pk = stats.binom.pmf(k, m, p0); out = 0.0
    for s in S:
        p1 = np.clip(s * phat, 1e-4, 0.5); p = np.clip(phat, 1e-4, 0.5)
        out += np.sum(pk * np.exp(k * (np.log(p1) - np.log(p)) + (m - k) * (np.log1p(-p1) - np.log1p(-p))))
    return out / len(S)
Ms = np.array([200, 400, 800, 1600, 3200, 6400])
plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False})
fig, ax = plt.subplots(figsize=(3.4, 2.3))
cols = {0.013: "#2a6fdb", 0.03: "#d9822b"}
rows = []
for p0, c in cols.items():
    mean, med = [], []
    for M in Ms:
        K = np.arange(M + 1); w = stats.binom.pmf(K, M, p0)
        keep = w > 1e-12; K, w = K[keep], w[keep] / w[keep].sum()
        f = np.array([factor(p0, (k + 0.5) / (M + 1)) for k in K])
        mean.append((w * f).sum()); o = np.argsort(f); med.append(f[o][np.searchsorted(np.cumsum(w[o]), 0.5)])
        rows.append((p0, M, mean[-1], med[-1]))
    ax.plot(Ms, mean, "o-", color=c, ms=3, lw=1.2, label=f"$p_0={p0}$, mean")
    ax.plot(Ms, med, "s--", color=c, ms=2.5, lw=1.0, label=f"$p_0={p0}$, median")
ax.axhline(1, color="#999999", lw=0.8)
ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlabel("reference shots per channel"); ax.set_ylabel("expected batch e-value under no change")
ax.legend(frameon=False, fontsize=5.5, ncol=2); fig.tight_layout(); fig.savefig("paper/figs/inflation.pdf")
for r in rows: print(r)
