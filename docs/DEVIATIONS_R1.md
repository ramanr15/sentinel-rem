# R1: changes to the transport script and deviations

25 December 2026, after the first task (G0) and before any pilot or session. None touches a
hashed file or the analysis.

1. Programs are now sent as Braket verbatim boxes of native gates on physical qubits. The device
   capabilities returned with the first task state that qubit rewiring cannot be disabled by
   option (`disabledQubitRewiringSupported: false`) and that verbatim boxes are supported. The
   gates are the same; only remapping and rewriting are forbidden. The first task was sent
   without the box and is used for the bit order only.
2. Provider calibration exports arrive with every task. They are kept outside the repository
   (`runs/provider_rigetti/`); each task keeps the snapshot time, a hash and the median readout error.
3. Pilot 1 also reports, descriptively, the correlation between measured errors and the
   provider's list for the named qubits. It is not a gate.
4. The first submission of pilot 1 was refused before running ("Used 108 qubits, which is more than
   the device qubit count of 107"). Qubit 8 is disconnected and the platform counts up to the highest
   number named, so qubit 107, a corner of the lattice, is left out of pilot 1 and hence of every
   block. Nothing was measured by the refused task.
5. The two R1 sessions were never run: each task was charged one credit instead of the listed price.
   docs/PLAN_R1_SHORT.md replaces them.
6. The R1-short session of 25 December 2026 stopped after 13 of 16 tasks (insufficient credits). As its
   plan requires it is reported as incomplete and not tested. `scripts/analyze_r1_partial.py`,
   written after the session stopped, describes what was obtained; every number in it is exploratory.
