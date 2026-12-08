"""How the detectors behave when A1 or A2 fails without any real change (review request).
Null sessions (no change point) are simulated under:
  iid          constant rates, binomial counts (A1, A2 hold)
  overdisp     each batch draws its own rate (beta-binomial), Pearson dispersion phi across
               batches: independent batch-to-batch jitter (A1's constant rate fails)
  withinbatch  the rate moves linearly across the shots of a batch by +-par (A2's constant
               rate within a batch fails; shots stay independent)
  ar1          latent AR(1) wander of each rate across batches, rho = 0.8 (A1's constant rate fails)
  ramp         slow linear drift of every rate by a relative amount over the session
The certified configuration (plug-in-free, split channels: 4 circuits x 6 qubits, 200 shots
each) and the pre-registered detector (plug-in SR, pooled: 400 shots per qubit and bit) are run
with the production classes. Reported: probability of any alarm in a session of T batches.

    python scripts/assumption_sensitivity.py --out results/assumption_sensitivity
"""
import argparse, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.monitor import ExactChangeDetector, SRDetector  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--sims", type=int, default=1000)
a = ap.parse_args()
n, ns, m = 6, 4, 200
S = np.array([[0]*6, [1]*6, [1, 0, 1, 0, 1, 0], [0, 1, 0, 1, 0, 1]])
base = {0: 0.015, 1: 0.030}           # P(1|0), P(0|1), typical of the hardware blocks
rng = np.random.default_rng(1)

def draw(p, mm, model, par):
    if model == "withinbatch":
        ps = np.clip(p * (1 + par * np.linspace(-1, 1, int(mm))), 1e-6, 0.5)
        return int(rng.binomial(1, ps).sum())
    if model == "overdisp" and par > 1:
        rho = (par - 1) / (mm - 1); ab = (1 - rho) / rho
        p = rng.beta(p * ab, (1 - p) * ab)
    return rng.binomial(mm, p)

def session(model, par, T):
    # latent multiplicative path per (qubit, bit)
    path = np.ones((T + 1, n, 2))
    if model == "ar1":
        x = np.zeros((n, 2)); sd = par
        for t in range(T + 1):
            x = 0.8 * x + rng.normal(0, sd * np.sqrt(1 - 0.64), (n, 2)); path[t] = np.exp(x)
    if model == "ramp":
        path = (1 + par * np.linspace(0, 1, T + 1))[:, None, None] * np.ones((T + 1, n, 2))
    cert = ExactChangeDetector(n=ns * n, alpha_run=0.024, reset_mode="fresh", channels=ns * n)
    sr = SRDetector(n=n, alpha=0.002)
    alarm_c = alarm_p = False
    for t in range(T + 1):
        split = np.zeros((ns * n, 2, 2)); pooled = np.zeros((n, 2, 2))
        mult = 2 if t == 0 else 1     # calibration block: two blocks of sentinels
        for r in range(ns):
            for q in range(n):
                b = S[r, q]; p = min(0.5, base[b] * path[t, q, b]); k = draw(p, m * mult, model, par)
                split[r * n + q, b, 1 - b] = k; split[r * n + q, b, b] = m * mult - k
                pooled[q, b, 1 - b] += k; pooled[q, b, b] += m * mult - k
        if t == 0:
            cert.seed(split); sr.seed(pooled); continue
        alarm_c |= cert.update(split)["alarm"]; alarm_p |= sr.update(pooled)["alarm"]
    return alarm_c, alarm_p

rows = []
grid = [("iid", 1.0), ("overdisp", 1.8), ("overdisp", 3.0), ("overdisp", 5.0),
        ("ar1", 0.1), ("ar1", 0.2), ("ar1", 0.3), ("ramp", 0.1), ("ramp", 0.25), ("ramp", 0.5), ("withinbatch", 0.5), ("withinbatch", 1.0)]
for T in (12, 24):
    for model, par in grid:
        res = np.array([session(model, par, T) for _ in range(a.sims)])
        rows.append({"T": T, "model": model, "param": par, "certified": res[:, 0].mean(), "plug_in": res[:, 1].mean()})
        print(rows[-1], flush=True)
r = pd.DataFrame(rows); Path(a.out).mkdir(parents=True, exist_ok=True); r.to_csv(Path(a.out) / "null_alarms.csv", index=False)
print(r.round(3).to_string(index=False))
