# IQM Resonance job identifiers (IQM Garnet, 5 and 6 December 2026)

Each session was sent as two jobs: the calibration block (4 sentinels x 2800 shots),
then all 84 batch circuits (12 batches x 7 circuits x 200 shots) in time order.

| Session | Qubits | Change batch | Calibration job | Batch job |
|---|---|---|---|---|
| S1 | QB3, QB8, QB13, QB4, QB9, QB14 | 6 | 01a24494-9a57-7517-8dda-e1131c7871b9 | 01a24494-a1fa-75b0-b505-6730ff306f78 |
| S2 | QB3, QB8, QB13, QB4, QB9, QB14 | 8 | 01a244a3-fc95-71e2-b08c-c1b24dce297a | 01a244a4-0446-7322-ba5f-29b92eaa4add |
| S3 | QB8, QB9, QB10, QB13, QB14, QB15 | 6 | 01a244b0-61fa-73f4-956c-6716435e03df | 01a244b0-6678-77a0-aa8c-7b54f8b225ca |
| S4 (no injection) | QB3, QB8, QB13, QB4, QB9, QB14 | none | 01a244b0-bb6e-7351-b575-6f551a3effe4 | 01a244b0-bee2-7726-9dcc-d4a7b5157449 |
| S5 (6 Dec, delay on QB16 only) | QB9, QB10, QB11, QB14, QB15, QB16 | 5 | 01a2496b-18ef-7517-996e-543324a10e46 | 01a2496b-1dae-74d3-b60d-bac4aba0a3e3 |
| S6 (6 Dec, ramped delay) | QB9, QB10, QB11, QB14, QB15, QB16 | 7 | 01a2496b-a919-70be-805f-3dfaa00dda66 | 01a2496b-b4a1-7579-925b-c46125f5283b |

The circuit summaries in each `jobs.json` show the delay layer starting at the sealed
change batch in S1-S3, S5 and S6 and absent in S4, matching `injection_sealed.json`.

## Replication (6 December 2026)

| Session | Block | Job IDs |
|---|---|---|
| e1_s01 | C | 01a249d9-3f53-7039-98ce-78bfa4d94114, 01a249d9-438f-77b9-9eed-fd20c65172f3 |
| e1_s02 | C | 01a249da-f816-76b4-8b1b-fa22590d0753, 01a249da-fc04-733a-8025-a47c8a6d3470 |
| e1_s03 | D | 01a249f2-20ec-73d6-b6d3-2fe31d3eeeb1, 01a249f2-250a-70fa-9625-1d6c69f6a9fe, 01a249f2-295f-74fb-9d18-1ab30efa8e74 |
| e1_s04 | D | 01a249f3-bb50-7061-92b4-5f836ca481ea, 01a249f3-bf54-726e-93a7-0be4db173ce2, 01a249f3-c3b1-777c-949b-479176aeec63 |
| e1_s05 | C | 01a249dc-7b44-736f-aad7-bb851fc71eb8, 01a249dc-7ee2-73cd-a7e4-8e2d8a7ac8e1 |
| e1_s06 | C | 01a249dd-d3b3-7476-b887-f924cbe76c5c, 01a249dd-d925-76e3-b2e1-b41c8da12803 |
| e1_s07 | D | 01a249f5-9852-7387-9fa7-69f4f07ee038, 01a249f5-9bc7-7585-a3cd-8637b38e3ed3 |
| e1_s08 | D | 01a249f7-4491-73a9-be92-e6bac82626b7, 01a249f7-47e5-77b0-816b-84fa90e7457e |
| e2_s01 | C | 01a249e3-31c3-70f2-a422-93f5733dc8b4, 01a249e3-346e-7183-81ea-72d63cb2fd14, 01a249e3-3744-7111-8b98-9008b8df84a8, 01a249e3-3a0a-74d5-8318-a985f585819d |
| e2_s02 | D | 01a249fa-ec31-71ff-aa64-921d0ef81eba, 01a249fa-ee4e-776e-bbc9-ef96a19be98e, 01a249fa-f0ff-70a2-a245-e52ff5868a27, 01a249fa-f3f8-70cf-8afb-ef4500a96e59 |
| e2_s03 | C | 01a24a03-440c-74b3-a081-c39ed58a0878, 01a24a03-47e0-7406-8027-caffdf779153, 01a24a03-4ce8-73ff-8ad0-bea4bd8174ea, 01a24a03-4f66-73fd-986b-68c30f61320f |
