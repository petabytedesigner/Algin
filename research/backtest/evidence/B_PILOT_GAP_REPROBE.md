# B — Pilot gap recheck

Workflow: [49399119523](https://github.com/petabytedesigner/Algin/actions/runs/49399119523), commit `eda786e646c3638dc8644f6d17744b818ad020cc`. Pinned private Data commit `7064daa50e914f731c70a02a097b8eb0ff86b875`.

Scope: EUR_USD, 2019, M15 and M5. 50 synthetic tests passed. Read-only OANDA GET and private snapshot restore; no dataset or broker writes.

| Window type | Windows | Identical | New rows | Missing rows | Changed overlapping rows |
|---|---:|---:|---:|---:|---:|
| M15 nominal-open gap runs, including boundary runs | 13 | 13 | 0 | 0 | 0 |
| Partial M5 groups, one deterministic sample per month | 12 | 12 | 0 | 0 | 0 |

The earlier restore diagnosis found 24,838/24,838 direct M15 OHLC/volume groups identical to the aggregation of observed M5 candles. 463 groups were partial (531 absent child slots). Direct M15 remains the baseline; observed child aggregation is not proof of complete executable intrabar paths. The 219 nominal-open M15 slots (123 internal, 96 at boundaries) remained absent in narrow requests. This is consistent with source-level absence, not a verified market closure or guarantee of tradeability. The M5 re-query was a sample, not exhaustive.

Do not synthesize, forward-fill, or interpolate missing candles. Preserve gaps and explicitly report coverage per instrument/year; direct M15 remains authoritative for the baseline. Higher-timeframe derivation requires separate evidence. A gap is not by itself proof that stops could not execute. Full-range data certification, independent holdout governance, and backtest authorization remain open.
