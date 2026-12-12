# ALGIN v2.0 — GJ.0: auditim i shkaqeve, jo optimizim (12.12.2026)

Baza e pandryshuar: `main bd05344db1436098b5ef09652d26468d2e82e71e`, G.8/G.9 `ea1e8a577a6e5afb3f9cedb300795da3125e4ca3`, [run 48918343745](https://github.com/petabytedesigner/Algin/actions/runs/48918343745). Pronari miratoi auditimin GJ.0 para GJ. Nuk ndryshohen kodi operacional, politikat, inputet, urdhrat, baseline strict B.4 apo kontrata G6. Analiza e të njëjtës periudhë tashmë të shqyrtuar është eksploruese, jo holdout i paprekur. Shkaku i provuar i refuzimit ≠ përfitim i provuar nga heqja e tij.

## GJ.0a — inventari i vendimeve dhe lidhja me evidencën

Referencat burimore të versionuara: [D R1–R4](../design/burime/D/D_Mbyllja_2026-12-09.md), [specifikimi numerik D](../design/burime/D/D_specifikimi_propozim_2026-12-09.md), [DH](../design/burime/DH/DH_Raporti_2026-12-09.md), [E](../design/burime/E/E_Raporti_2026-12-09.md), [G6](../g_work/G6_EVENT.md), [rezultati G](../g_work/G_EVENT_RESULT.md). Për çdo rregull: gjendja e vërtetuar, vendimi i propozuar dhe prova që duhet të paraprijë miratimin. P0 = mbrojtje/kufizim vlefshmërie, P1 = rishikim i lartë, P2 = matje dytësore. P1 nuk do të thotë heqje.

| ID | Vendim i ngrirë | Gjetje / mekanizëm | Propozim për GJ, jo ndryshim i miratuar |
|---|---|---|---|
| D1a | Pivot 2+2 strikt dhe vetëm i fundit | Nuk numërohet universi i pivotëve të tjerë ose equal highs/lows | P1: numëro close-cross me pivot të konfirmuar alternativ, pa lookahead; ruaj identitetet |
| D1b | Zonë ±0.20 ATR_ref; depërtim ≤30% | Maks 0.12 ATR nga skaji; pivot (50%) refuzohet | P1: test R1b 50%, më pas vetëm nëse ka evidencë zonë më e gjerë; izolim nga afati |
| D2a | Cross dhe buffer .05 ATR në të njëjtin qiri | Kalimi gradual përtej P pastaj buffer nuk kualifikohet | P1: numëro kalime graduale aparte, pa wick-only ose future information |
| D2b | BOS/CHoCH/UNCLASSIFIED etiketa, pa efekt direkt score | 1/10/11 nga kandidatët | P1: krahasim i klasave, jo etiketim artificial BOS |
| D2c | ATR_ref SMA 14 TR para breakout; zonë immutable | Korrigjon baseline live që rindërton zonën me ATR të fundit | P0: ruaj snapshot, parity para integrimit |
| D3a | 4 qirinj pas breakout | 2523 EXPIRED; vetëm arsyeja terminale në log fillestar | P1: mat prekje / depth / afat veç; test 8 bare vetëm si variant kërkimor |
| D3b | Close strikt jashtë zonës, drejtim i trupit | 68 expiry terminale DIRECTION_OR_CLOSE | P1: ndaje drejtim nga close; mos prano breakout vetëm me wick |
| D3c | Body/range ≥.20; dy wick ≤3×body | 14 doji, 1 wick terminal | P2: mat overlap me CandleRules; ruaj rregullin e njëjtë në dy rrugët |
| D3d | Close përtej kufirit të largët invalidon | 2893 STRUCTURE_CROSS | P0: mbrojtje strukturore; test semantikë vetëm me kontratë stop të re |
| D3e | Retesti i parë strukturor konsumon setup edhe kur nuk kalon trend/score | 633 konsumime pa kandidat | P1: test lifecycle që lejon vëzhgim të mëtejshëm para skadimit vetëm kur asnjë intent/entry; kurrë retry në outcome unknown |
| DH1 | Setup i ri i drejtimit zëvendëson të vjetrin para gates | 634 superseded | P1: krahaso shadow i vjetrit pa hyrje të dyfishta dhe arbitrazh determinist |
| DH2 | Latest confirmed pivots + history max 200; min 50 | 22,218 warmup; history reset në çdo discontinuity ose unusable bar | P1: klasifiko gap normal vs i pasigurt; mos sajo OHLC; ruaj setup invalidim/UNKNOWN |
| DH3 | SQLite event/state/outbox + ID immutable | Restart, konflikt dhe unikalitet të mbrojtur në prototip | P0: mos hiq idempotencën, dedup rezervimet dhe rakordimin |
| D4a | EMA20/50 drejtim i njëjtë | 527 të përbashkëta me overextension/reset, ndarje nga observer | P1: vlerëso secilën shenjë, veç BOS/CHoCH |
| D4b | abs(price−EMA20)/ATR >1.5 bllokon edhe kur drejtimi i saktë | Ndalon edhe trend të fortë; reset është nënbashkësi e overextended | P1: mat direction vs overextension vs overlap; test version pauses |
| D4c | Trend strength EMA separation/(2 ATR); EMA alignment separation/(1% EMA50) | Matje të korreluara; alignment mean .0352 në 116 | P1: kalibrim dimensionless i verifikueshëm dhe test pa dyfishim |
| D4d | ATR normalized ratio; score në 1 për ratio <.001 | Mean .9970 në 116 → pak diskriminim | P1: mat shpërndarje, mos e trajto si cilësi automatike; mos hiq stop ATR |
| D4e | Structure spacing 0.4/0.7/1 | 97 nga 116 score me spacing .4; klasifikimi nuk ndikon | P1: mat varësinë nga swing i fundit dhe strukturë ekonomike, jo thjesht hapësirë |
| D4f | Retest/candle quality + doji | Retest quality .8344; candle .5776; hard gate + score | P1: analizë e penalizimit të dyfishtë, jo heqje e verbër |
| D4g | Pattern 5 candles: narrow, inside, directionless, against, spike | 12 hard reject pas trend; sub-threshold ×.85 (deri tri herë) | P1: mat secilin dhe overlap, test vetëm peshën e penalizimit |
| D4h | 6 pesha të barabarta; Grade A≥80 B≥60 C≥40; C/D monitor | 22 B, 80 C,14 D; max 74.1513. Vetëm no penalty jep 28 B aritmetikisht | P1: kalibro metrikat përpara pragjeve; C shadow, jo urdhra |
| E1 | London/NY 08–17, Tokyo 09–18, DST IANA dhe java NY | 6 SESSION_BLOCK; clock MT5 kandidat | P1: analizë sesioni dhe gap; vetëm variant research për orë jashtë, pa pretendim broker tradable |
| C/E1 | RESEARCH_OFF; strict [T−10,T+10), mask vetëm sensitivitet | 0 nga 22 kandidatë në maskën 10 min; strict UNKNOWN | P0: kalendari ruhet, 123 pa UTC nuk improvizohen; mask ≠ clearance |
| E2a | TTL 30 min nga confirmation closed; account/quote age ≤20s | 1 pending skadoi në freshness; quote freshness duhet ruajtur | P0: mos përdor stale/future; test pritjen e një quote të re pa rezervim |
| E2b | Spread pozitiv ≤2.5 pip; quote zero bllok | 5 QUOTE_INVALID_SPREAD direkt | P0: mbaj zero jo-ekzekutues; audit vetëm pritje kauzale për quote pozitive brenda TTL |
| E3a | A 1%, B .5%, caps total/instrument/currency 1%, daily 2%, DD 5%, 50% margin | Asnjë refuzim i parë nga këto në 22; jo provë se s'kanë efekt | P0: mos rrit risk për aktivitet; ruaj cap dhe rezervime |
| E3b/F | Loss streak 3, vetëm profit net reset | Gjendje absorbuese pas 04.11.2024; 5 first reason, 10 kandidatët pas kësaj date nuk hynë; 5 të tjerë refuzuar para risk | P0/P1: ruaj lock real; harto protokoll i autorizuar rearm; shadow episodes pa kapërcim risku |
| E3c | SL max(1.5 ATR,3 pip, distancë strukturore +1 pip); TP 3R gross | 4 SL,1 TP; kampion insuficient; 1 SL tejkaloi rezervimin | P1: MFE/MAE dhe net R me kostot, jo ngushtim stop nën invalidim; test gap |
| E3d | Njësi floor, conversion bounds, risk capital min(NAV,balance) | Stop gap s'garanton rezervimin | P0: ruaj bounds, mos clamp humbjen, mos liru risk pa rakordim |
| Ë | Latency 1s, bound 2 pip, exit slip 1 pip, komision/financing | fee 14.53508 + financing 4 = 18.53508; gross −53.36666 | P1: sensitivity i fiksuar, ndryshimi mund të ndryshojë fill dhe rrugë risku |
| G | Një pozicion/pending, full SL/TP, vetëm EUR/USD M15 | 0 refuzime të para për pozicion në këtë sample; BE/partial jashtë | P1: BE/partial vetëm model J.3 i verifikuar; kontekst H1/D/W grup P |
| B/Ç | MT5 midpoint për qirinj, bid/ask për execution, UTC kandidat Helsinki | 4,736 bare zero-only; 36,025,386 zero; strict UNKNOWN | P0/P1: mos përziej OANDA me MT5; gap/zero raportohen; verifiko provenance veç |
| F/G | Event-based: zero/interval jo mark/fill; NAV sample e kushtëzuar | 79 zero TP touches, 0 SL, 16 NAV unknown; 376 gaps >20s me pozicion | P0: ruaj strict UNKNOWN veç; conditional ≠ real broker |
| Integrim | Runtime Strategy.evaluate_signal vs DH Scanner | ATR i fundit vs snapshot; recent 10 bare gap vs 50 contiguous; double retest; gate order dhe state ndryshe | P0: parity e motorëve, versionim në H/I/J, pa pretendim operim nga prototipi |

## GJ.0b–f — evidencë e riprodhueshme

`audit_trace.py` kontrollon SHA256 të të dy ZIP-eve, lidh receipt/result, verifikon chain e 46 checkpoint-eve dhe 184 skedarëve, rakordon çdo breakout me një terminal, liston 22 kandidatët me timeline dhe klasifikim, nxjerr grading exact Fraction. [GJ0_trace_evidence.json](GJ0_trace_evidence.json) është output i versionuar. Numrat e pivotit/score nuk janë performance counterfactual. `scan_diagnostics.py` lexon vetëm arkivat e ngrira, vëzhgon çdo retest të kërkuar nga Scanner dhe flag-et e trendit/pattern, kthen **rezultatin origjinal**; kontrollon barazinë e plotë të gjurmës së scanner-it dhe kandidatëve për çdo muaj. Nuk ndryshon snapshot/state apo ekzekutim. Për flags që mbivendosen, mos i mbledh si denominues të pavarur. Për diagnozë të attempt-eve, vetëm bare të arritura nga lifecycle ekzistues; setup-et pas terminalit nuk simulohen.

### Funnel (pa përzierje denominuesish)

- 105,035,436 ticks → 95,235 M15; 22,218 warmup; 6,760 breakout = 2893 invalidated +2523 expired +634 superseded +55 UNKNOWN +655 consumed; 0 aktive në fund.
- 655 consumed = 527 TREND_OR_RESET +12 PATTERN_OR_CANDLE_REJECTED +80 Grade C +14 Grade D +22 B. 116 score të llogaritura, 0 A. 22 = 11 long,11 short; 1 BOS,10 CHoCH,11 UNCLASSIFIED.
- Në qiriun **e katërt/terminal** të 2,523 skadimeve: 2,440 NO_TOUCH_OR_DEPTH = 1,809 NO_TOUCH +96 depth (30%,50%] +228 (50%,100%] +307 >100%. Kjo nuk numëron prekjet në qirinjtë pararendës; **nuk provon** se 631 do të bëheshin sinjale. 68 direction/close,14 doji,1 wick.
- 116 score: mesatare EMA .0352, trend .3452, structure .4543, retest .8344, candle .5776, ATR .9970; A/B 22. Pa pattern multiplier aritmetikisht 28 B, 87 C,1 D: 6 C→B,13 D→C, 0 A. Nuk është variant ekzekutuar.
- 22 candidate → 6 reserve → 5 fill/close +1 stale cancel. 16 pa rezervim: 6 session,5 zero,5 loss streak. 5/22 trades, 1 fitore/4 humbje, −71.90174 USD; gross −53.36666 / fees 14.53508 / financing −4. Drawdown i sample 1.526377% jo garantuar; humbja 02.09.2024 −61.82893 vs risk 50.17013995.
- 2023 Jan–Tet: 13,653/20,789 warmup (65.67%), zero ticks 72.75%; 254 breakouts dhe 1 candidate; Nov–Dec 400/4,036 warmup (9.91%), 355 breakouts dhe 3 kandidatë. 2024: 2,695/24,944 (10.80%); 2025 3,118/24,745 (12.60%); 2026 2,352/20,721 (11.35%). Ky kontrast sugjeron ndikim të cilësisë së burimit dhe resets, jo provë shkaku e vetme. Zero-only 4,736; single-tick mund të mbivendoset. Nuk bashkohet OANDA.
- 46 muaj të përfunduar nuk do të thotë 46 muaj të certifikuar. Strict B.4: 1 pozicion i pazgjidhur, 21 kandidatë excluded after halt, final NAV UNKNOWN. Prova G.7 me episode: 9 hyrje, 8 censored, 1 zgjidhur; nuk është portofol dhe nuk përzihet me NAV e G.8.

## GJ.0g — rekomandim dhe rend

1. Ndaji matjet e cilësisë së të dhënave, signal funnel dhe aftësinë e ekzekutimit. Së pari mbulo flags realë, retest attempt, lifecycle, dhe parity të scanner-it; pastaj variante.
2. Kalibrim i GJ zhvillohet vetëm me variante të versionuara të pavarura, një faktor në herë, veç kombinimet e pararegjistruara. Krahaso edhe refuzimet, jo vetëm fitimin. Shadow sinjal ≠ tregti; nuk rritet risku për të prodhuar activity.
3. Para GJ.3 mbyll GJ.1: ngrije skenarët, ndarje kronologjike, kriteret dhe kufizimet. Periudha 2023–2026 tashmë është parë; një ndarje e saj nuk është holdout pristine. GJ.4 mund të deklarojë evidencë të pamjaftueshme, jo premtim fitimi.
4. Korrigjimet e prototipit nuk hyjnë automatikisht në runtime. Kur miratohen, integrimi i kufizuar dhe parity, pastaj GJ/forward. Pa urdhra ose autorizim operational.

## Rezultati i skanimit të plotë të GJ.0 në GitHub Actions

[Actions 48992011561](https://github.com/petabytedesigner/Algin/actions/runs/48992011561), commit `27bfa233aa1303fe1dec84acbbbd433698102e4d`, diagnostics SUCCESS: 4/4 teste kufijsh, artifact trace identik, 46/46 muaj exact trace + candidate payload parity. U shkarkua [artifact 16623934409](https://github.com/petabytedesigner/Algin/actions/runs/48992011561/artifacts/16623934409) (expires 12.03.2027), SHA256 `301f45fc79652592f60e308d300be9042af5ee795b27dba3f8df016f9d385bb1` dhe u kontrollua kundrejt metadata; `trace.json` identik byte për byte me evidencën e versionuar; 46 hash-e mujore Scanner u rakorduan lokalisht. `scan.json` SHA256 `df46f3cf2948a2b8ae0e5e87e5f6952c54200e3d46adffd5b83aadeb8febfdfe`. Për ruajtje të qëndrueshme: [GJ0_scan_summary.json](GJ0_scan_summary.json) dhe [GJ0_gate_events.jsonl](GJ0_gate_events.jsonl) formojnë output-in origjinal; lexo summary, vendos gate_events = lista e JSONL dhe serializo me json.dumps(indent=2,sort_keys=True)+'\n' për të rikrijuar scan.json identik.

### Shkaqet e trendit të ndara (655 retest-e strukturore)
- 527 refuzime TREND_OR_RESET: 277 EMA_DIRECTION, 327 OVEREXTENDED, ndërprerja/intersection 77. Ekskluzive ndaj këtyre dy flamujve: **200 vetëm direction, 250 vetëm overextension, 77 të dyja**. 96 RESET janë nënbashkësi e overextended; nuk janë një kufizim i tretë i pavarur.
- 36 raste të trendit edhe me pattern hard reject (4 inside cluster, 23 ranging, 1 against trend, 8 spike). Ky është diagnostikim me drejtim të kërkuar, jo vendim i ri (rregulli real nuk arrinte deri te pattern).
- Nga 128 që kaluan trend: 12 hard rejects (7 ranging,4 spike,1 doji), 116 kaluan. Dhjetëra vendime shumëzuese nuk shpjegojnë vetë 527.

### Defekt i riprodhuar numerik, jo thjesht hipotezë
`dh_work/model.py:retest` përdor Fraction dhe pranon body/range = 1/5 inkluziv. `strategy/candle_rules.py:evaluate` pas konvertimit float e trajton të njëjtin kufi si doji në dy retest-e (2024-09-18 22:30 dhe 2026-09-09 06:45 UTC kandidat). Ratio exact 1/5; float përkatësisht 0.19999999999911183 dhe 0.19999999999967702. Rasti i parë gjithashtu direction/ranging dhe refuzohet në trend; rasti i dytë është refuzim direkt DOJI. Korrigjim i propozuar: një kontratë kanonike e pragjeve (tick/rational/decimal policy, jo epsilon arbitrar), parity në të dy rrugët. Nuk korrigjohet baseline pas faktit. Shih [GJ0_boundary_defects.json](GJ0_boundary_defects.json).

### Retest dhe warmup
- 17,817 vëzhgime unike setup×qiri: 7,745 pa prekje, 1,038 depth (30,50]%, 2,154 (50,100]%, 5,568 >100%, 1,312 brenda 0–30%. Në 2,893 vëzhgime kishte cross strukturor terminal. Këto janë attempt-e, jo 17,817 setup-e të pavarura.
- 2,523 EXPIRED kishin nga 4 attempt-e secili. Në 321 prej tyre ka të paktën një qiri me depth (30,50]% dhe drejtim/close, doji/wick dhe invalidim të kaluara; në 453 të paktën një me depth (50,100]%. Grupet mund të mbivendosen. Asnjë nuk provohet si kandidat apo hyrje pa rerun versioni të plotë; qiriu i ri i vlefshëm mund të konsumojë setup më herët dhe të ndryshojë radhën e gates.
- 216 discontinuity resets të history jo-bosh: 207 intervale >60 min, 9 ≤60 min. Nuk kategorizohen automatikisht si holidays/downtime; veç 4,743 bare unusable (4,736 zero-only, 7 single/no tick). Kjo nxjerr ngarkesën e madhe të gap/reset pa ndryshuar historikun, dhe kërkon mbi të gjitha ndarje të gap-ve të pritshme nga mungesat e pasigurta.

### Statusi dhe dorëzimi
GJ.0a–g **MBYLLUR për auditimin e identitetit, shkaqeve të matshme, kufizimeve dhe regjistrit të vendimeve**. Nuk pretendohet që të gjitha alternativat janë testuar: kalimi gradual, latest pivot/setup, afati i ri, variantet e gates/score, gap recovery dhe risk/TP kërkojnë variante kauzale të veçanta. GJ.1 metodologjia e [GJ1_PROTOCOL.md](GJ1_PROTOCOL.md) është dokumentuar; nuk ka holdout të paprekur, specifikimet e paplota për variantet shënohen NOT_RUN. GJ.2 funnel i baseline dhe evidenca njësish janë të mbyllura në scope kërkimor; GJ.3 dhe GJ.4 (vlerësim variantesh dhe vendim) mbeten të hapura. Asnjë ndryshim i politikës së tradeability, riskut, lajmeve ose strategy runtime. Hapi i parë i hapur: GJ.3 preregistrimi i varianteve konkrete dhe replay i izoluar në Actions.
