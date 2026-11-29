# Category 30.2 — MT5 economic-calendar feasibility pilot

**Status: research preflight, not historical data collection or validated backtest.**

## Scope and rationale

- EUR/USD M15 historical replay continues to use **OANDA** Bid/Ask price data.
- MT5 is evaluated **only** as a possible USD/EUR historical economic-calendar source.
- No strategy parameters, live news flags, OANDA credentials, risk controls,
  broker writes, backtest eligibility gates, or earlier tests are changed.
- The independently published `CalendarCSVForDates.mq5` at
  `https://www.mql5.com/en/code/52977` was examined. Its public default scope
  is a fixed enum (day, week, month, quarter, year, ALL), not explicit
  start/end dates. Its `ALL` option can also time out on first retrieval.
  We therefore do **not** vendor or execute that third-party source; the
  isolated `research/mt5_calendar/AlginCalendarPilot.mq5` uses the official
  `CalendarValueHistory` read API with an explicit **one-month maximum**.

## Current preflight

`.github/workflows/category30-mt5-calendar-pilot.yml`:

1. Offline Python regression tests verify export schema, completion marker,
   UTC uncertainty, bounded timestamps, duplicate events and both currencies.
2. On an explicit push to the isolated research branch, a Windows runner
   downloads the MetaQuotes installer from the vendor's documented URL,
   verifies its Windows Authenticode signature, records SHA-256, installs
   MT5 via the officially documented `/auto` mode and compiles **our**
   read-only MQL5 pilot with the official `metaeditor64.exe /compile:` CLI.
3. This is a **compile-only** preflight. It does **not** launch the terminal,
   connect an account, query calendar history, or claim data completeness.

The MQL5 pilot refuses disconnected sessions, accepts only 2023–2026 windows
of at most 32 days, asks for USD and EUR, and marks output complete only if
both queries and event metadata lookups succeed. It never sends orders.
Output goes to MT5's `FILE_COMMON` area as
`algin_mt5_calendar_raw.csv` plus `algin_mt5_calendar.complete`. Existing
files are not overwritten. The exported `server_time` field is **not UTC**.

## Timestamp decision: UTC is the target, not an input assumption

MetaQuotes officially documents `CalendarValueHistory` times in the **trade
server's clock**, with potential historical daylight-saving changes.
Do not convert using the current offset, the runner's timezone, the OANDA
clock, or an assumed fixed `UTC+2`/`UTC+3`.

Future steps, only after preflight succeeds and source access is authorized:

1. Run one-month USD/EUR MT5 export on an **isolated demo connection**;
   never reuse OANDA credentials as MT5 credentials.
2. Validate raw bytes, marker, schema, date bounds, currency inventory,
   duplicates and source hash with `analytics.mt5_calendar_raw_probe`.
3. Independently establish historic trade-server UTC offsets, particularly
   for U.S./European DST mismatch weeks. Cross-check all major NFP/CPI/FOMC
   events against BLS/Fed source dates and exact release times, as well as
   important ECB/Eurostat events before treating their windows as verified.
4. Expand to monthly windows from 2023-01 through the chosen end date; ensure
   adjacent windows do not lose or duplicate releases at boundaries.
5. Preserve raw exports, hashes, account/server metadata without secrets,
   source provenance, offset evidence and validation artifacts. Permit
   `NEWS_CLEAR` only where full source coverage can be attested.

An MT5 snapshot retrieved today is **not** proof of what the historical bot
would have known then (scheduled-event edits and impact classifications can
change). Unknown coverage or uncertain timing remains `NEWS_UNKNOWN`; this
preflight never grants permission for net P/L claims.

## Offline validation (after a future MT5 demo export)

```bash
python -m analytics.mt5_calendar_raw_probe \
  --csv algin_mt5_calendar_raw.csv \
  --marker algin_mt5_calendar.complete \
  --from-server '2023.01.01 00:00:00' \
  --to-server '2023.02.01 00:00:00' \
  --output mt5-calendar-validation.json
```

Only a successful raw-validation result is produced; its flags explicitly
remain `historical_server_to_utc_offsets_verified=false`,
`historical_eur_usd_news_completeness_attested=false`, and
`net_pnl_backtest_permitted=false`.

## Primary documentation

- `https://www.mql5.com/en/docs/calendar/calendarvaluehistory`
- `https://www.mql5.com/en/docs/constants/structures/mqlcalendar`
- `https://www.metatrader5.com/en/terminal/help/start_advanced/installation`
- `https://www.metatrader5.com/en/metaeditor/help/beginning/integration_ide`
- `https://www.metatrader5.com/en/terminal/help/start_advanced/start`

