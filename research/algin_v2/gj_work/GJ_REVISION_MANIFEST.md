# GJ — rishikimi i izoluar pas GJ.4 (para H), 13.12.2026

Parent main: `24c7bebc53a8ed7a0f38a38e2ba56119df58874e`. Miratimi: pronari kërkon të përfundojmë çfarë mbetet para një grupi tjetër. **Research only.** Nuk ndryshohen skedarët operativë, konfigurimet live/demo, lajmet, D/DH/E/Ë/F ose studimet e ngrira; asnjë urdhër brokeri, reset streak, rearm i automatizuar ose fillim grupi H/J. Modeli EVENT_DRIVEN_MT5_V1, RESEARCH_OFF është kushtor, jo certifikim; strict B.4 dhe strict news UNKNOWN mbeten. Këto specifikime ngrijnë variantet e reja para rezultateve; periudha është e parë më parë, jo holdout. Nuk selektojmë një "fitues" për live nga kjo periudhë.

## Matrica e ngrirë

| ID | Ndryshim | Kontroll |
|---|---|---|
| S0 | G6 origjinal | 46 ledger/cash/sequence/candidate parity |
| S6a | EMA alignment = trend_strength, dy pesha si prova GJ.3 | 46 parity vs GJ.3 |
| S6b | Hiq nga score alignment të dubluar, pesho barabar pesë metrikat e tjera si GJ.3 | 46 parity vs GJ.3 |
| R1 | CandleRules saktësi racionale, pa ndryshim në peshat | S0 vs R1 |
| R3 | R1 + S6b | R1/S6b veç; arsyetimi strukturor, jo P/L |
| R5 | S0 + S12b pre-intent observation | S0 vs R5 (një faktor) |
| R4 | R3 + S12b | R3 vs R4, R5 vs S0 |
| R4C1 | R4, exit slip 2 pip | stress R4 |
| R4C2 | R4, variable fee double | stress R4 |
| S0_SHADOW | një portofol i veçuar, vetëm sinjalet më vonë se lock S0 | asnjë ndarje cash/streak/NAV me S0 |
| R4_SHADOW | një portofol i veçuar, vetëm sinjalet më vonë se lock R4 | asnjë ndarje cash/streak/NAV me R4 |

R1: body=abs(C-O)/(H-L), wick=1-body nga fractions të OHLC të verifikuar; zero range doji. Doji <1/5; strong >=1/2; wick>3/5 quality .2; strong dhe wick<3/10 quality 1, strong tjetër .8, ordinary .5, doji .1. Kufijtë e vjetër matematikorë nuk ndryshojnë. Regresion mbi barin e saktë 20% nga GJ0. EMA dhe PatternFilters float, ATR/structure, trend/overextension, grade (60/80), risk, TP/SL, sesionet mbeten njësoj. R3 përdor vetëm një metrikë separation (trend strength, tashmë e normalizuar me ATR) në score; nuk hiqet trend gate. S6a është kontroll pozitiv/negativ diagnostik me dy pesha, jo rekomandim që dyfishimi është i vlefshëm.

S12b: vetëm first denial QUOTE_INVALID_SPREAD kur kuota e fundit pozitive në vlerë është bid=ask, fresh; flat, pa pending/halt. Pending observation, jo rezervim. Original confirmation+1800s deadline ekskluziv; asnjë zgjatje. Refuzo nëse quote i parë pozitiv ose i mëvonshëm gjatë vëzhgimit kalon cap 2.5 pip. Kuota më vonë se signal nis readiness; një kuotë e dytë e vlefshme me kohë >=1000ms pas fillimit të readiness konfirmon vëzhgimin. 1000ms është latenca ekzistuese e modelit, jo kalibrim nga 148/1202ms të vëzhguara. Zero ndërpret readiness; gap >20s ndërpret, kuota pas gap fillon përsëri observation. Nuk pretendon vazhdimësi ose tradeability brenda gap. Same-ms ordinal nuk e plotëson intervalin. Invalid/crossed/order regression bllokon integritetin. Në readiness: vetëm një rivlerësim i plotë original E/Ë/F, me quote aktuale, përsëri latencën origjinale 1s, bound, session, news, risk, account, TTL. Zero pas rezervimit anulon si baseline, kurrë retry; në bot real UNKNOWN do të kërkonte reconciliation. Supersession, deadline, halt dhe horizon terminal. Nuk ulen limitet e riskut.

## Rikuperimi i kontrolluar

Capture fillestar pas humbjes së tretë neto: hash/sequence/closed/postings/cash/peak/day loss/streak/reservations/halt/flat; snapshot sintetike, jo broker receipt. Vetëm locked, flat, pa unknown/halt ose reservations, me NAV known nis shadow validation. Dy ledger-ë shadow fillojnë nga kapital sintetik 10,000, me asnjë hyrje para lock-ut të prindit, vetëm candidate strictly later; një portofol i vazhdueshëm për secilin prind, risk limitet ekzistuese edhe në shadow, jo reset në çdo fitore/episod apo kombinim equity. Parent vazhdon të mohojë hyrjet: kontrolli i pandryshueshmërisë së streak/cash dhe receipt. Pas lock-ut edhe shadow nuk ka retry/rearm automatik. Shadow i realizuar në të njëjtin dataset NUK është independent holdout dhe NUK lejon entry. Recovery assessment hard lock për mungesë reconciliation; insufficient evidence nëse provenance/holdout mungon ose kampion <30 trade të pavarura; edhe kur kushtet e numrit plotësohen vetëm review manual i evidencës, JO autorizim. Një epoch i autorizuar i ardhshëm kërkon review të nënshkruar, broker/cursor reconciliation, exposure/protection, incidentet, risk bounds, validim prosp./stress/stability dhe ruajtje të historikut; ky prototip qëllimisht nuk implementon rearm.

## Inputs/acceptance/NO_GO
- 46 immutable MT5 archive/raw/M15 hashes via `g_work/inputs.json`, 105035436 ticks, 95235 bars, 2023-01..2026-10; G6 artifact 16592925646, SHA d3221893b2fb6ab4bfc64cabd1dbcfb93d1aa968bdba0cc564322bcb368852a0; GJ.3 artifact 16625997445 SHA 38f5a730f7082c249dfffa64f42dc9fa9ebbb0183a6c012f7faf8d178524803f. No new acquisition. Same source, session, query conditions and all costs; separate cost stress. Checks: unit invariants, monthly parity 3 scenarios, 46 hash-verified input batches, candidate traces, first/terminal, ledger, cash, quote timing and recovery isolation. Preserve halt/unresolved/UNKNOWN; not fake closes.
- Split 2023–24 exploration, 2025–26 retrospective; cross boundary separately. Report net/R/PF, counts, MFE/MAE, costs, drawdown observed, unknown NAV, sample adequacy and data limits. No extrapolation, no goal arbitrary trade count, no parameter sweep. Any materially different logic remains research only. New independent period must be frozen after candidate chosen without access; current dataset cannot be transformed into independent holdout.
- Provenance: G6 v20 M15 read-only reference (artifact 15022537585; reference only) and S5 read-only audit run 48840793426 had 2 complete overlap cases of 8; neither certifies MT5 execution order, timezone, tradeability or quote continuity. Raw MT5 not mixed with OANDA v20 prices; no synthetic fills. S10/S13 explicitly cannot be certified until normal closure/clock/tradeability independently documented. 123 untimed events unchanged. S15 BE/partial depends on J.3 event contract; no J work. Strict broker/time/calendar/data coverage not certified. If unavailable, record blocker, never manufacture PASS or data. No broker mutations. All execution/tests in GitHub Actions.
