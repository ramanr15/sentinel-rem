# Analysis plan addendum: sessions S5 and S6 (IQM Garnet, second day)

Written and committed before S5 and S6 were submitted. Same device, qubits chosen
with `pick_layout.py` on the day, same circuits, shots, batches, policies and
frozen method parameters as S1–S4. Only the injected change differs.

## S5: localized change (`configs/session5_localized_garnet.json`)

A 4 µs pre-measurement delay on **one** qubit, drawn from the session seed and
sealed in `injection_sealed.json`, from a hidden batch τ ∈ {5,…,8} onward. The
other five qubits are untouched.

* **Primary endpoint.** Post-change mean absolute error of the product-probe
  observables whose support contains the injected qubit (its ⟨Z_q⟩ and the
  ⟨Z_q Z_j⟩ on its couplings). Exact one-sided sign-flip test of
  static − SENTINEL over post-change batches, α = 0.05.
* **Secondary.** Same comparison over all product observables, and for Bell
  observables touching the qubit; detection delay and pre-change false alarms for
  both detectors; post-change coverage; the other baselines, Holm-adjusted.

## S6: gradual change (`configs/session6_ramp_garnet.json`)

A pre-measurement delay on every qubit that grows linearly from a hidden batch
τ ∈ {5,…,8} and reaches 4 µs at batch 12 (rounded to 0.1 µs; the first step is
0.5–0.8 µs, about a 2–3% rise in P(0|1)).

* **Primary endpoint.** Post-change mean absolute error of all product-probe
  observables, exact one-sided sign-flip test of static − SENTINEL, α = 0.05.
* **Secondary.** Detection delay for both detectors (expected later than for the
  step), Bell workload, coverage, other baselines (Holm).

## Across sessions

The session is the unit of replication. For every injected session (S1–S3, S5,
S6) we report the mean post-change difference static − SENTINEL with a 95%
interval, the number of sessions in which SENTINEL is ahead, and Fisher's
combination of the per-session exact p-values. A pooled batch-level test is
reported as descriptive only.
