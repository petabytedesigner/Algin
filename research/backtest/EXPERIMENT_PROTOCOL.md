# Protokolli i eksperimenteve (design, jo rezultate)

## Procedura
1. V1/R0: ref `7cff8f064e6be755baa5b176106f536412ac1805`, strategjia/konfigurimi origjinal; news OFF, full SL/TP model, kostot të përcaktuara para run. Historical simulation model ≠ actual live operations. 
2. SIGNAL_ONLY: 1R fiks për kandidat të unikë (një ID), pa frena portofoli; source-side fill/cost assumptions njësoj; trade overlaps dhe sample dependence dokumentohen, jo NAV i përbashkët. Signal A/B dhe C/D diagnostic veç.
3. R1: A=.75%, B=.5%, total3%, currency2%, 4/3/4; daily4%, DD10%, margin.5; test i profilit si bundle, jo atributim ndryshimi individual. Recovery policy veç; ruaj R0 hard streak lock dhe regjistro nëse variant ndryshon.
4. Parametrat e tjerë dhe defektet një faktor në herë, vetëm ku koherent. Ndryshimet simultane vetëm me manifest të veçantë; mat edhe ndërveprimet. Mos zbukuro rezultatet, mos largoni trade të pafavorshme pas faktit.
5. Krahaso me random control (same universe, session/availability, direction/exit/cost, seeds and trade counts constraints; no future information), sensitivities në zona jo optimum të vetmuar; kosto ×1.5, slippage, delay, më pas combined stress.
6. Përsëritje vetëm në Actions; inputs SHA256, code SHA, policy digest, environment lock, seed, observation cutoffs, receipt, runtime/memory, idempotent output. Audit log për *çdo* trial, negative included.

## Raport
- coverage per pair/year/month, gaps, unknown, counts and complete/partial model
- first-reject funnel + separate overlapping flags; score distributions, setup IDs, candidate/entry/close/unresolved, all restrictions
- net R & R expectancy (fixed initial risk), win rate, gross/net PF, sample counts, MAE/MFE (M15 observed; no intrabar path claim), duration, cost in R, turnover
- realized and marked NAV, drawdown & recovery duration including censored/unknown periods, longest streak, risk reserved vs realized, currency/margin and simultaneous loss scenarios
- year/month, instrument, direction, session/hour, grade, volatility regime; no specific news attribution
- bootstrap blocks/cluster by chronology and correlated trades, intervals with uncertainty; Monte Carlo chronology/blocks and costs (not IID shuffle as sole method; not guarantee of worst future DD)
- test determinism, hand-calculated trades, truncated-input/prefix invariance, spot check on source with distinct output hash; do not rely on CI green alone.

## Acceptance fixed before final evaluation
User targets: ≥300 independent trades (raw closed trades alone not enough), expectancy >+0.15R after costs, PF>1.2, positive ≥70% eligible years and ≥60% eligible pairs (declare universe/coverage, no cherry pick), sustainable DD limit fixed pre-run, cost stress + independent final PASS. Define independence method and minimum per-stratum support, CI/decision policy before testing; incomplete coverage/insufficient sample do not count as PASS. No promise of profitability. Final test 2025–2026 proposed but EUR/USD already exposed; secure a truly independent holdout, open once after frozen specification, no re-test after changes. Until then outcome must be classified retrospective, not independent. Decisions: IMPROVEMENT, DEGRADATION, NEUTRAL, INSUFFICIENT_EVIDENCE based on pre-registered comparison incl uncertainty & stability, not just observed profit. No operational release.
