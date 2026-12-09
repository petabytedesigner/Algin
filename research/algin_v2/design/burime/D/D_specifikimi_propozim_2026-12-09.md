# Grupi D — Specifikim kandidat v2.0-D-draft • 09.12.2026 (Tiranë)
**Status: auditim dhe propozim i përfunduar; pret miratimin e pronarit për vendimet e sjelljes.** Nuk është implementim. Baza e krahasimit main c6e423198f4575e1f0980e56c26ee5d822e87721 dhe research 94d000210234484320976e955799ea6949a24936; të dy identikë me C3e. Katër skedarët kryesorë të D, të lexuar në të dy commit-et, kanë përmbajtje identike (kontrolli i SHA në D_GitHub.json). Thirrësit dhe motorët ndihmës të lexuar te research. Nuk ndryshohet kontrata operimi, nuk hapet asnjë pozicion.
 
## D.1 — Pivot, zona, penetrimi
**Baza:** BreakoutRetest përdor swing high/low strikt me dy qirinj majtas/djathtas, të konfirmuar përpara breakout; equal highs/lows refuzohen. Vetëm pivoti i fundit i drejtimit. Gjysmëgjerësia W=0.20×ATR, L=P−W, H=P+W. LONG prekje low≤H, high≥L, close>H dhe close>open; d=(H−low)/(H−L). SHORT prekje high≥L, low≤H, close<L dhe close<open; d=(high−L)/(H−L). d≤0.30, jo 30% e gjysmëgjerësisë. RetestEngine kontrollon close jo-strikt, të dy wick-et, ndryshe nga BreakoutRetest; rruga aktive e Strategy kërkon të dy.
**Propozim R1 (ruajtje e bazës):** 0≤d≤0.30 inkluziv, prekje e skajit me wick ose trup; prekja e pivotit (d=0.50) refuzohet. Nuk kërkohet prekje e saktë e pivotit. Qiri konfirmues strikt, close përtej anës së thyer. Matje me decimal/tick të identifikuar, pa epsilon arbitrar. Krahasim i saktë në kufi (p.sh. low≥H−0.30×(H−L)); specifikimet e instrumentit përcaktojnë përfaqësimin dhe validimin e çmimit. Ruhet W dhe d si parametra të versionuar; alternative R1b pivot pranohet duke rritur d në 0.50, ndryshim seleksioni që kërkon test të veçantë.
P=1.10000, ATR=0.00100, L=1.09980, H=1.10020. Shembuj (kushtet e tjera kalojnë):
| Drejtim | Ekstremi i qiriut | d | Vendim R1 |
|---|---:|---:|---|
| LONG | low=1.10020 | 0% | prano |
| LONG | low=1.10009 | 27.5% | prano |
| LONG | low=1.10008 | 30% | prano |
| LONG | low=1.10007 | 32.5% | refuzo |
| LONG | low=1.10000 | 50% | refuzo |
| SHORT | high=1.09980 | 0% | prano |
| SHORT | high=1.09991 | 27.5% | prano |
| SHORT | high=1.09992 | 30% | prano |
| SHORT | high=1.09993 | 32.5% | refuzo |
| SHORT | high=1.10000 | 50% | refuzo |
Close në H/L, doji, pa prekje, delta negative dhe çmim i pavlefshëm nuk kualifikohen. Baza float refuzon LONG në 1.10008 (0.300000000000333); testi dokumenton defektin, jo sjellje të miratuar. R1 nuk ndryshon pragun nominal.

## D.2 — Breakout/BOS/CHoCH dhe snapshot ATR
**Baza:** BreakoutRetest.confirm përdor ATR nga qiriu i fundit; main dhe historiku i japin këtë ATR për të gjithë rastet. LONG prev_close≤P dhe break_close>P+0.05×ATR; SHORT prev_close≥P dhe break_close<P−0.05×ATR. Breakout vetëm nga close, jo wick; gradual P→P+buffer refuzohet nëse close i mëparshëm është mbi P. Breakout dhe retest në të njëjtin qiri jo. Pivot nuk mund të krijohet nga qiriu breakout ose retest. StructureEngine verifikon pivotin e saktë, i quan BOS edhe thyerjet pa trend paraprak dhe vendos choch=true kur trend i mëparshëm i swing-eve është i kundërt.
**Propozim R2:** ruaj rregullin e kalimit në një qiri dhe buffer 0.05 ATR. Ngrije ATR_ref mbi 14 TR (SMA, jo Wilder) nga qirinjtë e mbyllur deri në k−1; zona dhe buffer nuk ndryshojnë gjatë setup-it. ATR në k dhe në confirmation ruhen veç për analizë; trend/scoring në confirmation vazhdon me ATR aktual. Nëse s'ka 15 bare për ATR_ref, s'ka setup të vlefshëm. Ruaj immutable pivot time/price, breakout time, ATR_ref, L/H, direction, expiry, policy_version dhe setup_id; koha e njohjes së pivotit është mbyllja j+2. Qiriu k nuk mund të krijojë vetë pivotin e përdorur. 
P=1.10000, ATR_ref=0.00100, buffer 0.00005. 
- LONG prev=1.09999, close=1.10006: kalon; close=1.10005: barazi, jo; high=1.10020, close=1.09999: wick-only, jo. Gradual close 1.10003 pastaj 1.10006: jo.
- SHORT prev=1.10001, close=1.09994: kalon; 1.09995: jo; low=1.09980, close=1.10001: jo. Gradual 1.09997 pastaj 1.09994: jo.
- Trend strukturor UP: dy high dhe dy low të fundit rriten strikt; DOWN: të dyja zbresin strikt. Continuation në drejtim = BOS; kundër = CHoCH; trend i përzier ose i pamjaftueshëm = BREAK_UNCLASSIFIED, jo pretendim BOS. Ruaj eligibility bazë (thyerja e verifikuar mund të mbetet kandidat nëse kalon EMA dhe gates; etiketa nuk ndryshon score). CHoCH s'është urdhër dhe EMA alignment mbetet e detyrueshme. Equal highs/lows nuk bëhen pivot. Nëse gradual kërkohet më vonë, duhet state i veçantë dhe provë pa look-ahead.
Testi i bazës i njëjtë pivot/breakout: ATR .001 → zona [1.0998,1.1002], quality .75; ATR .0005 → [1.0999,1.1001], quality 1; ATR .002 → jo setup. R2 synon eliminimin e këtij riklasifikimi retrospektiv.

## D.3 — Konsumimi, wick, invalidimi dhe skadimi
**Baza:** MAX_RETEST_BARS=4; k+1..k+4 përfshirë. Invalidation: close < L (LONG) ose close > H (SHORT) mes breakout/confirmation, jo wick-only. BreakoutRetest kontrollon vetëm wick kundër drejtimit ≤3×body; RetestEngine të dy wick-et ≤3×body; dy motorët mund të mos pajtohen. BreakoutRetest e konsumon thyerjen pas retestit të parë që kalon motorin e vet, edhe nëse motori i dytë e refuzon. Strategy pastaj refuzon doji (<20% body/range), pattern, trend, score C/D. main OBSERVE_ONLY kontrollon news pas sinjalit; CandleGate pretendon qiriun para strategy. Nuk ka lifecycle të persistuar të setup-it me të gjitha arsyet.
**Propozim R3:** një rregull strukturor kanonik: prekje+thellësi R1, drejtim i qiriut dhe close strikt, body>0, të dy wick-et ≤3×body, doji body/range<0.20 nuk kualifikohet. Retesti i parë që kalon këtë rregull konsumon setup-in edhe nëse news/score/trend/pattern/risk e refuzojnë sinjalin. Retest i pavlefshëm nuk konsumon, por invalidimi/skadimi mbizotërojnë. Kjo korrigjon kontradiktën e dy motorëve; jo ndryshim i kodit në këtë fazë. Për invalidim kontrollo çdo qiri të mbyllur, jo vetëm kandidatët; close në kufirin e largët nuk invalidon (nuk kualifikohet si retest); close përtej kufirit invalidon. Gap ose qiri i paqartë → UNKNOWN, mos sajo OHLC apo rinis setup. Katër bare të njëpasnjëshme M15 pas breakout; i katërti ende mund të konfirmojë, i pesti EXPIRED; në ndërprerje të historikut status UNKNOWN, mos zgjas afatin. TTL i sinjalit dhe politikat pas restart trajtohen te E; 45 min freshness e feed-it nuk është TTL i miratuar.
| Situatë | Gjendje e propozuar |
|---|---|
| Breakout i verifikuar | WAIT_RETEST |
| Wick>3×body, doji, pa prekje, d>30% | WAIT_RETEST deri në invalidim/skadim |
| Close përtej kufirit të largët | INVALIDATED, terminal |
| Retest valid në k+1..k+4 | CONFIRMED/CONSUMED, një sinjal |
| Score C/D ose news lead-time/UNKNOWN | CONSUMED, ENTRY_DENIED dhe arsye; jo retry me retest tjetër |
| Refuzim trend/pattern/risk | CONSUMED, ENTRY_DENIED; jo retry me setup të njëjtë |
| Kalon k+4 pa retest valid | EXPIRED |
| Data jo e besueshme | UNKNOWN/BLOCKED; jo clearance |
Setup_id i qëndrueshëm nga instrument/M15/direction/pivot time/breakout time; ruaj version policy veç për provenance. State machine duhet të jetë deterministe në rolling windows/restart. Pa broker retries. News OFF në zhvillim si në C; kur ON, UNKNOWN refuzon hyrjen por jo mbrojtjen. 
Baza e testuar: një wick i sipërm ekstrem LONG (.00054 krahasuar me body .00010) kalon motorin e parë dhe refuzohet nga i dyti; më pas një retest i mirë nuk sinjalizon. R3 synon që ky rast i pavlefshëm të mos konsumojë setup.

## D.4 — formula dhe grade
**Baza e propozuar për ruajtje R4:** gjashtë matje me peshë 1 secila (opsionale liquidity_sweep w=1 vetëm kur matet realisht). score=100×sum(w_i*m_i)/sum(w_i)×pattern_quality, clamp [0,100]. Metrikë e kërkuar me w>0 e munguar/jovalide → refuzo; optional liquidity_sweep=None → hiq nga numëruesi/emëruesi; peshë 0 hiqet; emërues zero → 0. Reset → 0 para pikëzimit. Pa rrumbullakim për vendimin.
| Matja | Formula bazë |
|---|---|
| trend_strength | clamp(abs(EMA20−EMA50)/(2×ATR),0,1); overextended >1.5 ATR nga EMA20, strength×.7, trend gate refuzon |
| structure_quality | më pak se 2 swing=0; diferenca e indekseve të dy swing-eve të fundit (jo pip): 0–4=.4, 5–9=.7, >=10=1 |
| retest_quality | 1−d, minimumi i dy motorëve në bazë; R3 një motor |
| candle_quality | doji body/range<.20 refuzim; wick_total/range>.60 → .2; strong body/range>=.50 dhe wick_ratio<.30 → 1, strong tjetër .8, ndryshe .5 |
| ema_alignment | clamp(abs(EMA20−EMA50)/(abs(EMA50)×.01+1e−6),0,1); barazi=.5, trend gate neutral |
| atr_normalized | clamp(1−(ATR/price−.001)/.009,0,1) |
| liquidity_sweep | nuk matet, nuk hyn në emërues |
PatternFilters (5 qirinj): range total<.3 ATR, >=3 inside transitions, >=3 directionless (body/range<.25), >=4 kundër trendit, çdo range>3 ATR → refuzo. Për raste nën hard gate: inside_count=2, directionless=2, against=3 secili ×.85; jo penalizime additive. Një .85 lejon max 85, dy .7225 max 72.25, tre .614125 max 61.4125. Jo premtim performance. Pragjet A>=80, B>=60, C>=40, D<40; A/B vetëm kandidatë, jo autorizim risk/broker; C/D observim/refuzim. 39.999→D,40→C,59.999→C,60→B,79.999→B,80→A. Shembull 6 matjet [1,.7,.75,.8,.2,1] → 74.1667, B; ×.85→63.0417, B; ×.7225→53.5854, C. EMA alignment dhe trend_strength matin të njëjtën largësi me shkallë të ndryshme; nuk ndryshohen peshat pa backtest të pararegjistruar. Spacing është kohor M15, jo dimension çmimi, jo provë për trend; ruaj baseline dhe test sensitivity më vonë.

## Evidencat dhe kufiri
18/18 teste karakterizuese të izoluara (D_tests.txt); kalimi provon sjelljen ekzistuese, përfshirë defektet e riprodhuara. Nuk janë teste integrimi të propozimit. Riprodho me PYTHONPATH=/path/to/pinned/checkout python -B burime/D/test_D_baseline.py (nga ALGIN_v2); vetëm modulet e pastra. D_GitHub.json ruan blob SHA/path/URL, krahasimet HEAD; source blobs verifikuar lokalisht sipas Git SHA. Nuk importohet main, nuk bëhet scan, broker apo backtest real. C3e dhe dëshmitë e mëparshme të pandryshuara. 
Kërko miratim të paketës R1–R4 ose ndryshim të qartë të variantit. Mos deklaro D.1–D.4 të mbyllura pa miratimin. D nuk ndryshon kodin; implementimi dhe verifikimi i kontratës vijnë në grupet pasuese sipas planit. E nuk nis pa mbyllur vendimet.
