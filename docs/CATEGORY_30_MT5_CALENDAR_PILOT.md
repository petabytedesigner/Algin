# Category 30.2 — MT5 economic-calendar feasibility pilot

**Status: one-month read-only Demo retrieval trial; no validated historical backtest.**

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

## Research workflow

`.github/workflows/category30-mt5-calendar-pilot.yml`:

1. Offline Python regression tests verify export schema, completion marker,
   UTC uncertainty, bounded timestamps, duplicate events and both currencies.
2. On an explicit push to the isolated research branch, a Windows runner
   downloads the MetaQuotes installer from the vendor's documented URL,
   verifies its Windows Authenticode signature, records SHA-256, installs
   MT5 via the officially documented `/auto` mode and compiles **our**
   read-only MQL5 pilot with the official `metaeditor64.exe /compile:` CLI.
3. After successful compilation, the Windows job launches the terminal in
   portable mode with an explicitly authorized, **Demo-only Investor** account
   configuration at `research/mt5_calendar/demo_connection.ini`. Its password is
   intentionally in this public research branch at the account owner's request;
   the account must never be used for real trading. The main trading password is
   never used. Automated trading and DLL imports remain disabled.
4. The startup script attempts **2023-01-01 through 2023-02-01** for both
   USD and EUR. A complete export is independently checked by the Python
   validator and attached to the workflow run as research evidence. A missing
   CSV/marker, bad schema, login failure or terminal shutdown **fails the job**;
   no fabricated or empty fallback is permitted. Runner-side config is removed
   after the process finishes or times out.
   The completion marker uses exact UTF-8 bytes in binary mode, and the runner
   waits for the full marker rather than merely for a file to appear. Raw files
   remain in diagnostic artifacts even if schema validation fails.
5. A **separate UTC cross-check job** automatically downloads the **original
   BLS 2023 HTML snapshot** previously retrieved in the successful ALGIN
   official-calendar [Actions run 45976376065](https://github.com/petabytedesigner/Algin/actions/runs/45976376065).
   A new direct BLS HTTP request returned 403 in a hosted runner, so the
   code reuses the original official evidence instead of misreporting no news.
   The archive is downloaded read-only via GitHub Actions and checked against
   its independently recorded SHA-256
   `2d270d7a69254aa6884a48f3fc92d5da5c4ead0bc34899f50657194790c648aa`.
   This reuses the existing validated
   BLS parser and its `America/New_York` historical DST conversion. It matches
   four exact MT5 USD event codes (NFP, CPI m/m, PPI m/m, ECI q/q) against
   independently published BLS dates/times from January 2023. All four offsets
   must agree or UTC calibration fails closed. The BLS raw HTML snapshot and
   its SHA-256, matched anchors, candidate UTC CSV and report are retained as
   independent artifacts. No paid timezone API or MT5 write operation is used.
   The upstream archived artifact has a finite retention window; its contents
   must be preserved with provenance for longer-term research.

This answers the *historical* UTC question by an authenticated GitHub artifact
request for a previously downloaded official source, not by
reading the current clock. A single month with matching official BLS anchors
is not enough to certify the entire broker's 2023–2026 timezone/DST policy.
Only precisely timed rows receive candidate UTC values; untimed/estimated
rows receive empty UTC. The research CSV is **not** connected to the production
news filter or to backtest returns.

## Next research stage: 2023 cross-DST anchors

`AlginCalendarDstProbe.mq5` independently requests **eight single-day windows**
around spring and autumn 2023 releases (March 10/14/15, April 7, October
6/12, November 3/14). It uses the same read-only Demo constraints and
separately named raw CSV/marker. The `analytics.mt5_calendar_dst_probe` gate
matches exact MT5 event codes to dated releases in the pinned official BLS
2023 snapshot, then records the server-minus-UTC offset for each day.

Neither US nor European DST behavior is hard-coded as the broker's timezone
rule: conflicting or unexpected offsets must remain visible. This probe does
not establish exact DST transition instants or certify 2024–2026. A full
calendar download is deferred until this evidence is reviewed.

### Observed 2023 result — 29 November 2026

The actual [GitHub Actions run 46298892073](https://github.com/petabytedesigner/Algin/actions/runs/46298892073)
successfully compiled the bounded MQL5 exporter and matched **all eight**
historic MT5 anchors to independently archived BLS release instants. The
measured `MT5 server time − official UTC` difference was **+7200 seconds** on
March 10, 14 and 15; April 7; October 6 and 12; and November 3 and 14, 2023.

This is an important empirical finding, but it does **not** establish whether
MetaQuotes-Demo uses a permanently fixed UTC+2 calendar, or retrospectively
expresses calendar events using the server offset at retrieval time. Either
mechanism is consistent with this single November 2026 observation. In
particular, do **not** assume UTC+3 for summer calendar events, and do **not**
use this sample to normalize all 2023–2026 economic releases. The next gates
must cover cross-year anchors, source-time semantics and source completeness
before any backtest news filtering is permitted.

## Cross-year research gate — 2024 through 2026

`AlginCalendarCrossYearProbe.mq5` extends the bounded read-only design by
selecting **20 separate one-day windows** with archived official BLS release
dates in 2024, 2025 and 2026. Dates cover winter, March before/after the US
DST change, April, October and November. Exceptionally rescheduled 2025 BLS
dates are preserved as published, rather than assuming usual calendar days.

The independent `analytics.mt5_calendar_crossyear_probe` requires all twenty
MT5 events to have exact matching BLS release dates/types, checks the original
2024–2026 BLS HTML snapshots from archived GitHub Actions evidence using
pinned SHA-256 hashes, and reports the observed offsets without assuming a
fixed or DST-adjusted server timezone. A missing, duplicated or mistimed
event fails the gate; no apparent gap is treated as ``no news``.

Even successful cross-year anchors would not prove point-in-time historic
calendar availability, every EUR/USD release, or the broker's entire timezone
transition policy. Full monthly collection remains a separate controlled stage.

The first 2024–2026 trial stopped at the official 4 April 2025 Employment
Situation date: MT5 returned **zero USD calendar entries** with no API error
after ten earlier distinct one-day queries. Spacing these twenty requests
out did not solve it: subsequent uncached dates also returned zero/error 0.
This was **not** evidence of no news or an absent historical feed. The
[random-access diagnostic run 46300904493](https://github.com/petabytedesigner/Algin/actions/runs/46300904493)
queried **10 November 2026** and **4 April 2025 first**, obtaining respectively
**18** and **26** USD calendar values (`error=0`); cached windows remained
accessible even when later uncached queries returned zero. This suggests an
*empirical per-script/session distinct-window request exhaustion*, not a
documented API quota or a proven server mechanism.

The follow-up partitions the 20 anchored days into **four separate MT5 script
launches with five one-day windows each**. Each has a distinct compiled MQL5
name, own CSV and exact-byte completion sentinel; partial data never receive
a sentinel. Python independently requires all four markers, strict schemas,
exact five-day ordering and identity, then runs the unchanged 20-release BLS
correlation on a merged *research-only* copy. A missing batch, duplicate,
wrong date or unmarked partial export fails closed. Whether separate launches
overcome the observed API behavior is determined **only** by an actual green
GitHub Actions run, not inferred from these safeguards.

### Verified four-batch result — 29 November 2026

[GitHub Actions run 46301355256](https://github.com/petabytedesigner/Algin/actions/runs/46301355256)
finished **all three jobs successfully**. Four independent five-window MT5
exports each carried its exact completion marker. The independent Ubuntu
stage merged exactly **20/20** records and correlated each with the pinned
2024, 2025 and 2026 official BLS publication schedule. The verified UTC
report is preserved as the `category30-mt5-utc-anchors-46301355256` artifact.

**Observed offsets:** 19 anchors had `server time − official UTC = +7200 s`.
One exceptional **20 November 2025** NFP release (BLS *Employment Situation
for September 2025*, officially 08:30 EST / 13:30 UTC) was **+3600 s**:
the MT5 event was stamped `2025.11.20 14:30:00` in server clock. This is
measured from the raw MT5 event against the BLS snapshot; the cause is **not
yet established**. Neither a universal UTC+2 assumption nor a blind calendar
conversion is defensible. The analysis now explicitly reports mixed offsets
and includes a corresponding blocking reason, without treating every DST
offset change as an inherent error.

The 20 sampled releases **do not establish full historical completeness**,
timestamp semantics for other events, or point-in-time publication histories.
The live news filter and historical P/L backtest must **remain disabled** until
the timezone anomaly, collection completeness and as-known-then semantics are
addressed in separate acceptance gates.

### Targeted November–December 2025 anomaly investigation

The separate read-only workflow
[`category30-mt5-nov2025-anomaly.yml`](../.github/workflows/category30-mt5-nov2025-anomaly.yml)
is isolated from the established 20-anchor gate. Its
[verified GitHub Actions run 46304619968](https://github.com/petabytedesigner/Algin/actions/runs/46304619968)
completed all three jobs and independently matched five BLS publication dates
to a fresh MetaQuotes-Demo snapshot. It preserved both the full five-day
query-status evidence and the pinned official-source comparison artifact.

| Official BLS release | MT5 expected code | MT5 server minus official UTC |
| --- | --- | --- |
| 24 Oct 2025 CPI | `consumer-price-index-mm` | +2 hours |
| 20 Nov 2025 NFP | `nonfarm-payrolls` | **+1 hour** |
| 25 Nov 2025 PPI | `producer-price-index-mm` | **+1 hour** |
| 16 Dec 2025 NFP | `nonfarm-payrolls` | +2 hours |
| 18 Dec 2025 CPI | `consumer-price-index-mm` | **Expected code absent** |

On 18 December MT5 returned **26 USD event values**, but none matched the
specified CPI m/m code. The MQL5 exporter explicitly reported
`CODE_ABSENT_FROM_NONEMPTY_DAY`, with **no invented event ID or timestamp**.
This does **not** establish that there was no CPI publication. The subsequent
[successful full-code inventory run 46304933717](https://github.com/petabytedesigner/Algin/actions/runs/46304933717)
preserved all **26 source event codes** for that day in the independently
verified JSON report. They include `consumer-price-index`,
`consumer-price-index-yy`, `consumer-price-index-nsa` and related Core CPI
variants, while **`consumer-price-index-mm` remains absent**. This is a
concrete event-code compatibility issue in the sampled historical feed, not
proof that the CPI news event itself was missing. Matching by an assumed
replacement code would still require verifying the alternate event's title,
measurement, exact time and identity; no automatic alias has been introduced.
The official BLS calendar confirms publication at 08:30 EST (13:30 UTC).

The subsequent [seven-candidate metadata audit in GitHub Actions
46314512162](https://github.com/petabytedesigner/Algin/actions/runs/46314512162)
verified the raw **event IDs, event names, MT5 time modes and server-clock
stamps** against the 26-code source inventory and pinned official BLS date.
Six MT5 events were stamped **15:30 server time**: `CPI y/y`, `Core CPI y/y`,
`CPI n.s.a.`, `Core CPI`, **`CPI`** (code `consumer-price-index`), and
`Core CPI n.s.a.`. Their clock is 7200 seconds ahead of the BLS 13:30 UTC
release instant. A seventh, **`Cleveland Fed Median CPI m/m`**, was stamped
**18:00 server time** and must **not** be conflated with the BLS 08:30 CPI
publication. The independent validator records each actual timestamp, even
when it differs by a non-whole-hour amount from the official BLS release;
this difference is **not** automatically a broker timezone offset.

**Still unverified:** the generic source code `consumer-price-index` is named
`CPI` and co-timed with the other six BLS CPI variants, but that alone does
not certify its quantitative equivalence to the historical
`consumer-price-index-mm` series. No replacement-code mapping is allowed
without independent metric/measurement validation. The research report
explicitly records `dec18_cpi_mm_alternative_identity_certified = false`.

Official BLS release headers also explicitly attest the 08:30 ET publication
times for the exceptional [20 November employment report](https://www.bls.gov/news.release/archives/empsit_11202025.htm)
and [25 November producer price report](https://www.bls.gov/news.release/archives/ppi_11252025.htm).
Their shared one-hour discrepancy is **reproducible across two different MT5
event codes**, rather than a single anomalous payroll event. The exact cause
remains unknown. A relationship with unusually rescheduled US releases is a
*hypothesis*, not an established platform rule.

**Acceptance consequence:** no universal MT5 server-to-UTC offset should be
applied to the 2023–2026 calendar; no missing expected code may silently mean
``no high-impact news``. Next research must verify metric identity for any
proposed alternative code, independently characterize historical clock
semantics, and establish source completeness before normalizing the full
USD/EUR calendar.

The Windows runner has no guaranteed interactive desktop. The launch and data
availability are empirical questions: the workflow is only successful when
it actually produces a complete, validated CSV, not simply when MT5 installs.
The MQL5 script waits up to 90 seconds for its explicitly expected Demo login
because MT5 starts scripts while the terminal may still be connecting.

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

Future steps, only after a successful bounded demo export:

1. Independently establish historic trade-server UTC offsets, particularly
   for U.S./European DST mismatch weeks. Cross-check all major NFP/CPI/FOMC
   events against BLS/Fed source dates and exact release times, as well as
   important ECB/Eurostat events before treating their windows as verified.
2. Expand to monthly windows from 2023-01 through the chosen end date; ensure
   adjacent windows do not lose or duplicate releases at boundaries.
3. Preserve raw exports, hashes, account/server metadata without secrets,
   source provenance, offset evidence and validation artifacts. Permit
   `NEWS_CLEAR` only where full source coverage can be attested.

An MT5 snapshot retrieved today is **not** proof of what the historical bot
would have known then (scheduled-event edits and impact classifications can
change). Unknown coverage or uncertain timing remains `NEWS_UNKNOWN`; this
preflight never grants permission for net P/L claims.

## Offline validation (also executed by the workflow after export)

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
- `https://www.bls.gov/schedule/2023/home.htm`
- `https://www.mql5.com/en/docs/constants/structures/mqlcalendar`
- `https://www.metatrader5.com/en/terminal/help/start_advanced/installation`
- `https://www.metatrader5.com/en/metaeditor/help/beginning/integration_ide`
- `https://www.metatrader5.com/en/terminal/help/start_advanced/start`

