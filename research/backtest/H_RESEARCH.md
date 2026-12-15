# H — Breakout–Retest research protocol (2026-12-15)
## External evidence and limits

- Carol Osler, New York Fed (2000), [Support for Resistance](https://www.newyorkfed.org/research/epr/00v06n2/0007osle.html): evidence of intraday FX trend interruption around levels provided by six firms; not a test of Algin's algorithm.
- Osler (2001; published Journal of Finance 2003), [Currency Orders and Exchange-Rate Dynamics](https://www.newyorkfed.org/research/staff_reports/sr125): dealer order clustering and momentum after levels are crossed provide an economic rationale for breakout, not evidence for a mandatory retest or a particular ATR/EMA configuration.
- Neely and Weller (2003), [Intraday technical trading in the foreign exchange market](https://doi.org/10.1016/S0261-5606(02)00101-8): out-of-sample intraday patterns did not translate into excess returns under realistic trading costs/hours. Direct warning for F's median spread/stop ratio of 33%.
- Hsu, Taylor and Wang (2016), [Technical trading: Is it still beating the foreign exchange market?](https://www.sciencedirect.com/science/article/abs/pii/S0022199616300472): broad daily-rule testing and data snooping controls; cannot transfer daily results to M15 or the retest gate.
- Dockery and Todorov (2023), [Further evidence on the returns to technical trading rules](https://www.sciencedirect.com/science/article/abs/pii/S1042444X23000270): mixed results for 14 currencies, trading-range-breakout useful in strongly trending markets; does not establish a fixed retest window.
- Bailey et al. (2017), [The Probability of Backtest Overfitting](https://scholarworks.wmich.edu/math_pubs/42/): multiple selection attempts inflate apparent success; log every variant, including failed ones. Development only; independent holdout unresolved for historically inspected EUR/USD.
- [OANDA candle schema](https://developer.oanda.com/rest-live-v20/instrument-df/): native bid, ask, midpoint candles, complete status. MID decision, actual sides for fills. Historical financing and commission remain modeled.

## Code-level root causes and bounded pathway

F/G frozen. Current EMA20/50 filter, 1.5 ATR max distance, last strict two-left/two-right swing, closing breakout beyond 0.05 ATR, 4-bar expiry, zone half-width 0.20 ATR, depth limit 30% of FULL zone, two retest gates, first qualifying retest, both wick checks, candle/pattern/score gates. After a long breakout, a qualifying retest low must be between pivot+0.08 ATR and pivot+0.20 ATR; short symmetric. Actual pivot touch requires 50% depth. The score rewards shallowness, so more eligible retests need not generate more tradeable grades. Historical qualifying candle check uses current decision ATR: causal but retrospective geometry. SL is ATR-based rather than structural and TP=3R. Spread gate and modeled costs remain unchanged.

H1: count directional trend flags (exclusive ordered and overlapping), baseline breakout candidate first failures by search attempt and gate, earlier qualifying retest, and baseline/variant score/selection transitions. Verify baseline trace exactly. Counts are not unique economic opportunities and do not prove profitability.

H2: only change max retest depth 0.30 -> 0.60 in both gates. 60% chosen before test from geometry, admitting touch and up to 0.04 ATR penetration beyond pivot. Keep existing retest quality formula, score, expiry, ATR width, entry/fills, session, spread, exits and costs. No combined changes; 6th historical development trial incl F and G. Preserve setup ID and first qualification rule. Compare to F Signal Only on 2016–2021; not an adoption gate.

Later, contingent on evidence and separately preregistered (not authorized as a grid by this document):
1. Retest depth sensitivity 50%, 70%; wider tolerance 0.30, 0.50 ATR separately; expiry 8/12 bars each independently (existing limit 12). A longer 16/20 window is a different code contract and only motivated if needed.
2. Freeze zone ATR at the breakout, then stateful first-confirming retest audit; independent hypotheses. Inspect trend gate vs continuation, wick and pattern vetoes, score calibration only from development; retain A/B and compare all structural candidates descriptively without executing grade C/D.
3. Compare a pure closing-breakout benchmark (no mandatory retest), different breakout level definition and minimum breakout body, independently; no future pivots. Compare direction-matched/randomized entries with same SL/TP and costs.
4. Audit actual spreads across instrument/session/year, stop distances; separate structural stop vs 1.5ATR, then separate R:R 2:1 and 1.5:1 (3:1 reference), and cost stress. Do not remove actual bid/ask.
5. Compare higher timeframe M30/H1 only after validated source data and equivalent time-aware implementation; no synthetic price invention. Timeframe itself changes several logical durations, explicitly document.
6. Only advance candidates with sufficient sample, robust neighboring settings, positive net performance, cross-pair/year stability, block resampling, stress, random benchmark and independent held-out evidence. Risk profile R1 only after signal edge. No live orders.

Stopping rule: finite hypothesis-driven experiments, not an exhaustive search until returns turn positive. If none meets evidence threshold, retire or redesign Breakout–Retest rather than overfit. Exact original config preserved at F pin. No private rows or trade IDs in public outputs.
