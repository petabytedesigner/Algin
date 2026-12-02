# Category 30 / pre-backtest 02 — weekly US release evidence V3

Targets 200 EIA Crude Oil Stocks Change and 193 Initial Jobless Claims rows left unmatched in pinned V2. DOL: request the date-specific original press release PDF, validate the title, embargo date, weekday, time and Eastern zone; retain PDF and hash. The embargo is not actual publication telemetry. EIA: require release-date presence in the official WPSR archive and use only the standard Wednesday release clock or an explicit exception in the schedule; older non-Wednesday clocks without a dated exception remain unknown. The October 19, 2023 EIA notice explicitly postponed November 8 release to November 15; the original MT5 row is preserved, not shifted to a different day. ALFRED is supplementary revision date inventory, never independent exact release proof. No fabricated timestamps, no universal offset; negative, unsupported or ambiguous offsets remain unmatched. Sources are fetched with bounded GETs, paced per year, no blind retries. If an HTTP 429 occurs, remaining DOL requests in that shard stop and receive a status. Source errors do not grant clearance. Keep all original fields and V2 references unchanged; produce separate V3, observations and summary; historical availability and live/baseline gates remain false. Original price cutoff unchanged.

## Execution and acceptance evidence — 2026-12-02

- [Collection and regression run 46974684436](https://github.com/petabytedesigner/Algin/actions/runs/46974684436): 135/135 regression tests passed, EIA source collection and all four DOL shards succeeded; final audit failed because pdftotext was absent from the runner. All 193 DOL date-specific PDF downloads succeeded (52, 52, 46, 43 by year). EIA archive, schedule and postponement notice downloaded; supplemental ALFRED request returned NETWORK_ERROR.
- [Frozen replay 46975436223](https://github.com/petabytedesigner/Algin/actions/runs/46975436223): success after adding explicit signed Ubuntu poppler-utils installation. Reused the original evidence artifacts without further requests to DOL/EIA.
- [Final V3 artifact 15657767170](https://github.com/petabytedesigner/Algin/actions/runs/46975436223/artifacts/15657767170), expires 2027-03-02. ZIP SHA-256: `14bbf588c12a6c21b2c03db7e0a22d0f7aadef89d6c9f6eee287b55cdcba5b18`; ledger SHA-256: `cbe6bd13c44acd82eb049d47eb59bd1f560ab8ae001e2ff1dcdfa8ddf882800c`.
- Independent local check verified archive digest and ledger digest, every field of every original CSV row (26,518 unique IDs), all 971 V2 reference-bearing records unchanged, all authorization flags false.

| Family | Target | Added references | Unresolved |
|---|---:|---:|---:|
| DOL initial claims | 193 | 192 date-specific official embargo references | 1 |
| EIA crude stocks | 200 | 166 archive date plus schedule candidates | 34 |
| Total | 393 | 358 | 35 |

DOL 179 references +7200 seconds, 13 zero; EIA 166 references +7200 seconds. DOL ID 181702 on 2023-04-06 failed embargo-header parser; retain UNKNOWN without guessing. EIA 25 older holiday clocks unproven, six clock disagreements, two dates absent from archive (2025-12-24, 2025-12-30), one explicitly postponed (2023-11-08). EIA archive has 199 dates; 2025-12-29 and 2025-12-31 have no matching MT5 row. These are not news-free dates. ALFRED date completeness remains unproven.

| High-impact ledger V3 status | Count |
|---|---:|
| Earlier direct source references | 361 |
| New date-specific DOL embargo references | 192 |
| Publication family / schedule candidates | 670 |
| Unknown | 1267 |
| Total | 2490 |

Point-in-time availability, missing event inventory and actual release timing remain unproven. The ledger is research-only; P0-03 / category 02 acceptance remains NO-GO. No changes to strategy, risk, production configuration, main, or price window. New archives must be incorporated into the private evidence backup before expiry; not publicly redistributed.
