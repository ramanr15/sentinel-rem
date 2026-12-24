"""The controller's operating state: what its output may be read as (review request 4.2, 4.8).

Two axes, reported with every result.

Statistical axis (the detector's guarantee):
  CERTIFIED     checks D1-D3 pass; the false-alarm bound holds if A1-A3 hold. The checks cannot
                establish A1 (whether the provider reacts to outcomes), so CERTIFIED means
                "no evidence against the assumptions", never "assumptions verified".
  DEGRADED      D1 (homogeneity) or D2 (serial dependence) flags; the bound may not hold;
                alarms are reported but not acted on automatically, and Prop. 6's band-robust
                detector is the recommended fallback.
  OUT-OF-RANGE  D3: a sentinel rate left [1e-4, 0.5]; outside A3; stop and report no
                mitigated values for the affected qubits.

Model axis (whether the local readout model can represent what the sentinels see), from the
neighbourhood effects x (P(0|1) with a neighbour in 1 minus with it in 0) and their standard errors:
  MODEL-ADEQUATE        every |x| + 2 se <= tol: no effect above tol is consistent with the data
  MODEL-INSUFFICIENT    some |x| - 2 se > tol: an effect above tol is present; the local model's
                        values and intervals for observables touching those qubits are flagged
  INSUFFICIENT-EVIDENCE neither: the shots cannot tell; reported as such
tol = 0.02, the warning level of the frozen flag rule.
"""
from __future__ import annotations

TOL = 0.02


def statistical_state(d1: bool, d2: bool, d3: bool) -> str:
    if d3:
        return "OUT-OF-RANGE"
    if d1 or d2:
        return "DEGRADED"
    return "CERTIFIED"


def model_state(effects, tol: float = TOL) -> tuple[str, list]:
    flagged = sorted({e["qubit"] for e in effects if abs(e["x"]) - 2 * e["se"] > tol})
    if flagged:
        return "MODEL-INSUFFICIENT", flagged
    if all(abs(e["x"]) + 2 * e["se"] <= tol for e in effects):
        return "MODEL-ADEQUATE", []
    return "INSUFFICIENT-EVIDENCE", []
