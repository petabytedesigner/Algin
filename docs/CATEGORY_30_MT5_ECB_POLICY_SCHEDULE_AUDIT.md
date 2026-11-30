# Category 30 P0-03 — original ECB rate-decision date and clock investigation

**Scope: research only.** Historical EUR monetary-policy rate announcements;
no live OANDA or news-filter changes, and no authorization to backtest.

## Original sources

- The existing, immutable full MT5 calendar (46 months, January 2023 through
  October 2026), SHA-256
  `a9b48206cad34e049822dcb7ebdb36b390d8332eb1f2a90c8c9defc90968e8e9`.
- **31 individual original ECB monetary-policy decision pages** (2023: 8;
  2024: 8; 2025: 8; 2026 through October: 7), each with an explicitly
  identified publication date and official ECB source URL.
- ECB's 27 June 2022 original announcement setting monetary-policy decision
  publication at **14:15 CET**, the separate press conference at **14:45
  CET** and publication of related materials at **15:00 CET**:
  https://www.ecb.europa.eu/press/pr/date/2022/html/ecb.pr220627~73acedf868.en.html

For each ECB page, the research workflow must acquire the **original HTML
bytes**, confirm the page title and date and preserve SHA-256 hashes.
The report may be audited offline against those exact bytes later.

## Specific controls

1. Compare only three rate-decision-related codes:
   `ecb-interest-rate-decision`, `ecb-deposit-rate-decision`,
   `ecb-marginal-lending-facility-rate-decision`.
2. Do **not** equate `ecb-monetary-policy-statement` with the rate decision.
   Also keep the ECB press conference independent; its scheduled start is
   later than the rate announcement.
3. For research only, translate *14:15 European central civil wall-clock*
   with `Europe/Berlin` into a **hypothetical scheduled UTC time**. The
   institutional shorthand "CET" is not independent proof of the summer
   UTC interpretation. The individual release pages authenticate **dates**,
   but do not necessarily attest the **actual publication second**.
4. Missing codes, duplicate code occurrences, source HTML changes and
   non-exact time modes are reported or rejected rather than corrected.
5. Never apply a universal `-2h` MT5 conversion. BLS earlier proved mixed
   offsets within some dates and among some CPI event families.

The GitHub Actions evidence must be checked before describing ECB release
correlation as independently verified. Event-family UTC calibration, full
economic-calendar coverage and historical as-known-then semantics remain
**unverified**; Category 30 P0-03 stays **OPEN**.
