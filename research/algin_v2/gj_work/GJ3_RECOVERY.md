# GJ.3 — Loss-streak lock: shkaku, evidenca dhe kontrata e propozuar për recovery

Status: auditim dhe dizajn kërkimor, **JO ndryshim i RiskPolicy, JO autorizim për hapje tregtie, JO reset i numëruesit**. Parent i studimit `9b94689ff0e0a9e6e48ddf7686cb38aa01283ee9`; burimi GJ3_RESULT, GJ3_summary, artifact 16625997445 (SHA256 38f5a730f7082c249dfffa64f42dc9fa9ebbb0183a6c012f7faf8d178524803f). `recovery_audit.py` rindërton kronologji nga net P/L i plotë pas kostove dhe decision logs, kontrollon që nuk ka entry pas lock-ut, dallon episodet e pavarura S11. Rindërtimi nuk është broker reconciliation.

## Shkaku rrënjësor
`risk/trade_plan.py:37-48` advance_loss_streak: net < 0 rrit, net > 0 reset, 0 neutral; `RiskPolicy.max_consecutive_losses=3`; `TradePlanner.plan:383-384` hedh Loss-streak entry lock në >=3. `research/algin_v2/f_work/model.py:94-100` përditëson streak vetëm kur mbyllja e plotë rakordohet; DAY reseton daily loss, jo streak. Nuk ka loop që mund të arrijë një fitore të re në portofolin e ndaluar nga i njëjti lock. Nuk është humbje e historikut ose bllokim i GitHub; është sjellje e qëllimshme fail-closed e policy dhe kontrata e rikuperimit nuk është implementuar në këtë replay.

S0: 27.09.2023 -43.88576 USD (1), 02.01.2024 +124.55960 (0), 26.06.2024 -46.64585 (1), 02.09.2024 -61.82893 (2), 04.11.2024 -44.10080 (3). Lock 04.11.2024 13:23:56.761 UTC kandidat -> 31.10.2026 22:00 UTC kandidat = 726 ditë 8h36m03.239s. Pas lock-ut 10 kandidatë: 5 first denial LOSS_STREAK_LIMIT, 3 QUOTE_INVALID_SPREAD, 2 SESSION_BLOCK. Të tjerët nuk janë automatikisht të tregtueshëm me heqjen e streak. S6a/S6b lock më 02.09.2024 21:00:00.465 UTC kandidat, megjithëse kishin më shumë sinjale dhe tregti. Të 17 portofolat e matricës së parë arritën lock; asnjë entry pas lock.

S11: në pesë episode të pavarura të bllokuara direkt nga lock-u i S0, 4 realizohen hipotetikisht veçmas dhe 1 refuzohet nga price bound. Tre humbje, një fitore; asnjë reset real ose sum i equity. Kjo nuk justifikon heqjen e mbrojtjes. Një fitore 20.01.2026 nuk mjafton për clearance.

## Kontrata e propozuar, e paaktivizuar
| Gjendja | Lejohet | Ndalohet / kalimi |
|---|---|---|
| NORMAL | hyrje vetëm pas të gjitha gates/risk | tre humbje të realizuara neto -> LOSS_LOCK |
| LOSS_LOCK | menaxhim/mbyllje e pozicioneve ekzistuese, rakordim order/intent/trade, read-only audit | asnjë rezervim/hyrje e re; jo reset nga restart, kalimi i ditës/javës ose kalimi i kohës |
| RECONCILIATION | identifiko episodin, audit net/gross/fee/financing, clock, spread, fill/slippage, transaction cursor dhe state | çfarëdo UNKNOWN/pozicion/margin/intent i parakorduar -> HARD_LOCK; pa retry të verbër |
| SHADOW_VALIDATION | vetëm vëzhgim i të dhënave të reja, sinjale/fill të modeluara në ledger të izoluar; kushte identike dhe kosto/stress | shadow nuk prek cash, streak, peak NAV, exposure, day loss ose ledger real. Nuk është order submission. Raporto real dhe shadow ndaras |
| REVIEW_READY | dossier me evidencë të mjaftueshme, kushtet e GJ1: holdout i pavarur, sample i mjaftueshëm për inferencë (<30 insufficient; 30 nuk është provë), pozitive neto pas kostove në stres dhe kontroll stabiliteti, version i ngrirë | asnjë auto-reset edhe nëse plotësohen këto. Në mungesë të provës mbetet në lock |
| REVIEW_DECISION | pronari miraton ose refuzon policy të re, me identitet, kohë, version, hash feedback/ledger dhe reconciliation cursor | ky studim nuk implementon rearm; një epoch i ardhshëm i autorizuar nuk duhet të fshijë historikun e humbjeve ose të resetojë drawdown/peak NAV. Mund të projektohet më pas rearm i automatizuar i kufizuar vetëm me kontratë të re dhe validim; asnjë urdhër live këtu |

Në GJ.4 mos përzgjidh variant vetëm prej net P/L apo numrit të sinjaleve. Krahaso strukturë, feasibility e hyrjes, R net, drawdown, mbulim, kostot dhe faktorët e korreluar në sample të pavarur. Për recovery autonom nevojiten state/transition kontrata, autorizim i kufizuar, cap risk i veçantë i aprovuar, test restart/reconciliation, dhe prova të reja; nuk vendosim prag cooldown apo risk arbitrar duke optimizuar mbi këto pak tregti. Ky është propozimi i projektimit, jo vendim operacional.
