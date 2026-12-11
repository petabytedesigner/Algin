# G.6 — Rishqyrtimi OANDA/MT5, 11.12.2026

**Status: diagnostika e re MBYLLUR; G.6, G.8, G.9 ende BLLOKUAR për backtest të certifikuar. GJ nuk është nisur.** Nuk ka zëvendësim të OANDA-s, imputim ose ndryshim të strategjisë, riskut, lajmeve, parametrave apo kontratës B.4.

## 1. Burimi dhe prova

OANDA MT5 EURUSD (historik demo read-only, raw `COPY_TICKS_INFO`) dhe OANDA Practice v20 EUR_USD M15 MBA janë dy regjistrime të dallueshme të çmimeve nga i njëjti broker; nuk provohen çmime ose kushte identike për llogarinë. B.4 kontrolloi 4/4 mostra INFO rresht për rresht identike, 4,829 tick, 3,397 zero; ALL count përputhej. Kontrolli nuk provon shkakun intern të feed-it. Dokumentacioni [MqlTick](https://www.mql5.com/en/docs/constants/structures/mqltick) dhe [CopyTicks](https://www.mql5.com/en/docs/series/copyticks) shpjegon bitet e ndryshimeve dhe vlerat e mbartura. Pozitive bid=ask nuk është bid=ask=0. 128/1024 nuk interpretohen si prova likuiditeti/tradeability. Sipas provës G.5, për 36,025,386 zero, maska flags&6: 2 = 5,150,859; 4 = 5,270,612; 6 = 25,603,915 (71.07%); 0 = 0. Hash i B4_flags.csv në backup dhe HANDOFF_SHA256SUMS.txt përputhet (cfcf22b5ee1c4e86b90d866f4056e2e05407fa57e42e025ab1075a31779b53bd). B.4 nuk ka gjetur ndryshim të çmimit pa bitin përkatës. Flags nuk provojnë ekzekutueshmërinë dhe nuk lejojnë krijimin e anës tjetër të kuotës.

Zero spread ndryshon fort ndër muaj: 2023-09 72.713%, 2024-09 16/1,067,725 (0.0015%), 2025-06 43/2,141,449 (0.0020%), 2026-06 54.412%. Evidencë për mospërputhje/regjime, jo për shkakun teknik të tyre.

## 2. Auditimi i rasteve konkrete në Actions

- Baza e pandryshuar: `2aef322ccb790833e001622d8217e347edf6cb2b`. Dega e izoluar `research/algin-v2-g6-oanda-2026-12-11`.
- Run fillestar [48787313877](https://github.com/petabytedesigner/Algin/actions/runs/48787313877): job audit dështoi për tzdata që mungonte (PYTHONTZPATH bosh); korrigjuar vetëm instalimi i varësive.
- Run [48787441947](https://github.com/petabytedesigner/Algin/actions/runs/48787441947), commit `c87e46ea1e60d29b42eb342a13f3cee37c257252`: unit SUCCESS dhe oanda-audit SUCCESS; historical/coverage qëllimisht SKIPPED. 14 raste të përzgjedhura nga rezultatet ekzistuese (8 censored, 5 refuzime zero, 1 kontroll resolved), 12 muaj raw, 33,646,807 tick, 12,244,218 zero. Për secilin muaj u verifikua ZIP SHA-256, madhësia, raw SHA-256, numri i tick dhe zero; për secilin rast SHA i trace, timestamp/ordinal dhe kuotat konkrete. Dritare +/-300 s, vetëm diagnostikë, jo ekzekutim i ri.
- OANDA M15 MBA artifact 15022537585; ZIP SHA256 ae8131588a318e8e2191b8721aad2572a8cb93b31d7918e4018f370a44cc1612, payload SHA256 b48e0f98a2fe948d83afd1d384ae8b23e28b04c1275425c06b543cf75dce5466, 95,320 qirinj, të verifikuara. Referenca është e kufizuar në UTC kandidat; M15 OHLC nuk përcakton rendin e tick-eve.
- Artifact G6 16523177673, ZIP SHA256 04b5592b40ed3612bee2877f881e5008c441ab5c5199cdc31ebd4453e33a8c34; raporti JSON SHA256 4c42437196a036c7fe28f62b3359534f9eae74e850974123aa938209ec4861c7, rikontrolluar pas shkarkimit. Skadon 11.03.2027. [Evidenca e ruajtur](G6_OANDA_evidence.json). Kodi i veçuar [oanda_audit.py](oanda_audit.py) nuk thërret brokerin; vetëm lexon artifacts të ekzistuara.

| UTC kandidat i halt | Shkaku strict | Interval raw (s) | M15 OANDA: prekje e kufijve SL/TP në anën e ekzekutimit |
|---|---|---:|---|
| 27.09.2023 09:49:13.697 | UNUSABLE_QUOTE | 3.415 | SL po, TP jo (i gjithë qiriri) |
| 29.12.2023 21:03:21.016 | QUOTE_GAP | 26.025 | asnjëri |
| 26.06.2024 19:29:33.183 | QUOTE_GAP | 20.119 | asnjëri |
| 02.09.2024 18:30:29.067 | QUOTE_GAP | 51.342 | asnjëri |
| 27.02.2025 00:46:01.149 | QUOTE_GAP | 24.256 | asnjëri |
| 15.01.2026 05:00:40.367 | QUOTE_GAP | 20.385 | asnjëri |
| 20.01.2026 03:15:56.631 | QUOTE_GAP | 25.816 | asnjëri |
| 10.02.2026 03:46:16.137 | UNUSABLE_QUOTE | 3.507 | asnjëri |

Interval raw = diferenca ndërmjet tick-ut të fundit përpara anchor dhe tick-ut të parë në/pas anchor, jo domosdoshmërisht downtime. Të gjashtë gap-et janë brenda qiririt të referencës dhe 20.119–51.342 s; kuotat e referencës janë brenda kufijve SL/TP për gjithë M15, jo dëshmi e rrugës MT5. Në të dy ndalimet zero tick-u i parë pozitiv pas anchor vjen pas 27 ms dhe 22 ms respektivisht. Në rastin e parë SHORT SL=1.05630, OANDA M15 ask high 1.05646: prekje diku në 09:45–10:00 UTC, nuk dihet koha ose fill-i. Kjo ndalon inferencën që pozicioni ishte patjetër i sigurt dhe nuk lejon plotësim të SL.

Të 14 qirinjtë e anchor-it kanë spread pozitiv në open/close 1.4–1.7 pip; ky dataset i attested filtrohet për open/close pozitiv. Krahasimi nuk provon që të gjitha kuotat brenda qiririt janë pozitive. Në 5 refuzimet zero, kuota pozitive pas momentit të vendimit shfaqet pas 0.793s, 8.509s, 0.002s, 0.057s, 0.368s; kjo nuk autorizon lookahead ose riplanifikim pas sinjalit pa kontratë të veçantë.

## 3. Shkaku i bllokimit dhe kufizimet

`e_work/policy.py` (quote_max_seconds=20, 0<bid<ask), `risk/trade_plan.py` (freshness dhe ask>bid), `ee_work/model.py` (max_quote_gap_seconds=20) dhe `g_work/replay.py` (halt pas 20s pa tick, halt menjëherë në zero me pozicion të hapur) zbatojnë një politikë konservative të projektimit. Freskia e një kuote për hyrje nuk është e njëjta gjë me mbulimin e rrjedhës së historikut gjatë pozicionit. CopyTicks INFO është seri ndryshimesh Bid/Ask; intervali pa ndryshim nuk certifikon as humbje të të dhënave as vazhdimësi të brokerit. Një tick pozitiv nuk certifikon `tradeable`. OANDA [v20 pricing stream](https://developer.oanda.com/rest-live-v20/pricing-ep/) kufizon publikimin në 4 çmime/sekondë dhe nuk është dokumentacion për MT5; nuk duhet barazuar me çdo tick MT5.

Nuk ka provë që 36M kuotat janë të korruptuara, por as provë që janë të gjitha të ekzekutueshme. Nuk ndryshohet rregulli 20s ose spread zero mbi bazën e këtyre 14 rezultateve. Nuk nxirret performancë, nuk bëhet tuning i bazuar te këto raste dhe nuk zëvendësohet OANDA.

## 4. Pika e rifillimit G.6

- Mbaj dataset-in OANDA MT5 origjinal dhe arkivin v20 veçmas. Përdor evidencat e reja për të dalluar mungesën e kuotës së freskët për hyrje nga pasiguria për pozicion të hapur. 123 ngjarje pa UTC mbeten siç janë.
- Burimi v20 [mbështet S5/M1 OHLC](https://developer.oanda.com/rest-live-v20/instrument-df/); një provë e vogël, read-only me EUR_USD historik rreth 8 anchor-eve, mund të ngushtojë intervalet (disponueshmëria nuk është verifikuar). Mos përdor sekrete brokeri nga push/PR; Category12 ka operator-only main workflow dispatch. Nuk është kryer asnjë kërkesë e re brokeri në G.6 gjatë këtij auditimi. Çdo mekanizëm i ri GET me kredenciale duhet të respektojë të njëjtën ndarje/autoritet. Edhe S5 nuk provon rend, tradeability/fill MT5.
- Nëse evidenca shtesë mbetet e pamjaftueshme, kërko vendim të shprehur për një skenar të ndarë me supozime të ngrira, që ruan kontratën strict, nuk pretendon certifikim dhe nuk lirimin riskun në situata të pazgjidhura. Para ndryshimit përcakto semantikën e hapave, freskinë e hyrjes, trajtimin e zero/gap, koston, kufijtë e paqartësisë dhe provat e regresionit. Mos kaloni G.8/G.9 apo GJ mbi një rezultat të supozuar. 

**Përditësim pas provës S5 (11.12.2026):** hapi i mësipërm u ekzekutua me autorizim vetëm për lexim në Action #48840793426, 8/8 HTTP 200. Shih [G6_S5.md](G6_S5.md) dhe [G6_S5_evidence.json](G6_S5_evidence.json). Diagnostika përfundoi; G.6 mbetet i bllokuar për certifikim. Hapi i radhës është vendimi i pronarit për model të veçantë historik me supozime të ngrira, pa ndryshuar strict.
