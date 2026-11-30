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

## First successful primary-source archive — 30 November 2026

- Original collection and comparison workflow:
  https://github.com/petabytedesigner/Algin/actions/runs/46441928203
- All **2/2 jobs passed**, including **84** offline regression tests.
- Archive: https://github.com/petabytedesigner/Algin/actions/runs/46441928203/artifacts/15388944505
- GitHub original archive ZIP SHA-256:
  `ff86d4893f8537eab9ceeb4128d5326bd6acbec4ba39ecef441b531ac9c747f0`.
- Internal original manifest SHA-256:
  `3adfc1539e9d9c1ece253fdbd85efee39a612db1a7522781019b1a50698d1aa7`.
- ECB 2022 timing notice SHA-256:
  `5629fcc792d97fe701d47395be96482356207204a56a8ff36ab5703491eb82d2`.
- Report observed **93/93** schedule-relative +7,200-second differences
  (31 official dates × three MT5 rate-decision codes). No missing, duplicate,
  non-exact or irregular values among these codes.
- Official archive expires **30 December 2026**. No extra copies of the
  26,518-event MT5 historical source are produced.

A second **independent offline replay** pinned the above original ECB
manifest SHA-256, verified every individual HTML SHA and compared the same
unchanged MT5 source **without fetching ECB again**. It also completed
**2/2 GitHub Actions jobs successfully**, including 84 focused tests:

- Independent reproducibility run:
  https://github.com/petabytedesigner/Algin/actions/runs/46442279371
- Compact derived report:
  https://github.com/petabytedesigner/Algin/actions/runs/46442279371/artifacts/15390076333
- Verified report ZIP SHA-256:
  `25da93dd6defa3be3b03e599026a8b79b7d7615752a7b67b510252bbb506913a`.
- Original-archive manifest SHA-256 verification passed; independent report
  reproduced exactly **31 original ECB dates, 93/93 scheduled +7,200-second
  comparisons** with zero unresolved rate-code observations.
- Derived report expires **30 December 2026**.

This establishes strong evidence of **historical scheduled-clock
consistency**, not the exact real-world publication timestamp. Event-family
UTC calibration, full economic-calendar coverage and historical as-known-then
semantics remain **unverified**; Category 30 P0-03 stays **OPEN**.
