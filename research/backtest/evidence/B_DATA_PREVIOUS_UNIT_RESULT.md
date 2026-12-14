# B pilot implementation evidence — 2026-12-13

Code commit: `2519d9b4ee60785ce9ef6f9a75c1e5e98e3c464c`.
[Actions run 49163534943](https://github.com/petabytedesigner/Data/actions/runs/49163534943), unit job 151237721746, **32 passed in 0.67s**, overall SUCCESS. Real-pilot job 151237851893 was **SKIPPED** by design on push; no new OANDA data acquired or stored.

Evidence verified from Actions job logs. Synthetic tests cover M15 original ingestion contracts, M5 bounded pages/grid/source isolation, GET-only auth/retries, Parquet staging hashes, Decimal aggregation and incomplete groups, direct M15 comparison (exact/mismatch), and refusal of H2/H4 until alignment is verified. This is not market coverage, actual OANDA M5 availability, full-history parity, or a backtest result.

Next: owner configures private repo Actions secrets `OANDA`, `OANDA_ACCOUNT_ID`; confirms applicable OANDA terms allow private historical archiving; uses workflow_dispatch storage_authorized=true. Pilot stores only normalized M5/M15 data + receipts and comparison under snapshots/pilot/EUR_USD/2019, immutable. If parity fails, remains quarantined, no certification. Real pilot not started. Full harvest, session-specific non-FX rules, storage scale, cross-run resume and full data certification remain open. ALGIN operational main unchanged.

**Superseded architecture:** user chose Data-only storage, executable pipeline moved to ALGIN. No new OANDA secret in Data.
