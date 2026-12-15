# G — Development diagnostic cycle, completed 2026-12-15

**Status:** four preregistered isolated research variants completed; none adopted. This is not strategy acceptance, live readiness, or a proposal to increase risk. F remains immutable. All calculations ran in GitHub Actions; all public outputs are aggregated; no prices, transaction-level data or private account receipt retained publicly.

## Scope and evidence

- Frozen OANDA native M15 MBA development, eight FX pairs, 2016–2021 inclusive, 1,193,664 complete observed candles. Data commit `ca330eca1a75fdf4a1ce456cdd197adcfae664f2`, F aggregate hash `63b073d9227f791aef7388e9a223ee89f4328dd0160107a69b5263317ba10ae3`.
- No news, MT5, broker calls, production changes, validation or final data loaded. Historical commission/financing and current margin snapshot remain hypothetical. Prior EUR/USD test exposure still prevents asserting an independent final holdout.
- F and all four G variants count as five registered historical development trials, not five independent datasets and not a pooled sample. The exact F signal trace was reproduced in each G workflow; G2/G3 also reproduced the exact F signal-only trade audit.
- G1 [run 49634835549](https://github.com/petabytedesigner/Algin/actions/runs/49634835549), 202 synthetic tests, [evidence](https://github.com/petabytedesigner/Algin/blob/74c78687efddee11422ee2919ee73d3ffc2882ab/research/backtest/evidence/G1_SCORE_FINAL.json).
- G2/G3 [run 49636368016](https://github.com/petabytedesigner/Algin/actions/runs/49636368016), 208 synthetic tests, [evidence](https://github.com/petabytedesigner/Algin/blob/53c66f1f790d28b12c85d596736188beaa071dee/research/backtest/evidence/G2_G3_ENTRY_FINAL.json).
- G4 [run 49637216179](https://github.com/petabytedesigner/Algin/actions/runs/49637216179), 211 synthetic tests, [evidence](https://github.com/petabytedesigner/Algin/blob/65b4a7fec47ffa70f6c42041145e70ae6e9bfb2f/research/backtest/evidence/G4_STREAK_FINAL.json).

## Outcomes — per experiment, not one combined strategy

| Trial | Single changed factor | Closed | Known | Net expectancy R (known) | Net PF | Decision |
|---|---|---:|---:|---:|---:|---|
| F Signal Only | Reference | 33 | 32 | -0.02952 | 0.96419 | No proven edge |
| G1 | EMA alignment weight 1 → 0 | 138 | 135 | -0.31265 | 0.65539 | Observed degradation, not adopted |
| G2 | Absolute 2.5 pip → relative 12% of tick-rounded stop | 4 | 4 | -0.04440 | 0.94352 | Insufficient evidence, not adopted |
| G3 | Optional intraday session gate off | 36 | 35 | -0.01611 | 0.98048 | Insufficient evidence, not adopted |
| F R0 | Portfolio reference | 9 | 9 | -0.23790 | 0.72348 | No proven edge |
| G4 R0 | Lock → half risk after three losses until verified win | 25 | 24 | -0.47873 | 0.49922 | Recovery semantics technically verified; incomplete NAV, not adopted |

Independent trades ≥300 not demonstrated; none reaches expectancy >+0.15R or PF >1.2. No validation, final, randomized control, or cost stress acceptance at this stage. G1 negative bootstrap interval is conditional to observed known trades and modeled costs, not a live guarantee. G2/G3 paired comparisons return insufficient evidence.

## Confirmed findings

1. **Score scale:** 1,922 scored directions. EMA alignment ≤0.1 for 1,711; ATR normalized exactly 1 for 1,584. Mean EMA alignment 0.04787; 0.7286 correlation with trend strength. Max F score 75.49 (observed, not mathematical impossibility of A), G1 max 88.22; G1 creates 42 A and 890 B vs F 0 A/243 B, but known profitability deteriorates. Do not lower grade thresholds or promote A risk merely to create trades.
2. **Entry friction:** all 243 original unique candidates had native exact opening quotes; median 3.2 pip spread, 9.7 pip planned stop, median individual spread/stop 33.33%. 207 absolute-spread rejections including overlap with sessions (172 first-reason F). 38 outside session, only three otherwise pass absolute spread. Four candidates pass 12% relative rule, all fail original absolute rule; not a viable sample. Keep actual bid/ask and costs, do not artificially widen acceptance or falsify spreads.
3. **Risk liveness:** 24 F R0 opportunities blocked by permanent streak lock. G4 removes that gate in the research replay only; 25 admissions, 14 at 0.5% B risk and 11 at 0.25%, all checked; one return below threshold. But known performance deteriorates; final NAV unavailable. On a 2021 AUD/USD modeled close, net monetary result unknown: exact rollover conversion quote absent by independent arithmetic inference (timestamp not persisted publicly). Sticky uncertainty reserves risk and blocks eight later opportunities. 4.6869% sampled observed DD is incomplete, not a final safety bound. Do not invent missing conversion or reset state blindly.
4. **Risk profile R1 deferred:** proposed 0.75/0.5% grades, 3% total, grade-mix cap is still a research proposal. It cannot create signal edge, and must not be used to paper over these results. No changes to profiles.json or operational config.

## Next research work (not executed)

- First, diagnose the composite `BREAKOUT_RETEST_MISSING` and `TREND_OR_RESET` reasons into mutually exclusive and overlapping sub-reasons, separate wrong-direction filtering from overextension, and compare first qualifying retest vs the downstream second retest gate. Preserve trace identity, no lookahead, one setup ID. Do not interpret first-reject counts as evidence that deleting a filter yields profitable signals.
- Audit native spread by instrument/session/year beyond selected setups, planned stop/range and cost ratio; retain exact costs. Separate preregistered experiments on stop-distance policy and stable breakout-anchored ATR/retest contract; no simultaneous tuning.
- Resolve exact rollover valuation coverage with verified source quotes where available; if unavailable, explicitly keep a bounded hypothetical sensitivity model separately labeled, not a fabricated historical conversion. Maintain fail-closed accounting.
- Only if evidence supports a materially positive strategy, proceed to profile bundle, cost stress, random control, independent comparison and later validation/final. The known historical EUR/USD exposure requires an untouched holdout chosen before opening it.

No strategy or risk variant adopted. Do not enable live orders.
