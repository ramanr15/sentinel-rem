# IQM Resonance job identifiers (IQM Garnet, 5 December 2026)

Each session was sent as two jobs: the calibration block (4 sentinels x 2800 shots),
then all 84 batch circuits (12 batches x 7 circuits x 200 shots) in time order.

| Session | Qubits | Change batch | Calibration job | Batch job |
|---|---|---|---|---|
| S1 | QB3, QB8, QB13, QB4, QB9, QB14 | 6 | 01a24494-9a57-7517-8dda-e1131c7871b9 | 01a24494-a1fa-75b0-b505-6730ff306f78 |
| S2 | QB3, QB8, QB13, QB4, QB9, QB14 | 8 | 01a244a3-fc95-71e2-b08c-c1b24dce297a | 01a244a4-0446-7322-ba5f-29b92eaa4add |
| S3 | QB8, QB9, QB10, QB13, QB14, QB15 | 6 | 01a244b0-61fa-73f4-956c-6716435e03df | 01a244b0-6678-77a0-aa8c-7b54f8b225ca |
| S4 (no injection) | QB3, QB8, QB13, QB4, QB9, QB14 | none | 01a244b0-bb6e-7351-b575-6f551a3effe4 | 01a244b0-bee2-7726-9dcc-d4a7b5157449 |

The circuit summaries in each `jobs.json` show the delay layer starting at the sealed
change batch in S1-S3 and absent in S4, matching `injection_sealed.json`.
