# Category 30 P0-03 — final verification decision for frozen USD/EUR news history

**Verification work: completed as a reproducible evidence assessment.**
**Acceptance: NO-GO / FAIL.** This result is not a partial success rebranded as
a pass. No full historical-news filtering, realistic net-P/L backtest or
OANDA order activation is authorized by P0-03.

## Evidence source and immutable scope

Frozen original MT5 calendar from **January 2023 through October 2026**:
26,518 distinct raw rows, 46 months, 16 completed quarters and two currency
streams, USD and EUR. Original CSV SHA-256:
`a9b48206cad34e049822dcb7ebdb36b390d8332eb1f2a90c8c9defc90968e8e9`.

The final gate joins **the original MT5 value ID** to five separately
SHA-pinned official-source research reports. No event is matched merely by
similar wording, currency, timestamp or a blanket clock offset.

| Family | Official-source investigated rows | Original MT5 value IDs with family-specific evidence | High-impact MT5 rows with matched evidence | Source replay |
| --- | ---: | ---: | ---: | --- |
| BLS — US NFP/CPI/PPI | 135 | 134 | 134 | [Actions `46426402170`](https://github.com/petabytedesigner/Algin/actions/runs/46426402170) |
| FOMC — Fed decisions and statements | 62 | 62 | 31 | [Actions `46427629737`](https://github.com/petabytedesigner/Algin/actions/runs/46427629737) |
| ECB — policy-rate decisions | 93 | 93 | 62 | [Actions `46442279371`](https://github.com/petabytedesigner/Algin/actions/runs/46442279371) |
| BEA — GDP and PCE | 90 | 86 | 42 | [Actions `46462683110`](https://github.com/petabytedesigner/Algin/actions/runs/46462683110) |
| Eurostat — 46 flash + 46 final HICP releases | 92 | 92 | 92 | [Actions `46713624895`](https://github.com/petabytedesigner/Algin/actions/runs/46713624895) |
| **Total (no overlapping original value IDs)** | **472** | **467** | **361** | |

For BLS, 1 primary MT5 code was absent; for BEA, 3 primary codes were
absent and 1 original publication's exact embargo clock was unavailable.
Those cases are **unknown**, never counted as news-free dates. The 467
matched IDs do not certify unrelated event codes or complete historical
calendar coverage.

## Complete high-impact inventory, including every unresolved identity

MT5 `importance_code=3` is the **retrospectively observed MT5 importance**,
not proof that the same impact classification was known at the decision
time. All event counts below come from the unchanged original raw CSV.

| Original MT5 high-importance events | USD | EUR | Total |
| --- | ---: | ---: | ---: |
| Total | 1,935 | 555 | **2,490** |
| With a uniquely matched family-specific official source | 207 | 154 | **361** |
| **Without such an independent match** | **1,728** | **401** | **2,129** |

There are separately **2,129** original MT5 entries of *all* importance
levels with non-exact `time_mode_code`; **27** of those are high-importance
EUR `eu-leaders-summit` all-day events. The equality of these two totals
(`2,129` non-exact vs `2,129` unverified high-impact) is **coincidental**;
they represent different sets and must never be conflated.

The final machine-generated report retains all **2,129 specific unmatched
high-impact value IDs**, their exact source code/currency, unchanged server
time and time mode, plus per-code counts. It does not impute UTC timestamps,
news-clear days or high-confidence impact labels to these rows.

## Why this is NO-GO despite successful official-source subaudits

1. **Event coverage:** 2,129 of 2,490 MT5 high-importance entries have no
   uniquely matched independent official-source proof in the audited
   five-source families. There are other agencies and event types.
2. **Non-exact events:** 27 high-importance EUR records represent all-day
   events and cannot be assigned one exact release instant.
3. **No universal clock:** BLS and BEA verified +1h and zero-hour cases,
   whereas matched ECB/Eurostat records show +2h versus **scheduled** clocks.
   A global MT5 `−2h` conversion would produce false historical news times.
4. **Not available-as-of evidence:** MQL5's
   [CalendarValueHistory](https://www.mql5.com/en/docs/calendar/calendarvaluehistory)
   returns retrospective data in the *trade server timezone*; its documented
   [MqlCalendarValue fields](https://www.mql5.com/en/docs/constants/structures/mqlcalendar)
   do not establish the original date/time when each calendar item or any
   revision became known to historical users. Retrospective observations
   cannot replace an independently archived point-in-time advance schedule.
5. **Scheduled is not actual:** The ECB and Eurostat sources attest official
   release dates and scheduled-clock comparisons but not every real-world
   publication timestamp to the second; country `999` also cannot be
   silently claimed identical to a euro-area HICP numeric series.

Separate Category 30 evidence requirements for execution realism remain:
historical per-bar broker tradeability, account-currency conversions,
historical financing/commission and bounded fill/slippage assumptions.
None is invented or relaxed by this news-evidence audit.

## Final operational decision

- The verification **assessment is complete**, with machine-checkable
  **FAIL/NO-GO**, not an unbounded request for more tests.
- Historical news filtering remains **disabled**, matching `config.py`.
- The P0-03 acceptance gate **cannot be closed as PASS** with the existing
  retrospective MT5 and five official source archives.
- Proceeding to a *realistic historical news-aware backtest* requires a
  different, explicitly approved evidence contract (such as independently
  attested point-in-time calendar coverage) or a separately scoped
  **research-only scenario** that discloses the absent news evidence.
- No changes to strategy, order routing, risk controls, MT5 raw originals,
  OANDA, `main`, or news-filter activation are included.

The acceptance failure is a factual result of the evidence, **not** a
GitHub Actions execution failure. Green tests mean the audit computed and
enforced the NO-GO result correctly.

## Final independent GitHub Actions attestation — 1 December 2026

- [Complete final verification workflow `46718521845`](https://github.com/petabytedesigner/Algin/actions/runs/46718521845): **2/2 jobs succeeded**, including **114 tests**.
- [Research-only final NO-GO artifact `15525446967`](https://github.com/petabytedesigner/Algin/actions/runs/46718521845/artifacts/15525446967): includes every specific unresolved high-impact event identity.
- Final report SHA-256:
  `472f93f3630baa17150a9dd54c17fafc4a6edc157ce9b8bf949b3c454df385f7`.
- Independently generated local report and the GitHub Actions artifact were
  **byte-identical** against that digest.
- Artifact retention expires **31 December 2026**; source-artifact renewals
  or long-term licensed archival must be planned separately if required.
