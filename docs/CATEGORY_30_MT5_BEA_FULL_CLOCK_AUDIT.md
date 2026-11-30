# Category 30 P0-03 — full official BEA GDP/PCE clock investigation

Scope **research only**: BEA primary press releases and unchanged USD MT5
historical calendar, 2023 through October 2026. This is **not** an approved
news calendar or realistic backtest. News filtering remains disabled.

## Provenance

1. Original full MT5 USD/EUR source (26,518 rows) from GitHub Actions run
   `46424117276`, SHA-256
   `a9b48206cad34e049822dcb7ebdb36b390d8332eb1f2a90c8c9defc90968e8e9`.
2. Original 8 BEA GDP/PCE archive-index HTML pages, three separately archived
   original releases and accompanying SHA manifest from GitHub Actions run
   `45976376065`, artifact `category30-official-bea-45976376065`.
3. The earlier archived index contains **45 GDP and 45 PCE original official
   press-release links** in the frozen period. It must be authenticated byte
   for byte before requesting the remaining original pages. Three archived
   article snapshots must be reused, with their original SHA-256 hashes.
4. For each article, independently check original archive title/date versus
   the article's explicit official **EMBARGOED UNTIL RELEASE AT** publication
   time (EST/EDT). Use `America/New_York` historical DST before comparing to
   MT5's original, unmodified server clock.
5. Some original index entries are **nonstandard data updates**, not a regular
   embargo-timed GDP/PCE release. If a valid original article has no exact
   embargo timestamp, preserve the source HTML and its date, mark its clock
   `OFFICIAL_RELEASE_TIME_NOT_ATTESTED`, and do not invent 08:30 UTC/local.

## Critical event identity choices

- GDP original primary MT5 code: `gross-domestic-product-qq` (USD only).
- PCE original primary MT5 code: `pce-price-index-mm` (USD only).
- Other related GDP/PCE fields are intentionally **not** promoted to primary
  aliases; a day can carry both GDP and PCE, independently sourced.
- A missing code in MT5, even if BEA released official news that day, remains
  **unresolved**, never a news-free day.
- Wrong SHA, duplicated source identity, duplicate code/day and imprecise
  event time modes do not produce a fabricated offset.

## Preliminary immutable-index inventory

The earlier full MT5 source and BEA archived index give the following
**date-and-code inventory only**, before original article timestamps are
independently verified:

| Source product | Official date candidates | Exactly one matching MT5 USD primary code | Absent from MT5 USD primary code |
| --- | ---: | ---: | ---: |
| GDP | 45 | 42 | 3 |
| PCE | 45 | 44 | 1 |

Missing GDP date candidates: 5 December 2023, 25 January 2024 and
28 February 2024. Missing PCE date candidate: 23 December 2025. The latter
BEA article is a **Personal Income and Outlays Data Update** (September 2025)
and has no timestamp matching the explicitly required embargo format. It is
**not** assigned a default release hour. The full archive workflow preserves
it as an unknown-clock source rather than discarding it.
Missing source codes **must not** be interpreted as absence of news.

## Separate EUR/Eurostat identification constraint

MT5 `source_currency=EUR` includes country-specific national CPI/HICP data.
The national HICP event IDs `250…` (France), `276…` (Germany), `380…`
(Italy), `724…` (Spain) must not be equated with euro-area HICP.
The separate `999030…` event IDs belong to MT5 country ID `999`, which the
official MQL5 `CalendarCountries` documentation calls **European Union**;
this ID **must not be silently equated** with the euro-area HICP statistical
aggregate. The exact headline/event family and release phase require an
independent identity match against original Eurostat pages. Eurostat uses
the `Europe/Luxembourg` calendar timezone (CET/CEST), with statistical
news releases generally scheduled for 11:00 local time.
Independent Eurostat date/identity matching remains to be implemented.

The GitHub Actions original-source archive and its report will be noted
only after they have completed successfully. P0-03 remains **OPEN**.
