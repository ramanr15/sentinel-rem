"""Operating envelope for detecting a change on one channel (review request). A localized
change shows up in one channel, so its detection depends only on that channel's evidence
against the threshold log(C / alpha_run), where C grows with the number of qubits. We run
the production ExactChangeDetector on one channel: base rate p0, a calibration block of 2m
shots, 6 batches before the change and 7 after, m shots per batch, and the threshold of a
device with n qubits (split channels, C = 4n). Reported: probability of an alarm within the
7 post-change batches, and how many shots per batch reach 90% detection.

    python scripts/detection_envelope.py --out results/detection_envelope
"""
import argparse, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sentinel_rem.monitor import ExactChangeDetector  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--sims", type=int, default=400)
a = ap.parse_args(); rng = np.random.default_rng(5)
p0 = 0.03
def run(delta, m, n, alpha):
    hits = 0; delays = []
    for _ in range(a.sims):
        d = ExactChangeDetector(n=1, alpha_run=alpha, reset_mode="fresh", channels=4 * n)
        def loc(k, mm):
            x = np.zeros((1, 2, 2)); x[0, 1, 0] = k; x[0, 1, 1] = mm - k; x[0, 0, 0] = 1; return x
        d.seed(loc(rng.binomial(2 * m, p0), 2 * m))
        fired = None
        for t in range(1, 14):
            p = p0 + (delta if t >= 7 else 0)
            if d.update(loc(rng.binomial(m, p), m))["alarm"]:
                if t >= 7: fired = t - 7
                break
        if fired is not None: hits += 1; delays.append(fired)
    return hits / a.sims, (np.mean(delays) if delays else np.nan)
rows = []
for n in (6, 54, 150):
    for alpha in (0.024, 0.1):
        for delta in (0.01, 0.02, 0.04, 0.08):
            for m in (100, 200, 400, 800, 1600, 3200):
                pr, dl = run(delta, m, n, alpha)
                rows.append({"n": n, "alpha_run": alpha, "delta": delta, "shots": m, "detect": pr, "delay": dl})
r = pd.DataFrame(rows); Path(a.out).mkdir(parents=True, exist_ok=True); r.to_csv(Path(a.out) / "envelope.csv", index=False)
print(r.pivot_table(index=["alpha_run", "n", "delta"], columns="shots", values="detect").round(2).to_string())
