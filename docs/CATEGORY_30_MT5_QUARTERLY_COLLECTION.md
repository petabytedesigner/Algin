# Category 30 — bounded MT5 USD/EUR historical calendar collection

Status: **quarterly raw-source acquisition pilot; not a historical news gate and not a P/L backtest**.

## Frozen scope

- OANDA EUR_USD M15 Bid/Ask/Mid prices remain the sole historical price source.
- Their established research window is `[2023-01-03T00:00:00Z, 2026-10-31T00:00:00Z)`.
- MT5 is **only** the economic-calendar source. Requested raw server-clock calendar
  months are January 2023 through **October 2026 inclusive** (46 months),
  stopping at server-date boundary `2026.11.01 00:00:00`.
- The quarter `(2026, 4)` intentionally contains **October only**. November
  2026 prices or calendar events are not requested.
- One query is issued per month per currency. Queries are capped at six per
  independently compiled/started quarter; the observed MT5 no-error zero-data
  behavior after multiple queries is **not** interpreted as absence of news.

## Isolated first gate

The new workflow `category30-mt5-quarterly-collection.yml` starts with **only
2023 Q1** (`2023-01-01` to `2023-04-01` in MT5 trade-server time). It runs:

1. Strict offline regression tests on Ubuntu.
2. An isolated Windows installation of signed MetaQuotes MT5 and compilation of
   `AlginCalendarQuarterly.mq5` with pinned year and quarter. The demo Investor
   configuration is derived on the runner from the existing research-only
   template; broker orders and DLL imports are disabled.
3. Six historical read requests in a single script: USD/EUR for each of the
   three months. Both CSVs retain original server clocks, source value/event
   IDs, importance/time-mode codes, and a separate query-status ledger.
4. An exact-byte completion marker **only after** all six read requests and
   event metadata lookups have succeeded and both files were flushed/closed.
5. Independent Python validation: all expected month/currency windows present
   exactly once, all returned row counts match, no empty/unverified responses,
   valid original timestamps and identity, no duplicate value IDs, and pinned
   source SHA-256 values. The raw files are retained as diagnostics even if the
   exporter failed, but without a valid marker they are never accepted.
6. A second Ubuntu runner downloads the original exported bytes and repeats
   the complete validation independently. All outputs are GitHub artifacts.

The first gate does **not** assert that the calendar is historically complete
across all 46 months. A green 2023 Q1 gate permits a separately reviewed
expansion to the remaining 15 quarter slices. Each slice needs a distinct
completed marker and exact source digest. The final full-period aggregator
must reject any missing, duplicate or inconsistent month and preserve the
16 raw source digests before reporting complete **raw server-clock retrieval**.

## Important limits

- **No conversion to UTC** is performed. Earlier official BLS comparisons
  observed both +1h and +2h offsets for selected historic releases. A blanket
  `server timestamp - 2 hours` rule is not approved.
- **No impact or event-code mapping** is inferred from integer codes alone.
  Untimed events remain explicit. The December 2025 CPI code-identity question
  remains unresolved.
- This is a retrospective source. Point-in-time knowledge of changed or
  rescheduled announcements is not proven by downloading it now.
- The MT5 calendar is not wired to the live `NewsFilter` or
  `analytics.strategy_replay.replay`. No risk, strategy, broker, FMP or price
  source behavior is changed. Live news filtering remains disabled.
- The raw data and source manifest are research only. **The backtest stays
  NO-GO** until source coverage, UTC, calendar semantics and other evidence
  requirements in `docs/CATEGORY_30_EVIDENCE_GATE.md` are satisfied.
- GitHub Actions artifacts have finite retention. A separate verified archive
  of all 16 raw quarter slices is required before their expiry.

## Acceptance for the first run

- The 17 focused offline and exporter-contract tests pass.
- Windows compiles a clean `.ex5` with official signed binaries; the expected
  Demo account is connected and trading is disabled.
- Six of six monthly currency queries succeed and all raw event rows match
  the query status ledger.
- All three jobs complete successfully. Artifact SHA-256 values are recorded.
- No live orders, no fabricated empty calendar, no UTC assumptions and no
  profitability report are emitted.
