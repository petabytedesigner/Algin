# Category 30 P0-03 — original Eurostat HICP article and scheduled-clock audit

**Result: 92/92 original Eurostat publication dates and phases attested.**
All 46 reference months have one original **FLASH** and one original **FINAL**
release. The comparison of unchanged MT5 server times with the **scheduled**
11:00 Europe/Luxembourg Eurostat publication clock yields **92 × +7,200 s**.

**Not a historical news-filter authorization. P0-03 remains OPEN.** Actual
per-release publication instants, advance schedule knowledge, the exact
statistical meaning of MT5 country `999`, and completeness across all
EUR/USD macroeconomic events are not independently attested.

## Immutable source lineage

| Source / artifact | Provenance |
| --- | --- |
| Frozen original MT5 historical raw CSV | Actions run `46424117276` (26,518 original rows), SHA-256 `a9b48206cad34e049822dcb7ebdb36b390d8332eb1f2a90c8c9defc90968e8e9` |
| Original MT5 EU CPI 92-date identity report | Actions run `46554123808`, report SHA-256 `04656399cc82fb1712a6c256caed3e981956459e77d281045216b529eb77156b` |
| Four first official HTML article snapshots | Actions run `46710381551`, artifact `15523595366`; byte-pinned in `analytics/mt5_calendar_eurostat_full_audit.py` |
| 92 full official Eurostat HTML articles, preserving original bytes | [Successful Actions run `46711701323`](https://github.com/petabytedesigner/Algin/actions/runs/46711701323), [artifact `15523227818`](https://github.com/petabytedesigner/Algin/actions/runs/46711701323/artifacts/15523227818) |
| Complete original HTML manifest SHA-256 | `92740a90916ca8005b8234bd01ef256a6403cc10a79199bd812029162a894315` |
| Derived report SHA-256 | `6ce2e226fa9cc93e4c5ddb7706d012ac112a5d45e8657eef5d9f9f1a44e4df65` |

The full HTML archive artifact expires **31 December 2026**. Its 92
per-article SHA hashes and exact article metadata live in the original
manifest; preserve or renew the archive before the retention date if
long-term source replay is required.

**Second independent GitHub Actions replay:**
[run `46713624895`](https://github.com/petabytedesigner/Algin/actions/runs/46713624895)
completed **2/2 jobs successfully**, with **107** focused historical
regression tests. The offline job downloaded the previous archived 92
articles, SHA-pinned the source and full manifests, verified every original
page, and regenerated the **exact byte-identical** derived JSON digest
`6ce2e226fa9cc93e4c5ddb7706d012ac112a5d45e8657eef5d9f9f1a44e4df65`.
Its compact artifact is
[ID `15521708721`](https://github.com/petabytedesigner/Algin/actions/runs/46713624895/artifacts/15521708721).

## Source-specific result (published dates January 2023–October 2026)

| Assertion | Observation |
| --- | ---: |
| Original Eurostat publications in the frozen MT5 date-candidate set | 92 |
| Independently parsed original FLASH releases | 46 |
| Independently parsed original FINAL releases | 46 |
| Distinct reference months (December 2022–September 2026) | 46 |
| Reference months with a valid FLASH/FINAL pair | 46 |
| MT5 original server timestamp − Eurostat **scheduled** UTC = +7,200 s | 92 |
| Other observed offsets for these 92 release dates | 0 |

Each original article was retrieved from an `ec.europa.eu` Euro indicators
release page and authenticated by its original publication date, product
code, euro-area inflation headline, publication phase and reference month.
Four pre-archived HTML pages were verified against their independent original
SHA-256 and reused without re-downloading. All 92 exact HTML snapshots and
hashes were archived. The full source manifest and resulting report were
independently replayed offline and reproduced **byte-identical** report SHA.

**Clock provenance:** Eurostat's official
[HICP Methodological Manual 2024](https://ec.europa.eu/eurostat/documents/3859598/18594110/KS-GQ-24-003-EN-N.pdf)
(p. 344) establishes **11:00 CET/CEST** as the scheduled release time;
Eurostat's [Euro-indicators calendar](https://ec.europa.eu/eurostat/news/euro-indicators/release-calendar)
uses **Europe/Luxembourg**. Historical DST was applied with the IANA
`Europe/Luxembourg` timezone; the original MT5 `server_time` values were
**never overwritten or normalized**.

The 92 `+2h` observations support **only this matched Eurostat HICP
publication family and the scheduled clock**. Other official checks in this
same Category 30 have documented +1h and 0h anomalies for unrelated MT5
USD indicators. A global MT5 `−2h` rule remains explicitly forbidden.

## Limitations and remaining gates

1. **Scheduled versus actual:** The official HICP manual establishes the
   scheduled release hour; it does not establish independently the *actual
   publication timestamp* for every historical HTML page. Record it as
   scheduled, never actual.
2. **Publication identity versus statistical series identity:** MT5
   `999030013` uses the MT5 country code `999` (European Union). Original
   Eurostat article date/phase agreement does not prove this field's
   *numerical CPI definition* is the exact euro-area HICP aggregate.
3. **Selection bias:** The 92 original official pages were located through
   frozen MT5 date candidates. The 46 complete official phase pairs are
   verified, but a separately sourced **exhaustive official historical
   release-calendar index** is still needed to rule out omitted releases.
4. **Point-in-time availability:** Correct retrospective release dates do
   not prove that the same advance schedule was known before each simulated
   decision. Historical initial announcements and revisions remain open.
5. **Complete EUR/USD economics:** National HICP, ECB and remaining EUR/USD
   high-impact events are not covered by this Eurostat headline phase audit.
   P0-03 cannot be closed solely by this result.

The news filter remains disabled for historical backtest, trade execution
and live use. No OANDA settings, strategy, risk, execution code, historical
prices or `main` branch were changed by this research.
