# Category 30 P0-03 — full-history MT5/BLS UTC anchor audit

Status: **independent clock investigation, research only**. This stage is
not a universal UTC conversion and does not permit historical news filtering
or realistic net P/L backtesting.

## Source contracts

1. Original full MT5 USD/EUR raw CSV from GitHub Actions run `46424117276`;
   exact SHA-256:
   `a9b48206cad34e049822dcb7ebdb36b390d8332eb1f2a90c8c9defc90968e8e9`.
   The full source manifest, 16 quarterly manifests and the original raw
   trade-server clocks remain unchanged.
2. Original separately archived US BLS 2023–2026 publication schedules
   from Actions run `45976376065`, with exact snapshots:
   - 2023: `2d270d7a69254aa6884a48f3fc92d5da5c4ead0bc34899f50657194790c648aa`
   - 2024: `12cc7630f721914af33fff1650f2d98bd4b2d8b0b4651c6068a20d99602ce869`
   - 2025: `06d24544c67e6e244455e47995672022201f515e77cdc55b85fdb1e2ca395be1`
   - 2026: `eb3610c58bbc1dedd252addf99f5d218c524be6330bc46daf6de72760640d19e`
3. Existing `analytics.historical_official_bls_probe.parse_bls_year` derives
   official UTC instants via `America/New_York` and historic DST; BLS is a
   **clock reference only**, never a substitute for the MT5 source calendar.

## Audit rules

- Compare only distinct, dated BLS NFP/CPI/PPI publications with the exact
  MT5 event codes `nonfarm-payrolls`, `consumer-price-index-mm` and
  `producer-price-index-mm`, respectively. Only MT5 `time_mode_code=0`
  permits an exact anchor match.
- A missing expected code remains `EXPECTED_MT5_CODE_ABSENT`, even if other
  CPI variants exist on the same day. Never automatically promote the generic
  `consumer-price-index` code to CPI m/m.
- Every anchor records its original MT5 server time, exact BLS UTC timestamp,
  event identity, observed signed difference and original source digests.
- Report the BLS anchor offset observations for each month; even agreement
  on multiple BLS dates does **not** attest a universal monthly timezone
  offset for all 26,518 MT5 events.
- For CPI publication dates, retain all source codes beginning with
  `consumer-price-index` and their distinct server clocks as an inventory,
  **not** an assertion that these rows share a certified release identity.
- Reject missing/altered source SHA-256, missing BLS years, duplicated exact
  official dates/codes, reused source identities and invalid time modes.
- Produce only an offline JSON evidence artifact. No write access to OANDA,
  no MT5 account credentials, no live news or replay modifications.

## Independently verified result — 30 November 2026

- GitHub Actions: https://github.com/petabytedesigner/Algin/actions/runs/46426402170
- **2/2 jobs successful**: 68 focused offline regression checks, followed by
  a separate Ubuntu runner restoring the exact original MT5 calendar and
  four BLS snapshots from their previously verified Actions artifacts.
- Exact source code commit: `a4a19b61204f4f19f6ddf3aeb1dc715aacbede05`.
- Original full BLS/MT5 clock-audit JSON evidence artifact:
  https://github.com/petabytedesigner/Algin/actions/runs/46426402170/artifacts/15380582967
- Artifact digest reported by GitHub:
  `sha256:33b7ce89aa958e8600fa10cdfbef9a4064b3889251166bf65251773cba3eb903`.
- Artifact retention expiry reported by GitHub: **28 February 2027**.

The independent runner reproduced the preliminary observation exactly.

From Jan 2023 through Oct 2026, the previously archived BLS schedule
contains 135 matching NFP/CPI/PPI release-date candidates. The source
correlation found:

| Result | BLS release count |
| --- | ---: |
| MT5 server minus official UTC = +2 hours | 129 |
| MT5 server minus official UTC = +1 hour | 2 |
| MT5 server minus official UTC = 0 hours | 3 |
| Exact expected MT5 event code absent | 1 |

The +1h events were 20 and 25 November 2025 (NFP and PPI). The zero-hour
events were CPI m/m on 14 July, 12 August and 11 September 2026. For these
three 2026 dates, several other CPI-related source codes in the *same raw
calendar and on the same day* used 14:30 server clock while CPI m/m used
12:30. This proves that even a single-month or single-date +2h conversion
is not justified for **all** events by the available evidence.

On 18 December 2025 the `consumer-price-index-mm` code was absent, whereas
the different generic CPI and Core CPI codes were present. They are not
silently substituted for that exact expected code.

## Remaining P0-03 work

This BLS subset cannot certify timing for the other USD event codes or EUR
releases. The next clock-identity gate must investigate event-family
disagreements and check independent EUR primary publication times. Each
unresolved release must remain `UNKNOWN`; no blanket conversion or fabricated
news-clear day is permitted. Full `NewsFilter` integration is later P0-04.
