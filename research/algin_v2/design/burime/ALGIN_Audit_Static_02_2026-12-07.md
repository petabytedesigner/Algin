# ALGIN — Audit statik i pavarur, 7 dhjetor 2026

Objekti: dega kërkimore në commit 223bc8aec457e7cd66c8de89a44c1ae06dffed30. Main: c6e423198f4575e1f0980e56c26ee5d822e87721 (identifikuar, jo riaudituar plotësisht). Asnjë test nuk u lexua apo ekzekutua; asnjë rezultat testi nuk përdoret. Nuk u ndryshua repository. Ky audit shtesë nuk certifikon gjithë projektin apo brokerin.

| ID | Prioritet | Dëshmia statike | Gjetja | Veprimi i propozuar |
|---|---|---|---|---|
| S01 | P0 strategji | strategy/breakout_retest.py:29–30,68–80,105–124 | Zona ±0.2 ATR dhe penetrimi 30% i gjerësisë 0.4 ATR ndalojnë prekjen e nivelit qendror (LONG minimumi P+0.08 ATR). | Vendoset shprehimisht ku matet thellësia. |
| S02 | P0 | breakout_retest.py:93–146 | ATR e qiriut të konfirmimit përdoret për të riklasifikuar breakout dhe reteste të kaluara; nuk ka zonë të ngrirë. | Ruaj snapshot në breakout. |
| S03 | P0 | breakout_retest.py:57–91,144–147; retest_engine.py:71–114; strategy.py:122–134 | Dy përkufizime retesti; wick tjetër, prag fiks dhe gate-t pasues mund të konsumojnë setup të refuzuar. | Një motor retesti, semantikë eksplicite për konsumimin. |
| S04 | P1 | breakout_retest.py:115–123 | Kalimi gradual nga niveli te buffer-i nuk kualifikohet; vetëm pivot-i i fundit shqyrtohet. | Politikë eksplicite për breakout gradual/equal highs. |
| S05 | P1 | strategy/trend_engine.py:49–86; ema_engine.py:40–56; risk/scoring_engine.py:29–37 | EMA gap peshohet dy herë me normalizime të ndryshme; slope nuk përdoret; reset zone redundant me overextension. | Matje të dallueshme, pa ndryshim arbitrar pragjesh. |
| S06 | P1 | pattern_filters.py:116–122; scoring_engine.py:89–102 | Dy penalizime e kufizojnë score në 72.25; tre në 61.4125. Grade A i pamundur për të dyja. | Specifikim dhe shpjegim i grade-ve. |
| S07 | P1 | structure_engine.py:74–121 | Cilësia vetëm spacing i dy swing-eve të fundit; BOS edhe kur prior trend i panjohur. | Përcakto strukturën dhe CHoCH/BOS. |
| S08 | P0 | strategy.py:29–40,167–184; risk/trade_plan.py:465–484 | Sinjali humbet pivot/zonë/ATR origjinal; niveli strukturor opsional jashtë sinjalit. | Kontratë immutable me prova dhe invalidim. |
| S09 | P1 | trade_plan.py:365–372; execution/trade_coordinator.py:250–262 | Planner nuk kontrollon moshën e sinjalit; coordinator kontrollon candle age, por sinjali mund të jetë para mbylljes së qiriut. | Explicit candle_open, candle_close, decision_at, expires_at. |
| S10 | P1 | main.py:189–245,253–349; data/candle_gate.py:1–4 | Koha fiksohet para kërkesave të brokerit dhe të gjithë instrumenteve; checkpoint para vendimit. Crash humb vëzhgimin; është tradeoff i qëllimshëm, jo retry blind. | Nda observation commit nga reservation/submit; clock i freskët. |
| S11 | P1 | data/candle_validation.py:63–80; main.py:221–256 | Vetëm 10 qirinjtë e fundit kontrollohen për intervale të munguar; 200 qirinj mund të kenë boshllëqe të paidentifikuara, ndërsa edhe pushimet legjitime brenda 10 qirinjve bllokojnë. | Kalendari i sesioneve dhe gap classification për tërë window. |
| S12 | P1 | historical_signal_diagnostic.py:129,148–175,187–193 | Qiriu i fundit anashkalohet; fillimi kërkon ≥50 bare; kandidati eksporton timestamp/direction/grade/score/setup_id por jo ATR apo strukturën që replay kërkon. | Kontratë e vetme e serializuar dhe warm-up para datës së fillimit. |
| S13 | P0 research | historical_signal_diagnostic.py:107; historical_sequence.py:15,47,64; research/mt5_ticks | Sinjal nga M15 OANDA, fill nga tick MT5; pa kontroll të barazisë së burimeve në këtë rrugë. | Një feed referencë, krahasim i pavarur i feed-eve. |
| S14 | P0 research | historical_sequence.py:49–69; historical_planned_execution.py:40–43 | Quote e parë tepër e vonë konsumohet dhe bllokon sinjalet deri në orën e saj, edhe kur hyrja refuzohet për stale quote. | Peek/buffer, skadenca e eventit para quote. |
| S15 | P1 | historical_sequence.py:95–106 | Deficiti margin konstatohet pas përfundimit të pozicionit; ledger mund të regjistrojë exit që modeli nuk verifikon si të realizueshëm. | Ndal modelin te deficiti ose modeli eksplicit margin closeout. |
| S16 | P1 | historical_sequence.py:47–52; trade_coordinator.py:90–122,284–285 | Dedup replay vetëm ident i caller-it, jo domosdoshmërisht setup_id; runtime journal përdor setup_id. | Identitet i njëjtë dhe terminal state në çdo mënyrë. |

## Arkitekturë e propozuar (jo implementim)

Data adapters -> normalizim dhe kohë eventesh -> feature snapshot -> setup lifecycle -> signal immutable -> policy gates -> risk plan -> order intent journal -> execution adapter -> broker reconciliation -> ledger/monitorim.

Replay duhet të përdorë të njëjtin motor vendimmarrjeje dhe risku, por transport të simuluar me kufizime të dokumentuara. Raw data e pandryshueshme, curated data me provenance, manifest dhe policy version. Ndarje e research nga runtime dhe e modules nga scripts ad hoc. Setup: DETECTED, WAIT_RETEST, CONFIRMED, INVALIDATED, EXPIRED; order intent: RESERVED, SUBMITTED, UNKNOWN, RECONCILED; mos përziej gjendjet.

## Kufij dhe prioritete

S01/S04/S05/S06/S07 mund të jenë zgjedhje strategjike, jo patjetër defekte. S02/S03/S08/S14 janë probleme konkrete konsistence. S09 është dobësi kontrate, coordinator ka mbrojtje të pjesshme. S13 kufizon interpretimin e backtestit, jo provë se feed-et janë të pasakta. S10 është kompromis i dokumentuar për siguri, jo urdhër për retry. Asnjë pohim për fitim apo frekuencë sinjalesh nuk bëhet. Mos aktivizo live, mos ndrysho pragje, mos rihap manualisht kalendarin para se të përcaktojmë kontratën e strategjisë. Projektimi i detajuar vjen pas miratimit të semantikës. Audit i fokusuar te rrjedha strategji–risk–replay–runtime, nuk është rishikim shterues i çdo skedari ose certifikim brokeri.
