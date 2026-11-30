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

## Successful original-source investigation — 30 November 2026

- GitHub Actions run: https://github.com/petabytedesigner/Algin/actions/runs/46462187530
- **2/2 jobs successful**, 90 focused offline regression tests.
- 90 original BEA HTML release pages preserved (45 GDP, 45 PCE), including
  3 already independently archived samples from the old pilot.
- Complete original HTML archive artifact:
  https://github.com/petabytedesigner/Algin/actions/runs/46462187530/artifacts/15397898914
- GitHub ZIP SHA-256:
  `17d86381c45dddffdcd0bbdce1db004059c499e099bfeb17d3c87792f150da8d`.
- Exact original archive-manifest SHA-256:
  `00e21bcc543b1aa9d374147d4c95d03c81b6dfd0667ed499fc7df3a4a7b3f576`.
- Archive expiry **30 December 2026**.

Source-pinned official release outcome:

| BEA vs MT5 primary code | Count |
| --- | ---: |
| Observed MT5 server − official UTC = +7,200 s | 82 |
| Observed MT5 server − official UTC = +3,600 s | 2 |
| Observed MT5 server − official UTC = 0 s | 2 |
| Official BEA release, missing MT5 primary code | 3 |
| Official BEA article, original embargo clock unverified | 1 |

The two +1h PCE anomalies were **26 January and 29 February 2024**.
The zero-hour PCE anomalies were **30 July and 26 August 2026**.
Each entry retains the exact official article SHA, official embargo UTC,
original MT5 value identity and unchanged MT5 server time. The 23 December
2025 Data Update is explicitly unknown-clock; it is not assigned any hour.

A separate **offline replay workflow** pinned the exact complete BEA manifest
SHA-256, re-verified all 90 original articles and the same original MT5
source, and completed with **2/2 successful jobs, 91 offline tests**:

- Independent replay:
  https://github.com/petabytedesigner/Algin/actions/runs/46462683110
- Compact derived report artifact:
  https://github.com/petabytedesigner/Algin/actions/runs/46462683110/artifacts/15399566612
- GitHub compact report ZIP digest:
  `sha256:4b93ac9396407e3b4a2eb43061a7a04bbb9577defdf52db601878b40791b285f`.
- The independently generated report bytes were **exactly identical** to
  the first run's derived JSON (SHA-256
  `fcfc4ed679aabc7a4e72e74927cb75a4d06c003a974db538b043a2b628820420`).
- Compact report artifact expiry: **30 December 2026**.

The observed non-+2h cases conclusively prohibit a blanket MT5 `-2h`
normalization. Full USD/EUR calendar completeness and historical
point-in-time event availability are still unverified. P0-03 remains **OPEN**.
