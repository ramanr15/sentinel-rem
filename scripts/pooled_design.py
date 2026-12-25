"""Pooled against split certified channels, and a conventional threshold carried across sizes (post hoc).

Four alarm rules on the same simulated sentinel counts, vectorised over sessions:
  split    certified, one channel per (sentinel circuit, qubit): C = 4n, threshold log(4n/0.024)
  pooled   certified, the two circuits that prepare a qubit alike added up: threshold log(2n/0.024),
           valid under Proposition 2' because the mix of circuits is the same in every batch
  cusum    plug-in CUSUM of scripts/method_comparison.py on split channels, threshold h6 tuned at six
           qubits, rate 0.03, 200 shots (2.4% of change-free 24-batch sessions alarm)
  scaled   the same with h6 + log(C/24): no tuning, only the channel count
  cusum_p, scaled_p   the same two on pooled channels, with their own six-qubit tuning
  retuned  CUSUM re-tuned on change-free sessions at the device's own rates
The bank estimator is that of method_comparison.run_alarm (split channels) in every case, so only the
alarm rule differs; "bank" is the same estimator never restarted.

    python scripts/pooled_design.py device [--garnet FILE --emerald FILE]   (whole devices, measured rates)
    python scripts/pooled_design.py chart | curve | long | crosstalk | check
Output: results/pooled_design/*.csv
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import betaln, gammaln, logsumexp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
OUT = ROOT / "results" / "pooled_design"
ALPHA, P0, D = 0.024, 0.03, 0.04
LAMS = np.array([1.0, 0.9, 0.7, 0.4])[:, None]
LG = gammaln(np.arange(400000) + 0.5)
LF = gammaln(np.arange(400000) + 1.0) + np.log(np.pi)
XL = np.concatenate([[0.0], np.arange(1, 400000) * np.log(np.arange(1, 400000))])


def lj(k, m):
    return LG[k] + LG[m - k] - LF[m]


def pool(K):
    h = K.shape[-1] // 2
    return K[..., :h] + K[..., h:]


def draw(rng, R, m, N):
    """Counts (N, T+1, C); batch 0 is the initial block of 2m shots per channel."""
    M = np.full(R.shape[0], m); M[0] = 2 * m
    return rng.binomial(M[None, :, None], R[None], size=(N,) + R.shape).astype(np.int64), M


def alarms_cert(K, M, h):
    N, L, C = K.shape
    cK = np.concatenate([np.zeros((N, 1, C), np.int64), K.cumsum(1)], 1); cM = np.concatenate([[0], M.cumsum()])
    s = np.zeros(N, int); al = np.zeros((N, L), bool); ix = np.arange(N)
    for t in range(1, L):
        bK, bM = cK[ix, s], cM[s]                                     # (N, C), (N,)
        kt, mt = cK[:, t + 1] - bK, (cM[t + 1] - bM)[:, None]
        acc = np.full((N, C), -np.inf)
        for j in range(1, t + 1):
            ok = j > s
            if not ok.any():
                continue
            i = np.where(ok, j - s, 1); kp = np.where(ok[:, None], cK[:, j] - bK, 0); mp = np.where(ok, cM[j] - bM, 0)[:, None]
            v = -np.log(i * (i + 1.0))[:, None] + lj(kp, np.broadcast_to(mp, kp.shape)) + lj(kt - kp, np.broadcast_to(np.maximum(mt - mp, 0), kp.shape) * ok[:, None] + (~ok[:, None]) * np.maximum(kt - kp, 0))
            acc = np.logaddexp(acc, np.where(ok[:, None], v, -np.inf))
        mt_ = np.maximum(mt, 1); mle = XL[kt] + XL[np.maximum(mt - kt, 0)] - XL[mt_]
        hit = ((acc - mle).max(1) >= h) & (t > s)
        al[:, t] = hit; s = np.where(hit, t + 1, s)
    return al


def alarms_cusum(K, M, h, stat=False):
    N, L, C = K.shape
    A, B, S = K[:, 0].astype(float), np.full((N, 1), float(M[0])), np.zeros((N, C)); al = np.zeros((N, L), bool); mx = np.full(N, -np.inf)
    for t in range(1, L):
        k, m = K[:, t], M[t]; seed = B[:, 0] == 0
        p = np.clip((A + 0.5) / (B + 1), 1e-4, 0.5); q = np.clip(p + D, 1e-4, 0.999)
        S = np.where(seed[:, None], 0.0, np.maximum(0.0, S + k * np.log(q / p) + (m - k) * np.log((1 - q) / (1 - p))))
        top = np.where(seed, -np.inf, S.max(1)); mx = np.maximum(mx, top); A = A + k; B = B + m
        hit = top >= h; al[:, t] = hit
        A[hit] = 0; B[hit] = 0; S[hit] = 0
    return mx if stat else al


def bank_loss(K, M, R, al):
    N, L, C = K.shape; Ks = np.repeat(K[:, None, 0].astype(float), 4, 1); Ns = np.full((N, 4, 1), float(M[0])); w = np.full((N, 4, C), 0.25); loss = np.zeros(N)
    for t in range(1, L):
        k, m = K[:, None, t], M[t]
        lp = betaln(Ks + .5 + k, Ns - Ks + .5 + m - k) - betaln(Ks + .5, Ns - Ks + .5)
        w = w * np.exp(lp - lp.max(1, keepdims=True)); w = 0.95 * w / w.sum(1, keepdims=True) + 0.0125
        Ks = LAMS * Ks + k; Ns = LAMS * Ns + m
        loss += (((w * Ks / Ns).sum(1) - R[t]) ** 2).mean(1)
        a = al[:, t]; Ks[a] = K[a, t][:, None]; Ns[a] = m; w[a] = 0.25
    return loss


def tune6(pooled, N=8000):
    K, M = draw(np.random.default_rng(7), np.full((25, 24), P0), 200, N)
    return float(np.quantile(alarms_cusum(pool(K) if pooled else K, 2 * M if pooled else M, np.inf, True), 1 - ALPHA))


H6, H6P = None, None


def rules(C, retuned=None):
    global H6, H6P
    if H6 is None:
        H6, H6P = tune6(False), tune6(True)
    up = np.log(C / 24)
    r = {"split": (alarms_cert, False, np.log(C / ALPHA)), "pooled": (alarms_cert, True, np.log(C / 2 / ALPHA)),
         "cusum": (alarms_cusum, False, H6), "scaled": (alarms_cusum, False, H6 + up),
         "cusum_p": (alarms_cusum, True, H6P), "scaled_p": (alarms_cusum, True, H6P + up)}
    if retuned is not None:
        r["retuned"] = (alarms_cusum, False, retuned)
    return r


def apply(rule, K, M):
    f, p, h = rule
    return f(pool(K), 2 * M, h) if p else f(K, M, h)


def first(al, tau):
    a = al.copy(); a[:, :tau] = False
    return np.where(a.any(1), a.argmax(1), 10 ** 6)


def chunks(fn, N, size):
    out = [fn(min(size, N - i)) for i in range(0, N, size)]
    return np.concatenate(out)


def step_rates(base, q, delta, T, tau):
    R = np.tile(base, (T + 1, 1)); n = base.size // 4
    if q is not None:
        R[tau:, [2 * q + 1, 2 * (q + n) + 1]] += delta
    return R


def device(a):
    import scaling_heterogeneous as sh
    g, e = sh.from_export(a.garnet), sh.from_export(a.emerald); rows = []; T, tau = 24, 9
    for name, r, qs in (("Garnet block E", g, [q for q in sh.BLOCK_E if q in g]), ("Garnet", g, sorted(g)), ("Emerald", e, sorted(e))):
        base, p01 = sh.device_rates(r, qs); C = base.size; order = np.argsort(p01); tg = {"median": int(order[len(order) // 2]), "noisiest": int(order[-1])}
        K, M = draw(np.random.default_rng(7), np.tile(base, (T + 1, 1)), 200, 4000 if C < 100 else 2000)
        rt = float(np.quantile(alarms_cusum(K, M, np.inf, True), 1 - ALPHA))
        for m in (200, 400):
            RU = rules(C, rt); R0 = np.tile(base, (T + 1, 1)); K, M = draw(np.random.default_rng([1, C, m]), R0, m, 2000)
            fa = {k: apply(v, K, M).any(1).mean() for k, v in RU.items()}; fa["bank"] = 0.0
            pw, ls = {}, {}
            for qn, q in tg.items():
                for delta in (0.04, 0.08):
                    R = step_rates(base, q, delta, T, tau); K, M = draw(np.random.default_rng([2, C, m, q, int(100 * delta)]), R, m, 1000)
                    for k in list(RU) + ["bank"]:
                        al = apply(RU[k], K, M) if k != "bank" else np.zeros(K.shape[:2], bool)
                        if delta == 0.04:
                            pw[k, qn] = (first(al, tau) <= tau + 6).mean()
                        ls.setdefault(k, []).append(1e3 * bank_loss(K, M, R, al).mean())
            for k in fa:
                rows.append({"device": name, "n": C // 4, "m": m, "rule": k, "fa_null": fa[k], "power_median": pw[k, "median"], "power_noisiest": pw[k, "noisiest"], "loss_x1e3": np.mean(ls[k])})
            print(pd.DataFrame(rows[-len(fa):]).round(4).to_string(index=False), flush=True)
    pd.DataFrame(rows).to_csv(OUT / "device.csv", index=False)


def power_table(ns, ms, deltas, N, seed):
    rows = []
    for n in ns:
        for m in ms:
            for delta in deltas:           # only the changed channels can alarm truly: simulate those two, threshold of the full device
                R = np.full((14, 4), P0); R[7:, [1, 3]] += delta          # layout of a one-qubit "device": channels (0: P10, 1: P01) x 2 circuits
                K, M = draw(np.random.default_rng([seed, n, m, int(1000 * delta)]), R, m, N)
                for k, (f, p, h) in rules(4 * n).items():
                    x = pool(K)[..., [1]] if p else K[..., [1, 3]]
                    al = f(x, 2 * M if p else M, h); t = first(al, 7); ok = t <= 13
                    rows.append({"n": n, "m": m, "delta": delta, "rule": k, "detect": ok.mean(), "delay": (t[ok] - 7).mean() if ok.any() else np.nan})
    return pd.DataFrame(rows)


def chart(a):
    power_table((6, 16, 54, 150), (100, 200, 400, 800), (0.02, 0.04, 0.08), 4000, 3).to_csv(OUT / "chart.csv", index=False)


def curve(a):
    power_table((6, 54), (200,), np.round(np.arange(0.01, 0.1001, 0.005), 3), 4000, 4).to_csv(OUT / "curve.csv", index=False)


def long(a):
    """One change per 100 batches and per 12 batches: false recalibrations and delay (operating cost)."""
    rows = []
    for n in (6, 54):
        for every, T, N in ((100, 100, 400), (12, 96, 400)):
            C = 4 * n; out = {k: [] for k in rules(C)}; rng = np.random.default_rng([5, n, every])
            for _ in range(4):
                R = np.full((T + 1, C), P0); ch = []
                for i in range(T // every):
                    tau = 1 + i * every + int(rng.integers(every // 4, every - every // 4)); q = int(rng.integers(n)); up = R[tau - 1, 2 * q + 1] < 0.05
                    R[tau:, [2 * q + 1, 2 * (q + n) + 1]] += D if up else -D; ch.append(tau)
                ch = np.array(ch)
                for _ in range(max(1, N // 4 // 50)):
                    K, M = draw(rng, R, 400, 50)
                    for k, v in rules(C).items():
                        al = apply(v, K, M)
                        for row in al:
                            last = 0; fa = 0
                            for t in np.flatnonzero(row):
                                fa += not ((ch > last) & (ch <= t)).any(); last = t
                            dl = [(np.flatnonzero(row[c:]) if True else None) for c in ch]
                            nxt = list(ch[1:]) + [T + 1]
                            d = [min(x[0] if len(x) else 10 ** 6, e - c) for x, c, e in zip(dl, ch, nxt)]
                            out[k].append((fa * 1000 / T, np.mean(d)))
            for k, v in out.items():
                v = np.array(v); rows.append({"n": n, "change_every": every, "rule": k, "sessions": len(v), "false_per_1000": v[:, 0].mean(), "se": v[:, 0].std() / np.sqrt(len(v)), "stale_batches_per_change": v[:, 1].mean()})
            print(pd.DataFrame(rows[-len(out):]).round(3).to_string(index=False), flush=True)
    pd.DataFrame(rows).to_csv(OUT / "long.csv", index=False)


def crosstalk(a):
    rows = []
    for n in (6, 54):
        rng = np.random.default_rng([6, n]); al = {"split": 0, "pooled": 0}; N = 0
        for _ in range(40):
            mean = np.repeat(rng.uniform(0.01, 0.10, 2 * n)[None], 1, 0)[0]; d = rng.uniform(0, 0.8, 2 * n) * mean
            base = np.concatenate([mean + d, mean - d]); K, M = draw(rng, np.tile(base, (25, 1)), 200, 100); N += 100
            for k in al:
                al[k] += int(apply(rules(4 * n)[k], K, M).any(1).sum())
        rows.append({"n": n, "sessions": N, **al})
    print(rows); pd.DataFrame(rows).to_csv(OUT / "crosstalk.csv", index=False)


def check(a):
    """The vectorised rules must reproduce the production detector and method_comparison.PlugIn alarm by alarm."""
    import method_comparison as mc
    base = np.full(24, P0); R = step_rates(base, 0, 0.08, 24, 9); R[17:, [3, 15]] += 0.08; K, M = draw(np.random.default_rng(1), R, 200, 60)
    mc.T = 24; RU = rules(24)
    for name, make, X, MM, h in (("split", lambda: mc.Cert(24), K, M, None), ("pooled", lambda: mc.Cert(12), pool(K), 2 * M, None), ("cusum", lambda: mc.PlugIn(24, H6, "cusum"), K, M, H6)):
        al = apply(RU[name], K, M); bad = 0
        for i in range(60):
            full = lambda t: np.full(X.shape[2], MM[t]); d = make(); r = mc.run_alarm(d, X[i, 0], full(0), X[i], np.array([full(t) for t in range(25)]), np.zeros((25, X.shape[2])), False)[0]
            bad += r != np.flatnonzero(al[i]).tolist()
        print(name, "sessions that differ:", bad, "alarms", int(al.sum()))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("part", nargs="+"); ap.add_argument("--garnet"); ap.add_argument("--emerald"); a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for p in a.part:
        globals()[p](a)
