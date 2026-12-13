"""Can the sentinels tell a drifting X gate from drifting readout?

The |1> sentinels are prepared with an X gate, so a failed preparation looks like readout
error: with readout rates e0, e1 and probability a that the qubit is left in |0>,
P(0 | prepared 1) = e1 + a (1 - e0 - e1). The detector cannot separate the two.

Diagnostic (proposed in the paper, not run on hardware): an extra pattern X X (ideally |0>),
compared with the plain |0> sentinel. Both are read with e0, so their difference
D = P(1 | XX) - P(1 | 0) = q (1 - e0 - e1) is zero under any readout drift and grows with
preparation error: q = 2a(1-a) for a stochastic failure of each X, q = sin^2(delta) = 4a(1-a)
for a coherent over-rotation delta with a = sin^2(delta/2).

This script gives (1) the size of the confound for the X errors the providers report and
(2) the power of the XX check, by Monte Carlo, for preparation drift that would mimic a
readout change of a given size, and its false-positive rate under pure readout drift.

    python scripts/prep_confound.py
"""
import json
from pathlib import Path

import numpy as np

rng = np.random.default_rng(11)
OUT = Path("results/prep_confound")
OUT.mkdir(parents=True, exist_ok=True)
e0, e1 = 0.015, 0.03
res = {}

# (1) size of the confound at the providers' reported single-qubit gate errors
res["confound_at_reported_gate_error"] = {
    lab: {"x_gate_error": eg, "apparent_e1_shift": round(eg * (1 - e0 - e1), 5)}
    for lab, eg in [("Emerald (prx_err_mean 0.0003)", 3e-4), ("Garnet (prx_err_mean 0.001)", 1e-3)]}
res["confound_note"] = ("the induced changes studied shift e1 by about 0.04 to 0.08, 40 to 250 times "
                        "the apparent shift from a reported X-gate error")


# (2) power of the XX check
def d_stat(n, a, kind, batches):
    """z statistic of P(1|XX) - P(1|0) pooled over `batches` batches of n shots per pattern."""
    q = 2 * a * (1 - a) if kind == "stochastic" else 4 * a * (1 - a)
    p_zero = e0
    p_xx = e0 + q * (1 - e0 - e1)
    k0 = rng.binomial(n * batches, p_zero)
    kx = rng.binomial(n * batches, p_xx)
    p0, px = k0 / (n * batches), kx / (n * batches)
    pp = (k0 + kx) / (2 * n * batches)
    se = np.sqrt(max(pp * (1 - pp), 1e-12) * 2 / (n * batches))
    return (px - p0) / se


power = {}
for mimic in (0.02, 0.04, 0.08):          # readout change in e1 that the prep drift would mimic
    a = mimic / (1 - e0 - e1)
    for kind in ("stochastic", "coherent"):
        for n in (200, 400):
            for batches in (1, 3):
                z = np.array([d_stat(n, a, kind, batches) for _ in range(4000)])
                power[f"mimic {mimic} | {kind} | {n} shots | {batches} batch(es)"] = round(float((z > 2.326).mean()), 3)
res["xx_check_power_one_sided_alpha_0.01"] = power
# false positives under pure readout drift (e0 and e1 both change; XX and |0> share e0)
fp = {}
for de0 in (0.0, 0.03):
    z = []
    for _ in range(4000):
        n, batches = 200, 3
        p = e0 + de0
        k0 = rng.binomial(n * batches, p)
        kx = rng.binomial(n * batches, p)
        pp = (k0 + kx) / (2 * n * batches)
        z.append((kx - k0) / (n * batches) / np.sqrt(pp * (1 - pp) * 2 / (n * batches)))
    fp[f"readout drift, e0 +{de0}, e1 any"] = round(float((np.array(z) > 2.326).mean()), 4)
res["xx_check_false_positive_rate"] = fp
(OUT / "summary.json").write_text(json.dumps(res, indent=1))
print(json.dumps(res, indent=1))
