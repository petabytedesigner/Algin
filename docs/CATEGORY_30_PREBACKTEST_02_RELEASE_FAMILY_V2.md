# Pre-backtest category 02 — UTC reference ledger V2

Extends, never overwrites, the pinned 26,518-row V1 ledger and raw original archive. Scope: FOMC press conferences (approximate 14:30 New York per Fed policy); ECB press conferences (explicit 14:45 civil time on each official archived decision page); GDP Sales family (same-date same-server-clock GDP anchor, not numerical series equivalence). Date-specific source bytes must match the anchor hash. Separate schedule rule URLs are cited in each candidate, not misrepresented as date-specific archived bytes. Unique exact original ID/code and source currency required. No speech aliasing, no universal offset, no fabricated historical fetch times. Missing or duplicate events remain unknown. All previous reference-bearing rows and original values remain unchanged. This is a research-only candidate ledger, not a point-in-time news provider, not permission to run backtest. Category 01 private long-term storage confirmation remains outstanding. Price window remains unchanged. No live news/order/strategy/risk changes.

## Execution evidence — 2026-12-02

- [GitHub Actions run 46956227941](https://github.com/petabytedesigner/Algin/actions/runs/46956227941): 127 MT5 regression tests passed, 2/2 jobs succeeded.
- [Artifact 15645288121](https://github.com/petabytedesigner/Algin/actions/runs/46956227941/artifacts/15645288121), expires 2027-03-02.
- Artifact ZIP SHA-256: `0e55f0a068bf3d735a74722e13dbbbceaac6f67770c60a881b777435dc53e219`.
- V2 ledger SHA-256: `779afd1b7f6af1df78c4b44b19e170c30698cee98a25f86ff532f66826c124ab`.
- Independently downloaded the output and compared each field of all 26,518 original rows against the pinned raw CSV. All original fields equal; all 867 prior reference-bearing rows byte-equivalent as decoded JSON objects; exactly 104 previously unmatched high-impact records gained candidate references; no authorization flag changed.
- 31 FOMC conference, 31 ECB conference, 42 GDP Sales family candidates; all 104 observed offsets +7200 seconds. This is not a general time-zone rule or certification of actual release timestamps.
- Targeted unresolved IDs: 239161 (ECB conference, 2025-01-29), 243563 (GDP Sales, 2025-12-23).
- High-impact inventory: 361 directly matched, 504 candidate references, 1,625 without reference (1,598 exact-mode and 27 nonexact-mode), total 2,490. 2,129 still lack direct independent per-ID source evidence.
- P0-03 / category 02 acceptance remains NO-GO; point-in-time calendar availability remains unproven. No historical news clearance, price replay, strategy changes, or live broker permissions. Next source families to investigate: DOL weekly claims and EIA weekly oil stocks; holiday schedules and missing releases must be handled explicitly.
