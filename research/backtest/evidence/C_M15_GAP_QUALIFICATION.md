# C — M15 historical gap requalification

Data pin: `ca330eca1a75fdf4a1ce456cdd197adcfae664f2`. [Full-gap workflow 49566274398](https://github.com/petabytedesigner/Algin/actions/runs/49566274398). 69 synthetic tests passed; all eight OANDA gap jobs and the overlap job completed successfully. Final aggregate and per-instrument evidence: `C_M15_FULL_GAP_PROBE_FINAL.json`.

Expected scope: 565 contiguous missing M15 runs containing nominal NY-week-open slots, covering 14,757 absent instrument/time slots including edges. Re-query each complete gap plus adjacent existing candles using native OANDA Practice MBA; bound every request to 4000 grid slots. Compare timestamps, values, and volume exactly. Pace two GET runners; no credentials in overlap, no market prices in public results, no data or broker writes. If differences arise, preserve immutable v1 and investigate before a separately versioned repair.

Cross-market overlap: 274,176 nominal-open timestamps per instrument; 272,012 present in all eight pairs; 1,771 absent in all eight (14,168 pair-slots, 96.0087% of all missing pair-slots); 393 other affected timestamps account for 589 missing pair-slots. Of synchronized missing timestamps, 1,712 occur on NY month-days Dec 24–26, Dec 31, Jan 1–2. This is consistent with shared market/broker closures but is not official historical holiday or tradeability verification. Exact source re-query is separate from overlap evidence.

## Final source re-query results

| Instrument | Reproduced runs | Nominal-open absent slots | Changed/new/missing context rows |
|---|---:|---:|---:|
| EUR_USD | 53 | 1818 | 0 |
| GBP_USD | 63 | 1828 | 0 |
| USD_JPY | 51 | 1814 | 0 |
| AUD_USD | 137 | 1937 | 0 |
| USD_CAD | 75 | 1839 | 0 |
| NZD_USD | 93 | 1868 | 0 |
| EUR_JPY | 53 | 1853 | 0 |
| GBP_JPY | 40 | 1800 | 0 |
| Total | 565 | 14,757 | 0 |

565 completed logical GET requests; 567 attempts (two additional attempts for GBP_JPY, final responses validated). All 1,122 adjacent context rows returned exactly; no new nominal-open or nominal-closed rows. No source repair indicated. Both Data main and operational ALGIN main match their original pins.

## Decision and explicit limitations

M15 is source-qualified as immutable research input for subsequent engine construction and validation, not certified for actual tradeability or full official market-hours coverage. The user has not approved a live or final-holdout run. M5 was structurally validated and compared with all overlapping M15 groups, but its 12,413 nominal-open missing runs were not exhaustively re-queried; EUR_JPY 2021's single orphan M5 group was separately rechecked and reproduced. Keep both native series separate. No synthetic prices. Market-wide synchronization does not establish historic exchange/broker holiday hours. Raw original response bodies were not archived; normalized dataset fingerprints and per-page receipt coverage were verified.

Proposed implementation contract: see `research/backtest/GAP_HANDLING.md`. Engineering only; no strategy performance results, no trading changes, no calendar of economic news. Historical costs/conversion/metadata assumptions and independent final holdout must be resolved separately before relevant simulations.
