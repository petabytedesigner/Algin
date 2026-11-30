# Category 30 P0-03 — independent full-period Fed FOMC clock audit

Scope: **research only**. Compare archived Federal Reserve FOMC press release
timestamps against the unchanged MT5 USD/EUR historical calendar, without
modifying timestamps, trading logic or the historical news filter. This is
not a complete USD/EUR calendar and is not a backtest authorization.

## Frozen inputs

1. The exact `2023-01-01` through `2026-10-31` MT5 source from successful
   GitHub Actions run `46424117276` (16 quarters, 46 months, 26,518 raw
   events): SHA-256
   `a9b48206cad34e049822dcb7ebdb36b390d8332eb1f2a90c8c9defc90968e8e9`.
2. Independently archived Federal Reserve annual FOMC press release indexes
   and individual HTML statements from successful GitHub Actions run
   `45976376065`, artifact `category30-official-fomc-45976376065`.
   The index and each statement must match the recorded SHA-256 from that
   original manifest and be reparsed from the original bytes.
3. Each Fed press release provides its own precise US Eastern publication
   time, correctly converted to UTC according to the historical DST rules.

## Identity and safety

- Exact `fomc-meeting-statement` code is compared with the issuing FOMC
  statement timestamp.
- `fed-interest-rate-decision` is an **associated announcement** at the same
  official statement publication time, but is recorded with a **different
  identity basis** from the statement itself.
- `fomc-press-conference` is **not** an alias for the 14:00 Eastern decision
  announcement and receives no inferred timestamp from this audit.
- Missing exact codes, duplicate same-day source codes, non-exact MT5 time
  modes, duplicate official release days or non-whole-hour differences are
  explicitly unresolved. No first-match guessing or synthetic UTC values.
- SHA-256 mismatches, truncated Fed years and malformed official documents
  terminate the audit; use of `NEWS_FILTER` remains disabled and unchanged.

## Independently verified — 30 November 2026

GitHub Actions run **`46427629737`** completed **2/2 jobs successfully**.
The first job passed **76** offline MT5-focused tests; the second job
independently restored both frozen source artifacts, rechecked the original
SHA-256 hashes and reproduced the same report as the local preview.

- Workflow: https://github.com/petabytedesigner/Algin/actions/runs/46427629737
- Report artifact: https://github.com/petabytedesigner/Algin/actions/runs/46427629737/artifacts/15381622998
- Exact GitHub report artifact digest:
  `sha256:f464219e602e395a6cf1c8ce32318e4d9d7271961816e40a7bfa4ea5dea48b1e`
- Report archive expiry: **30 December 2026**; original full source
  evidence remains preserved under its separate previous retention policy.

The pinned source bytes gave:

| Observation | Count | Offset (MT5 server − official UTC) |
| --- | ---: | ---: |
| FOMC statements | 31 | +7,200 seconds in every case |
| Associated Fed interest-rate decisions | 31 | +7,200 seconds in every case |
| Missing/ambiguous/non-exact/irregular | 0 | not applicable |

This supports a **family-specific** inference for the observed 31 FOMC
decision dates only. It does *not* override the established independent BLS
audit's 2025/2026 exceptions, and does not justify a universal `-2h` rule.

## Pending authorization gates

- Independently verify original ECB publication dates and timestamps for all
  EUR decision events. ECB's announcement schedule at 14:15 European local
  time is a separate institutional source, but the preliminary MT5 match
  does not yet establish independent per-event identity provenance.
- Verify other USD/EUR codes and point-in-time publication/impact semantics.
- Preserve the 2,129 untimed/non-exact raw calendar records as unknown.
- Do not run historical economic news filtering or real-net-P/L backtests
  until the relevant Category 30 acceptance gates pass.
