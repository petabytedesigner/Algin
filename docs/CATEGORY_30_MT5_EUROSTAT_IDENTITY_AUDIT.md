# Category 30 P0-03 — Eurostat HICP identity and phase pilot

**Status: RESEARCH ONLY / P0-03 OPEN / backtest not approved.**

Scope is the original, frozen MT5 economic-calendar source of **26,518**
rows covering January 2023 through October 2026. Preserve the original
MT5 server timestamps; do not perform any universal UTC correction. The
price history and the live news-filtering implementation are out of scope.

## Original data provenance

- Source: GitHub Actions original MT5 history run `46424117276`.
- Original CSV SHA-256:
  `a9b48206cad34e049822dcb7ebdb36b390d8332eb1f2a90c8c9defc90968e8e9`.
- The complete source manifest requires all 16 quarters / 46 calendar
  months / 92 currency-month download windows, and explicitly states UTC
  normalization is not verified.
- The new audit can only accept this specific frozen original checksum; it
  does not call MT5 and does not change the underlying calendar.

## What the EUR category does **not** mean

The MQL5 [CalendarCountries](https://www.mql5.com/en/docs/calendar/calendarcountries)
reference describes country ID `999` as **European Union** (`EU`, currency
`EUR`). This is not an attestation that every MT5 event under this country
ID is a euro-area statistical product. Names such as *CPI y/y* cannot
establish equivalence to Eurostat's euro-area **HICP** on their own.

| Original MT5 ID / code | Rows | Classification |
| --- | ---: | --- |
| `999030013`, `consumer-price-index-yy` | 92 | EU-group CPI **candidate**, not certified euro-area HICP |
| `999030011`, `consumer-price-index-mm` | 92 | Same-day companion series; not a new independent release |
| `250010004`, `hicp-yy` | 93 | France, national HICP |
| `276010023`, `hicp-yy` | 93 | Germany, national HICP |
| `380010004`, `hicp-yy` | 93 | Italy, national HICP |
| `724010004`, `hicp-yy` | 90 | Spain, national HICP |

The original CPI y/y series has **92 distinct publication dates in 46
calendar months**. Calendar-month counts are **8 months with one**, **30
months with two**, and **8 months with three**. Neither exactly two events
per calendar month nor every `EUR` HICP row belonging to euro-area HICP is
a valid simplifying assumption. A flash estimate at the end of one month
and a complete HICP release in the following month refer to the **same
reference month**.

## Independent official Eurostat publication examples

These four genuine Eurostat articles are **independent date/phase
references**, not yet byte-pinned official articles nor a complete official
historical release inventory:

| Official publication | Phase | Underlying reference month | Primary Eurostat source |
| --- | --- | --- | --- |
| 6 Jan 2023 | Flash | Dec 2022 | [Eurostat flash](https://ec.europa.eu/eurostat/web/products-euro-indicators/w/2-06012023-ap) |
| 18 Jan 2023 | Final | Dec 2022 | [Eurostat complete release](https://ec.europa.eu/eurostat/web/products-euro-indicators/w/2-18012023-ap) |
| 2 Oct 2026 | Flash | Sep 2026 | [Eurostat flash](https://ec.europa.eu/eurostat/web/products-euro-indicators/w/2-02102026-ap) |
| 16 Oct 2026 | Final | Sep 2026 | [Eurostat complete release](https://ec.europa.eu/eurostat/web/products-euro-indicators/w/2-16102026-ap) |

All four dates appear in original MT5 `999030013` *and* `999030011`.
This is evidence for **coinciding dates**, not yet for unambiguous product
identity, historical time-of-day, or knowledge available at the time.
Eurostat's [release calendar](https://ec.europa.eu/eurostat/news/euro-indicators/release-calendar)
uses **Europe/Luxembourg (CET/CEST)** time, but the dates/phase alone
cannot prove a precise per-publication UTC clock. Treat historical
rescheduling and timezone transitions as unresolved until primary-source
evidence is collected and checked.

## Full primary-source audit now available

The four-date pilot has been followed by a successful **92-original-article**
Eurostat archive and scheduled-clock audit. Read
[the complete HICP evidence and limitations](CATEGORY_30_MT5_EUROSTAT_FULL_HICP_AUDIT.md)
before interpreting pilot-only flags in this document. The original pilot
did not by itself authorize UTC calibration or news filtering; the full
audit now attests all 46 flash/final reference-month pairs, with all 92
MT5 server clocks **+2h versus the independently documented scheduled
Eurostat publication UTC**. This is not proof of actual publication time.

## Audit gates and remaining work

The research-only Python module `analytics/mt5_calendar_eurostat_identity_audit.py`
requires exact original source SHA, exact code/ID pairs, preservation of
national series, valid original MT5 time mode, one primary event per date,
and unchanged same-day companion timestamps. Any contradiction fails closed.
The independently runnable GitHub workflow
`category30-mt5-eurostat-identity-audit.yml` replays it from the original
GitHub artifact with regression tests and saves only a compact report.

Beyond the now-complete 92-page original Eurostat date/phase audit, P0-03 still needs:

1. Independently establish whether any releases are absent from the
   MT5-derived 92-date candidate inventory; preserve every unmatched case.
2. Prove or explicitly separate the numerical identity of the `999` CPI
   series from the euro-area HICP statistic on the matching articles.
3. Keep the manually documented *scheduled* publication UTC distinct from
   historically attested *actual* release instants. Avoid guessed offsets.
4. Check whether an advance event schedule was genuinely available as of
   each simulated decision time. A retrospective calendar is not
   point-in-time evidence, even if its actual dates are correct.
5. Continue other uncovered EUR and USD events in the comprehensive
   news-calendar inventory. Until completeness and time correctness are
   attested, keep backtest news filtering disabled and P0-03 OPEN.
