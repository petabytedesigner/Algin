# GJ.3 — frozen research scenarios, 2026-12-12

Parent: 5646fdd5e674fbe35cb940703c7bb99ef95ea2d1. GJ1_PROTOCOL.md governs. Immutable G archive SHA256 d3221893b2fb6ab4bfc64cabd1dbcfb93d1aa968bdba0cc564322bcb368852a0. All 46 original months, single sequential tick stream with independent synthetic accounts of USD 10,000. G6 conditional event model, RESEARCH_OFF reference, unchanged loss locks and protection; no broker I/O. Candidate payloads and all monthly S0 ledger SHA/sequence must reproduce exactly or fail. No new holdout; all variants exploratory, one change per scenario.

| ID | Only change |
|---|---|
| S0 | Frozen reference |
| S1 | Exact max zone depth 1/2 vs 3/10 (other retest filters identical) |
| S2 | 8 post-breakout candles vs 4, inclusive expiry; unchanged original setup ID |
| S4 | Keep previous same-direction setup until normal expiry/invalidation/consumption; latest eligible per direction and score arbitration, one winner, no duplicate |
| S5 | Keep after strategy rejection (not A/B) until expiry, with normal invalidation and supersession; never after A/B or execution denial |
| S6a | EMA alignment = capped abs(EMA20-EMA50)/(2*ATR), equivalent to original trend strength on non-overextended accepted trend. Other 5 metrics/weights unchanged. |
| S6b | Remove EMA alignment from averaging, five equally weighted metrics; original EMA metric retained as evidence. |
| S7 | Pattern multiplier = 1; hard pattern/candle/trend gates unchanged |
| S8 | C shadow only, no execution or capital allocation; A/B must equal S0 |
| S9a | Permit overextension (and logically dependent reset flag); original trend direction and .7 strength penalty retained |
| S9b | Remove trend direction mismatch only; retain overextension/reset and wanted-direction pattern rules |
| N1 | Exact body/range=1/5 boundary only: if float incorrectly marks doji, non-doji quality .2 (wick .8). No other candle threshold changed. |
| S11_n | Separate independent episode for each baseline candidate whose recorded first denial was LOSS_STREAK_LIMIT. Fresh isolated capital 10k; not summed, not portfolio unlock. |
| S14 | Gross target 2R vs 3R from worst entry to original structural stop, outward precision, same sizing and risk |
| C1 | Adverse exit slip 2 vs 1 pip, both planning bound and fill |
| C2 | Variable fee per unit per side .00002 vs .00001, planning and fill |
| C3 | Spread cap 1.5 vs 2.5 pips, planning and fill |
| M10 | C3c retrospective published window veto at signal AND fill; outside mask uses reference news-off, not clearance |
| M30 | Expand each union interval by 20 min on each side (= union +/-30 around same dated events); same veto, no clearance |

NOT_RUN: S3 needs a precise gradual-cross policy with ID and ATR provenance; S10 requires verification of normal market closure and clock; S12 needs a separate causal wait-state with TTL and recheck; S13 lacks outside-session tradeability; S15 requires J.3 management events. Strict calendar remains UNKNOWN; never assign UTC to untimed events. Explicit exclusions, not assumed no impact.

Evidence: candidate JSONL, chronological execution decisions, monthly ledger chain hash and cash, counts/denials by scenario, independent cash reconciliation, realized net, known event drawdown and unknown NAV event counts, positive-quote excursion (home USD), trade dates, net/reserved R. Drawdown is conditional on known events only, not verified continuous max. No rankings based on profitability alone, no inferred significance. GJ.4 requires period/stability and condition analysis and independent validation before proposed operational change.
