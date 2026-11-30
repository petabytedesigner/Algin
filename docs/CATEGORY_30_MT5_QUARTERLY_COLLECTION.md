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

## Isolated first gate (successful)

The first version of `category30-mt5-quarterly-collection.yml` ran **only
2023 Q1** (`2023-01-01` to `2023-04-01` in MT5 trade-server time). It ran:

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

**Observed result:** all three jobs succeeded in [GitHub Actions run
46423666470](https://github.com/petabytedesigner/Algin/actions/runs/46423666470).
The source has **1,759** records: January 300 USD/284 EUR, February 271
USD/245 EUR, March 346 USD/313 EUR. Its pinned raw CSV SHA-256 is
`3a0b4823ab412897efa28695204b578d9e02da149279c27d5459293587c5a055`.
The 2023 Q1 result is **not** evidence about the remaining 43 months.

## Expanded 16-quarter acquisition

Only after the successful 2023 Q1 run, the separate follow-up commit expands
the workflow to 16 **isolated** quarterly Windows jobs (at most three in
parallel). Each job makes at most six month/currency requests; the last job,
2026 Q4, queries only October (two requests). Every job independently
compiles its own checked year/quarter values and publishes a distinct raw
artifact. No partial or failed quarter permits the aggregate gate to run.

The final independent Ubuntu job downloads all original raw artifacts and
requires **exactly** the expected 16 quarter directories. It revalidates
the original raw bytes and monthly query-status counts, compares each source
manifest with a fresh calculation, rejects duplicate source value identities
across quarters and asserts all **46 months / 92 month-currency windows**.
It then emits a deterministic combined raw server-clock CSV and a manifest
with SHA-256 for the 16 sources and combined export.

Even a fully successful aggregate proves only complete, bounded **query
coverage** from today's MT5 archive. It does not prove that every historic
economic event or its point-in-time schedule is accurate. UTC calibration,
news-event mapping and backtest gates remain separate stages.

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

## Acceptance for the complete raw acquisition

- The focused offline, exporter-contract and full-aggregation tests pass.
- Windows compiles a clean `.ex5` with official signed binaries; the expected
  Demo account is connected and trading is disabled.
- All 92 monthly currency queries succeed across 16 independent jobs and all
  original event rows match the corresponding query-status ledger.
- The final cross-quarter aggregator succeeds, without missing, duplicated
  or overlapping windows; all source and combined SHA-256 values are recorded.
- No live orders, no fabricated empty calendar, no UTC assumptions and no
  profitability report are emitted.
