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
28 February 2024. Missing PCE date candidate: 23 December 2025.
Missing source codes **must not** be interpreted as absence of news.

## Separate EUR/Eurostat identification constraint

MT5 `source_currency=EUR` includes country-specific national CPI/HICP data.
The national HICP event IDs `250…` (France), `276…` (Germany), `380…`
(Italy), `724…` (Spain) must not be equated with euro-area HICP.
The distinct `999030…` event IDs are the starting point for euro-area CPI
verification; Eurostat officially uses the `Europe/Luxembourg` calendar time
zone (CET/CEST) and release schedules typically at 11:00 local time.
Independent Eurostat date/identity matching remains to be implemented.

The GitHub Actions original-source archive and its report will be noted
only after they have completed successfully. P0-03 remains **OPEN**.
