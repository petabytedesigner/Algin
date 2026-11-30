# Category 30 — verified full raw MT5 calendar acquisition

**Decision:** raw server-clock economic-calendar retrieval is complete for
the frozen EUR/USD price research window. **Historical UTC normalization,
point-in-time event semantics, news filtering, and net P/L backtesting remain
NOT READY.** This attestation covers source/query-window completeness only.

## Immutable acquisition evidence (30 November 2026)

- GitHub Actions run:
  https://github.com/petabytedesigner/Algin/actions/runs/46424117276
- Workflow source commit:
  `a5c437bcfbdcfc0e46a9201163961ebbc74e9747`
- Branch: `research/category30-mt5-quarterly-collection-2026-11-30`
- Results: **18/18 jobs successful** — 16 isolated Windows quarter exports,
  one offline test gate and one independent Ubuntu full-coverage gate.
- Each quarter queried USD and EUR separately for each contained month;
  a query reporting zero events or an error rejected the quarter. Only
  complete, exact-byte markers were accepted. No data were synthesized.
- Scope: `[2023.01.01 00:00:00, 2026.11.01 00:00:00)` **MT5 SERVER CLOCK**,
  46 months and 92 successfully validated month-currency windows. The
  2026-Q4 quarter contains October only; no November 2026 data are requested.
- Raw MT5 events: **26,518** (`USD=14,182`, `EUR=12,336`).
- Rows marked with non-exact/untimed MT5 time mode: **2,129**. Do not assign
  them fabricated release times or infer UTC from their server stamps.
- Quarter artifacts: **16**, one per isolated source slice. The independent
  validator re-checked every original CSV, completion marker, query-status
  ledger, source SHA-256 and exact per-month counts. It rejected missing or
  overlapping periods and duplicate value identities across quarters.
- Combined full-period evidence artifact:
  https://github.com/petabytedesigner/Algin/actions/runs/46424117276/artifacts/15380516661
- Combined canonical raw CSV SHA-256:
  `a9b48206cad34e049822dcb7ebdb36b390d8332eb1f2a90c8c9defc90968e8e9`
- Artifact ZIP SHA-256:
  `ca82d4fcbe8f7e2aa85ee6ddf458faf9531ebbbee616108baf6e138aa56c6d12`
- Retention expiry reported by GitHub: **28 February 2027**. Save separate
  verified copies of the combined artifact and its 16 source artifacts
  before that expiry. A later check must verify the saved raw CSV against the
  combined SHA above and the 16 source digests in the full manifest.

The final manifest `mt5_2023_2026_raw_manifest.json` records all original
quarter SHA-256 values, per-source row counts, 46-month coverage, combined
source digest, and explicit `utc_normalization_verified=false`,
`historic_as_known_then_verified=false`, `backtest_permitted=false` flags.
The downloaded canonical CSV's SHA-256 was independently recomputed and
matched the manifest.

## Exactly what this proves — and what it does not

**Proven:** the MT5 Demo calendar returned structurally valid, completed
USD/EUR event records for every requested month and currency, with no
missing quarter or contradicted row count. Data provenance is preserved.

**Not proven:** complete semantic history of every economic release;
historic as-known-then announcement availability; UTC conversion of source
server clocks, including the observed November 2025 +1h versus +2h anomaly;
event-code equivalence or time-mode reliability; OANDA account tradability,
historical conversions, financing, spreads at execution, fills, strategy
entry eligibility or trading profitability.

## Required next gate

Move to **P0-03: historical MT5 server-clock to UTC calibration and event
identity review**. Preserve unmodified raw CSVs and source manifests.
Only after UTC/impact/point-in-time concerns are addressed can a separately
tested adapter supply verified historical news evidence to ALGIN's replay.

No live trading, new broker orders, backtest execution, changes to OANDA
prices, risk limits, signal logic or live news settings occurred in this stage.
