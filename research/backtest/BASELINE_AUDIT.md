# A — referenca dhe auditimi statik (2026-12-13)

Baseline `7cff8f064e6be755baa5b176106f536412ac1805`, tree `0e3804efcbc8521f2451d3c4bd91fbebab1e0260`. Lexim i skedarëve në këtë commit, jo ekzekutim lokal/testim ose auditim i pretenduar i çdo rrugë runtime. Gjetjet e mëparshme GJ janë kontekst, jo output i ri. Manifesti ruan identitetet Git të source files.

## A.1 — kontrata e strategjisë referuese

| Skedari | Gjetja e kodit aktual | Vendimi |
|---|---|---|
| main.py:37–38, 212–269, 336–348 | 8 FX plus XAU/BTC në listë; vetëm InstrumentRules CURRENCY përpunohen. Kërkon 200 bare M15, min 50; llogarit EMA/ATR nga dritarja e dhënë; të dy drejtimet LONG/SHORT dhe max score. Scan observe-only, jo risk/fill i verifikuar. | Referencë e sinjalit, jo thirrje e main, as akses brokeri. Vetëm 8 FX të miratuara. |
| data/candle_validation.py:50–81 | Koha e qiririt = hapja UTC; min count, qiri i mbyllur; freshness nga mbyllja, 10 bare të fundit kontinuale; pa dedup/sort të heshtur. | Ruaj semantikën e referencës; validim i pavarur për MBA dhe raport gap. |
| strategy/ema_engine.py | EMA nis nga close-i i parë i dritares, jo seri EMA e përhershme. | Vektorizim/Numba vetëm me paritet në dritaren 200; toleranca nuk mund të ndryshojë grade/gate. |
| strategy/atr_engine.py | ATR SMA e 14 TR-ve të fundit, jo Wilder; score=1 kur ATR/price<0.001; normalizim deri në 0.01. | Ruaj formulën exact të referencës; analizë e score veç. |
| strategy/trend_engine.py | EMA20/50 direction, overextended >1.5 ATR nga EMA20, strength=clip(abs(EMA20−EMA50)/(2 ATR)); reset është nënbashkësi e overextension. | Ruaj rendin dhe kufijtë; mat overlap, mos hiq filtra. |
| strategy/breakout_retest.py:29–154 | Pivot strikt 2+2 i konfirmuar para breakout, latest pivot; 4 qirinj, ±0.20 ATR, 30% depth, 0.05 ATR breakout buffer; ATR i vlerësimit të fundit rindërton zonën; first qualifying retest; wick adverse >3×body refuzon. | Mos ngatërro me scanner-in DH të mëparshëm (snapshot ATR); asnjë “korrigjim” i heshtur. |
| strategy/structure_engine.py, retest_engine.py | Verifikim strukture dhe kontroll shtesë retest pas BreakoutRetest. | Ruaj për paritet, mat kontrollin e dyfishtë dhe test veç. |
| strategy/candle_rules.py:21–85 | Doji body/range<0.20, strong ≥0.50, wick>0.60/0.30; float në kufij. | Evidencë e vjetër GJ për defekte numerike; riprodho me source runtime, korrigjo në variant. |
| strategy/pattern_filters.py:31–127 | 5 bare; range<0.30 ATR, ≥3 inside, ≥3 body/range<0.25, ≥4 kundër trendit; spike në cilindo nga 5 bare >3×ATR aktual; penalizime 0.85. | Shënim kritik: filtër ekzistues volatiliteti mbetet në R0 edhe me AVF OFF. AVF i ri me ATR para qiririt është variant i veçantë; mat ndikimin/overlap. |
| risk/scoring_engine.py, strategy/strategy.py | Gjashtë metrika me peshë 1, liquidity_sweep i pamatur përjashtohet nga emëruesi, pattern shumëzues. A≥80, B≥60, C≥40, D poshtë; vetëm A/B. EMA strength + alignment mbivendosen; ATR score shpesh saturon në evidencën e vjetër. | Ruaj pragjet; mos deklaro A të paarritshme, mat shpërndarje dhe korrelacion. |
| strategy/strategy.py, execution/trade_coordinator.py | setup_id SHA i M15/instrument/direction/pivot UTC/breakout UTC; stable_signal_id lidh setup me llogarinë. | Idempotencë, jo dy hyrje nga i njëjti setup; imputimi i sinjaleve i ndaluar. |

## A.2 — kontrata e ekzekutimit/riskut dhe dallimet

- config.py: A=1%, B=0.5%, total/instrument/currency=1%, max A/B/total=2/3/3. Humbje ditore 2%, peak NAV drawdown 5%, streak 3, margin fraction 0.5; 2.5 pip spread dhe bound 2 pip, quote age 20s, TTL 45 min. Risku rezervuar i A konsumon 1% të buxhetit; max 2 A nuk arrihet në risk të plotë.
- risk/trade_plan.py:383–437: risk përfshin PENDING/OUTCOME_UNKNOWN, një instrument, pa hedge; cap bruto për çdo valutë që ndahet, pa netim. Risk capital = min(balance,NAV), risk sizing + margin cap + metadata, rounding konservativ. Stop max(1.5 ATR, 3 pip, optional boundary+1 pip kur e furnizuar e verifikuar), TP 3R gross. Bound nuk është slippage i realizuar.
- main.py:50 dhe risk/reconciled_account.py:330: cooldown i fiksuar 30 min. data/candle_validation.py:72–76 llogarit TTL nga close; execution/trade_coordinator.py:250–260 llogarit nga open, me 15 min minimum. Mos i barazo; dokumento të dyja dhe eksperimento vetëm pasi referenca të fiksohet.
- data/market_sessions.py: dritare London 08–17, New York 08–17, Tokyo 09–18 lokale (IANA/DST); FX week NY Sunday 17–Friday 17. Session≠broker tradeable; M15 history nuk provon çdo tradeability/quote age. Holiday closure kërkon evidencë, jo inferencë.
- execution/trade_management.py: preview BE/partial 1R, 50% phase1; nuk pretendohet se bot ekzekuton. Full SL/TP është baseline e re e modelit; management duhet një variant i veçantë BE_PARTIAL me semantikë kauzale dhe parity, përpara pretendimit të barazvlefshmërisë së menaxhimit të plotë.
- News është disabled në config por legacy coordinator kërkon news_clear dhe legacy replay importon news. Motori i ri nuk duhet të importojë coordinator-in operativ për autorizim, aq më pak main. Pa kërkesa lajmesh, pa data lajmesh, pa bllokime nga mungesa e tyre. Ky është kufizim qëllimor i modelit, jo vërtetim i tagut news clearance.
- `ORDER_WRITES_ENABLED=False`. Kurrë mos hap ose modifiko urdhër. Main është observe-only; pariteti kërkohet për **sinjalet**, jo i certifikuar për një bot live që nuk ka urdhra të autorizuar.

## A.3 — inventari i ripërdorimit

| Modul | Fati në sistemin e ri |
|---|---|
| strategy/*, risk/scoring_engine.py, data/candle_validation.py | Import referues i pin-uar, vetëm logjikë e pastër. Kontrollo zinxhirin e importit offline dhe kujdes float/precision. |
| data/historical_oanda.py | Audit: GET MBA, 4000 bars/window, max 5×366 ditë, JSON + SHA, gaps market-week. Shfrytëzo kontratën e validimit dhe pagination si referencë; ingestim i ri në Parquet, 11 vite të planifikuara në segmente, politika e holidays/coverage e re; mos ndrysho skedarin e vjetër. |
| broker/account_instruments.py, risk/trade_plan.py, data/market_sessions.py | Referencë semantike për metadata, sizing, session; importo vetëm pjesët e pastra pas auditimit, jo lidhje real account. |
| analytics/conservative_backtest.py, analytics/strategy_replay.py | Vetëm evidencë historike/referenca rregullash. Legacy replay ka një pozicion, realized NAV, evidence per bar dhe calendar. Mos e thirr për backtestin e ri. |
| research/algin_v2/*, analytics/historical_*.py | Arkiv i paprekur, mos ripërdor data, ledger, engine apo rezultate si dataset i ri. |
| broker/* transport/order, execution/*, storage/*, operations/*, main.py | Jo thirrje operational. Kufijtë/kontratat auditohen statikisht; ledger dhe execution engine i ri offline. |
| requirements.txt | Varësitë operacional mbeten të paprekura; lock i veçantë për kërkim. |

## A.4 — status

Faza A: baseline e identifikuar, audit i fokusuar, specifikim dhe profile të regjistruara. Nuk ka pretendim për paritet të provuar, historik të plotë, kosto brokeri apo fitim. Asnjë test/replay, kërkesë OANDA ose ndryshim i kodit operacional nuk u ekzekutua në këtë fazë. Hapi B fillon me kontratën e ingestimit; pilot 1 çift/1 vit nga development (propozim, varësisht nga mbulimi). Sekretet nuk dalin në logs; repo është publik, mos publiko raw market data pa leje.
