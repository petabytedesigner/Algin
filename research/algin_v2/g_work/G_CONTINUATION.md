# G.5–G.9 — Vazhdimi i backtest-it, 10.12.2026

**Grupi G mbetet HAPUR / BLLOKUAR për backtest financiar kronologjik; GJ nuk është nisur.**
G.1–G.4 janë përfunduar vetëm për mekanizmin. Ky raport zëvendëson pikën e rifillimit GJ.1 të datës 09.12.2026. Radha: G.6 (evidenca e kuotave); pastaj G.8 dhe G.9.

## G.5 — Auditimi i plotë i hyrjes (MBYLLUR)

Run [48607665427](https://github.com/petabytedesigner/Algin/actions/runs/48607665427), commit `adaaf885f8f3736110193e2a4171524ab2edacb5`, PR #49. 20/20 teste G; 46/46 ZIP/CSV/M15 hashes dhe numra rreshtash u kontrolluan në job-in coverage. 105,035,436 tick, 36,025,386 zero (34.2983%), 69,010,050 pozitivë, 95,235 M15 (4,736 zero-only, 42,416 mixed, 48,083 positive-only). Përputhet me B.4. 12,459,560 seri zero; më e gjata 39,288 tick; span max 30,598,915 ms. 194,437 intervale midis tick-eve raw >20s; 246,636 intervale midis kuotave pozitive >20s (84,025 me tick zero ndërmjet, 162,611 pa zero ndërmjet). Këto përfshijnë edhe kufij seancash/fundjava dhe s'janë numër i certifikuar gap-esh kur tregu ishte i hapur. 792,098 tick me të njëjtën kohë millisecond; identiteti ordinal ruhet. 46 raporte mujore të lidhura me SHA; cross-month gap atribuohet te tick-u pasues.

## G.6 — Trajtimi dhe burimi (BLLOKUAR)

B.4 dokumentoi katër kontrolle me 4,829 tick, 3,397 zero, të riprodhuara identike nga MT5. Kjo përjashton një shpjegim të thjeshtë të normalizimit në mostrat, jo shkakun intern të feed-it; ask=bid pozitiv nuk provon mungesë likuiditeti ose kuotë të ekzekutueshme. Nuk ka imputim ose spread artificial. Kontrata B4_execution_exceptions.md mbahet: zero quote nuk mund të ekzekutojë; në pozicion të hapur me interval të pasigurt rezultati mbetet UNKNOWN; risku nuk lirohet; mungesa >20s zbatohet sipas politikës ekzistuese, jo kufi i certifikuar i brokerit. Nuk ndryshohet SL/TP, sesioni, scoring, kostot, risku, latenca ose kalendari.

Mostër e pavarur publike Dukascopy (vetëm lexim, pa kredenciale, pa transaksione): [48608718800](https://github.com/petabytedesigner/Algin/actions/runs/48608718800), commit `1c7cf70b9b649cd22d303b60c61ccdd79ec57f7d`, 3 orë (09 dhe 10 UTC 27.09.2023; 12 UTC 01.10.2026), 3/3 HTTP 503, 0 mostër e dekoduar. Nuk është provë se data mungon. Artifact 16434537188 SHA256 e726f68dc13ac4dacf40105cadb8debb125bbcc26ddb0aa6a4db1a464773b101. Workflow i përkohshëm ruhet në commit historik, jo në inventarin aktiv, sepse auditimi ekzistues i workflow-ve kërkon regjistrim; nuk ndryshuam auditin. Dokumentacioni [Dukascopy Historical Price Data](https://wiki.dukascopy.com/en/development/data-export) përshkruan edhe S3 Requester Pays (kërkon autorizim/llogari, nuk u përdor). [HistData specification](https://www.histdata.com/f-a-q/data-files-detailed-specification/) përshkruan tick Bid/Ask me EST fiks; disponueshmëria dhe cilësia e periudhës nuk janë verifikuar. [OANDA candlestick](https://developer.oanda.com/rest-live-v20/instrument-df/) ofron OHLC Bid/Ask/Mid; OHLC nuk rikrijon rendin e tick-eve ose ekzekutimin. Asnjë burim i ri nuk u adoptua.

Një burim alternativ duhet kualifikuar si **dataset i veçantë**, me autorizim për përdorim, origjinë, hash-e, kohë UTC/offset të dokumentuar, tick bid/ask dhe rend/ordinal, 46 muaj mbulim, gap dhe spread audit, kontratë kostosh/ekzekutimi, test kauzal, jo bashkim arbitrar me MT5. Pozitiviteti i spread-it nuk certifikon tradeability OANDA. Nëse nuk sigurohet burim/evidencë shtesë, vetëm një skenar i deklaruar me supozime (me miratim të ndryshimit të kontratës) mund të ekzekutohet; ai nuk është backtest i verifikuar i feed-it origjinal.

## G.7 — Diagnostika e të gjithë kandidatëve (MBYLLUR për auditimin e ekzekutuar)

Mekanizmi coverage.py ekzekuton çdo kandidat të njëjtë në llogari sintetike të pavarur 10,000 USD, duke përdorur të njëjtin DH/E/Ë/F dhe të njëjtën kuotë para vendimit. Nuk është reset i portofolit të ndalur. 22/22 payload-e kandidatësh përputhen identik me baseline; secila episode ka tërë journal-in, hash-e, rezultat, gjurmën e vendimit. 5,606 evente F të riaplikuara dhe të verifikuara në mënyrë të pavarur, 46 raporte coverage me zinxhir SHA256 të verifikuar.

- 13 NO_ENTRY: 6 SESSION_BLOCK, 5 QUOTE_INVALID_SPREAD, 1 NO_ENTRY_STALE_QUOTE, 1 NO_ENTRY_PRICE_BOUND.
- 9 hyrje: 8 CENSORED_UNKNOWN (6 QUOTE_GAP, 2 UNUSABLE_QUOTE), vetëm 1 RESOLVED_MODELED (2024-11-04 12:30 UTC kandidat, net -44.22848 USD, **vetëm episode e pavarur**, jo P/L i portofolit).
- Tetë episode të papërcaktuara mbajnë rezervimin 50 USD secila brenda llogarive të izoluara; nuk mblidhen në një llogari, nuk i trajtojmë si zero P/L.
- Modeli i mëparshëm anulon pending në kuotë zero edhe para latencës; kjo është sjellje konservative e skenarit ekzistues, jo evidencë se s'kishte hyrje të mundshme. Nuk ndryshohet për të rritur numrin e hyrjeve. C strict/UTC MT5, tradeability, kosto të brokerit dhe BE/partial nuk certifikohen. 123 ngjarjet pa UTC mbeten siç janë. Diagnostika ka raporte mujore hash-chain; rifillimi për portofolin është i verifikuar, jo një restart i cross-job i diagnostikës së re.

## G.8 — Riekzekutimi i portofolit (BLLOKUAR për përfundim financiar)

Historical job SUCCESS; 46/46 muaj, 22 kandidatë, 405 evente F, ledger SHA256 `e8dcad39e0091a589abb46ac649f583b26099994467a00d1ae6f1f8d2ad0e7aa` identik me #48425007081. Artifact 16435666798 SHA256 c3a31da933d661a91f2c7b0868c591bb5c980d4044494cf6be41ce32a0a5e1b9; tail checkpoint a42ae17635c2a90b5455340b6683f127c8a4b10640063a1c3ed4b157c1ca3af8. Verifikim i pavarur: 46 checkpoint-e, 184 skedarë hash, 405 evente. Ndalimi identik: 27.09.2023 09:49:13.697 UTC kandidat, bid=ask=1.05582000, ordinal 0 flags 134; 50 USD rezervim; cash 9998.62602 USD vetëm cash pas tarifës së hyrjes, NAV null; 21 EXCLUDED_AFTER_HALT. Nuk ka pozicion të mbyllur në portofolin kronologjik. Një run teknik SUCCESS nuk nënkupton backtest financiar të plotë.

## G.9 — Pranimi (BLLOKUAR)

Nuk llogariten fitim total, win rate, drawdown final, ROI, kapital final ose një kurbë equity nga episode të izoluara. Evidenca e plotë numerike: [G_coverage_evidence.json](G_coverage_evidence.json), artifact coverage 16435348655 SHA256 e49550903af7f22e5aad11e0228312fc18d6bea7adbd1a320647a70064b21964, tail raporti f6aeaa511e63a8a9d3d1a867cba036cfa3b5143833c9ba26ac211a7273e3fc61. Artifact-et e të dy jobs skadojnë sipas metadata 10.03.2027; origjinalet MT5 nuk janë ndryshuar. Nuk ka broker order, feed të përzier, ndryshim operative, optimizim, apo kalim GJ.

**Pika e rifillimit G.6 (përditësuar 11.12.2026)**: auditimi [G6_OANDA.md](G6_OANDA.md) i 14 rasteve dhe prova e autorizuar [G6_S5.md](G6_S5.md) (8/8 HTTP 200, run 48840793426) përfunduan. 1,015/1,440 slot-e S5 të pranishme, volume dhe MID OHLC përputhen 8/8 me M15, por bid/ask ndryshojnë; nuk bashkohen me MT5. Hapi pasues: vendim i shprehur për skenar të veçantë historik me supozime të ngrira, duke ruajtur strict B.4 dhe burimin MT5; jo mbledhje automatike shtesë. G.6/G.8/G.9 mbeten BLLOKUAR; GJ.1 nuk është nisur.
