# Category 30 P0-03 — UTC reference ledger (research only)

Build a derived ledger of every original MT5 value ID. Preserve raw time, importance and time mode. Reuse the five SHA-pinned official-source reports and the four SHA-pinned BLS schedules. BLS Employment Situation includes unemployment and average hourly earnings (https://www.bls.gov/cps/definitions.htm, https://www.bls.gov/web/empsit/cesfaq.htm); CPI variants are related to the CPI publication, not numerically interchangeable. Core PCE is released with Personal Income and Outlays (https://bea.gov/resources/learning-center/what-to-know-consumer-spending). The explicit MT5 event ID/code mapping and same-date unique references produce **candidate scheduled/release times**, not independently certified actual timestamps or equivalent numerical series. Only offsets 0/1/2 observed in research are admitted as candidates; all unsupported/ambiguous/nonexact rows remain unknown. Original raw records are never overwritten. No point-in-time availability proof. No historical news filter or backtest authorization. No production strategy/risk/broker changes. Calendar scope is raw Jan 2023–Oct 2026; execution window remains the frozen OANDA boundary (2026-10-31 exclusive). 

## Execution evidence — 2026-12-01

[Run 46730259185](https://github.com/petabytedesigner/Algin/actions/runs/46730259185): 119 tests passed, 2/2 jobs succeeded. [Reference ledger artifact 15531029263](https://github.com/petabytedesigner/Algin/actions/runs/46730259185/artifacts/15531029263). The first run exposed a source-loader name mismatch; the corrected run passed. The derived ledger was independently read back and every original field of every one of the 26,518 unique value IDs compared equal to the original CSV; both SHA-256 digests matched. No historical-news permission flag was set.

| High-impact reference class | Count |
|---|---:|
| Previously matched direct source reference | 361 |
| Additional BLS publication-family schedule candidate | 312 |
| Additional BEA publication-family candidate | 88 |
| Unmatched exact-mode | 1,702 |
| Unmatched nonexact-mode | 27 |
| Total | 2,490 |

Among 400 additional candidates: 378 offsets +2h, 6 +1h, 16 zero. These are **not additional independently certified actual release timestamps**. 1,729 high-impact rows have no reference UTC. 2,129 remain without the earlier independently matched per-ID evidence, including the 400 candidates. The full ledger has 867 reference-bearing rows, including 106 directly matched non-high-impact rows. The historical point-in-time availability requirement remains unproven. The P0-03 acceptance verdict remains NO-GO. No gate has been weakened.

Ledger SHA-256: `bb346cebbebf3c3ec1cf9cc593a6a0af7999f3e1a4f19f8c468c73b8a1f41178`. Raw SHA-256: `a9b48206cad34e049822dcb7ebdb36b390d8332eb1f2a90c8c9defc90968e8e9`. Preserve the research artifacts before retention expiry.
