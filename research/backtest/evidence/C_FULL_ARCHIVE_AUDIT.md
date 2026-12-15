# C — Full archive integrity audit

- Data commit: `ca330eca1a75fdf4a1ce456cdd197adcfae664f2` (private, immutable input pin).
- Download run: [49404535527](https://github.com/petabytedesigner/Algin/actions/runs/49404535527), success.
- Independent read-only audit: [49427032561](https://github.com/petabytedesigner/Algin/actions/runs/49427032561), success, 62 synthetic tests and eight instruments.
- Native OANDA Practice REST v20 MBA, 2016-01-01 through 2026-12-14 00:00 UTC exclusive. No MT5, news, broker writes or data writes in audit.
- 88 yearly shards; 176 Parquet files, 353743935 Parquet bytes, 440 expected data/receipt/manifest files matched. File SHA-256, logical SHA-256, receipts, scope, source provenance, OHLC, UTC, completeness, ordering and cross-year gap reconciliation checked independently.

| Instrument | M15 rows | M5 rows | M15 nominal-open internal missing | M5 nominal-open internal missing |
|---|---:|---:|---:|---:|
| EUR_USD | 272361 | 815513 | 1730 | 6754 |
| GBP_USD | 272355 | 815011 | 1740 | 7260 |
| USD_JPY | 272381 | 815868 | 1726 | 6415 |
| AUD_USD | 272241 | 812323 | 1849 | 9943 |
| USD_CAD | 272365 | 815274 | 1751 | 7018 |
| NZD_USD | 272327 | 814625 | 1780 | 7659 |
| EUR_JPY | 272327 | 815977 | 1765 | 6291 |
| GBP_JPY | 272384 | 816839 | 1712 | 5433 |
| Total | 2178741 | 6521430 | 14053 | 56773 |

Observed M5 groups reproduced all 2178741 direct M15 bars exactly, including 12710 groups with absent children. One additional M5 group lacks direct M15 for EUR_JPY 2021 (SOURCE_DISCREPANCY). No price/volume mismatch in overlapping groups. Nominal-open holes: M15 14757, M5 58885, including 704/2112 outside full observed boundaries. Nominal-week-closure is not historical holiday verification. 565 M15 gap runs, including edge runs. Original raw HTTP response bodies were not retained: page receipt hashes cannot be recomputed; normalized Parquet and logical hashes were recomputed. Data integrity verified, coverage not certified. No strategy results authorized. Preserve every gap and investigate the single discrepant group by bounded OANDA re-query before broader closure/gap qualification.
