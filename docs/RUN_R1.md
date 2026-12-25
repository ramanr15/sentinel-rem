# Running R1 (Windows cmd)

Budget: checks $3.28, each session $22.98, total $49.24 of the $50 free credit. There is no room
for repeats, so stop at the first message that is not a pass.

1. Create an account at openquantum.com, claim the free credit, create an SDK key.
2. Install in a SEPARATE environment, so the IQM one is untouched:

       py -m venv .venv-rigetti
       .venv-rigetti\Scripts\activate
       pip install "openquantum-sdk[qiskit]" numpy scipy pandas

3. Keys, in this window only. Never paste them in a chat or a file:

       set OPENQUANTUM_CLIENT_ID=...
       set OPENQUANTUM_CLIENT_SECRET=...

4. Free:

       python scripts\verify_freeze_r1.py
       python scripts\run_rigetti.py dry
       python scripts\run_rigetti.py topology --topology configs\r1_topology.json

5. Checks. After each one, continue only if it says PASSED:

       python scripts\run_rigetti.py first  --topology configs\r1_topology.json
       python scripts\run_rigetti.py pilot1 --topology configs\r1_topology.json
       python scripts\run_rigetti.py select --topology configs\r1_topology.json
       python scripts\run_rigetti.py pilot2 --topology configs\r1_topology.json

6. Push `configs/r1_topology.json`, `configs/r1_layouts.json` and the pilot folders.
7. Session 1, then session 2 on another day. Keep the computer on and awake. If it stops, run the
   same command again; finished tasks are not sent twice:

       python scripts\run_rigetti.py session --config configs\r1_s01.json --topology configs\r1_topology.json
       python scripts\run_rigetti.py session --config configs\r1_s02.json --topology configs\r1_topology.json

8. Do not open any `injection_sealed.json`. Push the runs. `scripts/analyze_r1.py` is run once,
   after both sessions.
