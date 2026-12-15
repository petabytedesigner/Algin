# Backtest gap handling contract v1 — engineering specification

Status: proposed implementation contract, grounded in verified OANDA source data; not live-trading code or approval of strategy performance. Data input commit ca330eca1a75fdf4a1ce456cdd197adcfae664f2. Evidence: `evidence/C_FULL_ARCHIVE_AUDIT.json`, `evidence/C_M15_FULL_GAP_PROBE_FINAL.json`, `evidence/C_EUR_JPY_2021_ORPHAN_REPROBE.json`.

## Data and time

- Native M15 for baseline; native M5 only for distinct research/diagnostic replay, not replacement of missing M15. The UTC interval [start,end) is half-open; bar timestamps label open; decisions at known close only. Do not interpolate, backfill, forward-fill, insert zero-volume candles, manufacture close quotes, or infer mid from bid/ask extrema.
- Compute reference indicators from the same chronological observed-candle history as the pinned strategy; no new gap-based strategy filter in the parity baseline. Record missing grid intervals and nominal-week schedule classification separately. No reset or additional warm-up rule unless tested as an explicit strategy variant.
- Gap classification: `NOMINAL_WEEK_CLOSED`, `SOURCE_CONFIRMED_NOMINAL_OPEN_ABSENCE` for verified M15 missing slots, `UNKNOWN_OR_UNVERIFIED` otherwise. Synchronized absences are diagnostic metadata, not official holiday/tradeability evidence or a forward-looking live input.
- Respect frozen sample windows. Input availability is not evidence of independent holdout; no final-period performance disclosure until independently governed.

## Entries and exits

- A close signal is eligible only at the exact following grid opening, with available executable-side quote and the existing strategy/portfolio filters. If that expected opening is absent, record `ENTRY_GAP_CANCELLED`; do not move the signal to an arbitrarily later candle. Any delayed-entry experiment is explicit and separate. No future data in signal, spread filter, order sizing, rank, or eligibility.
- LONG opens on ask, SHORT on bid. For active LONG use bid for exit; SHORT use ask. At the next observed opening after a gap, apply adverse opening fill when stop already crossed, plus modeled adverse slippage. At target use conservative limit assumption without favorable gap improvement. Open-time exits are resolved before open-time entries; an unobserved intrabar event cannot release capital for an earlier entry.
- If a position spans a missing interval, record `GAP_EXPOSURE` with duration, classification, last observed and next observed times and applicable risk. Observed-bar replay is a model, not proof of absence of stop/target touches. Unexpected or unverified nominal-open absences must additionally be flagged `UNKNOWN_INTRABAR_PATH`. Do not invent intermediate prices, times, or an actual fill.
- For observed intrabar simultaneous SL and TP, stop first. Where unknown paths could change outcome, report observed-only scenario and separately pre-register conservative stop sensitivity; modeled stress fills must be explicitly labeled (not broker observations). Do not discard gap-exposed losses or retain winners selectively. A backtest cannot certify robustness if materially dependent on unknown gap paths.
- If there is no later observed quote before the horizon ends, retain unresolved position/mark and explicit unknown status; no fictional terminal close. R and portfolio accounting must expose unknown outcomes and gap risk; stop loss may exceed initial R after gaps.

## Diagnostics and acceptance

- Funnel: missing exact entry, stale/duplicate setup, gap-exposed trades, unknown-path outcomes, market closure classification, gap opening stop/target, and cost impact. Separate by instrument, year, timeframe, direction, grade; include nominal and source-confirmed counts, never use full-period statistics to choose earlier trades.
- Deterministic hand cases: exact next opening, missing next opening, no synthetic bar; LONG/SHORT gap beyond stop, favorable gap beyond TP conservative limit, stop+TP same observed candle, missing interval while open, unresolved terminal gap, inter-year gaps and DST. Prefix-invariance of all decisions prior to cutoff. Separate source M5 comparison; no hidden aggregation.
- Test source/manifest/hash mismatch fail closed. Source verification, scenario modeling and strategy edge are distinct gates. No actual historical market-hours/holiday certification and no exhaustive M5 missing-run re-query. No economic calendar/news data used.
- This contract is a research decision, not a change to the operational bot. Any disagreement with pinned live behavior is explicitly documented in parity and execution tests, not silently corrected in the baseline.
