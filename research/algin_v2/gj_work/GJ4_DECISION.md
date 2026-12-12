# ALGIN v2.0 — GJ.4: vendimi përfundimtar i grupit GJ

Data: 2026-12-12. Baza e repo para këtij dorëzimi: `b148227baefa4ac754b984e646258c97a154b4e5` (PR #56). **GJ.4: CLOSED — INSUFFICIENT EVIDENCE. NO_GO për promovim operacional.** Kjo është mbyllje e analizës së planifikuar me evidencë të pamjaftueshme, jo certifikim i performancës ose PASS i hipotezave të patestuara. Asnjë ndryshim live, prag, risk, kalendar, broker ose strategji aktive.

## 1. Gjurmueshmëria dhe riprodhimi

- GJ.1: `GJ1_PROTOCOL.md` ngrin rregullat dhe metodën. Janar 2023–dhjetor 2024 eksplorim; janar 2025–tetor 2026 kontroll retrospektiv stabiliteti. Asnjëra nuk është holdout i paprekur. GJ.2: `GJ0_AUDIT.md` dhe evidencat e funnel-it. GJ.3: `GJ3_MANIFEST.md`, `GJ3_RESULT.md`, `GJ3_FOLLOWUP_MANIFEST.md`, `GJ3_FOLLOWUP_RESULT.md`, `GJ3_RECOVERY.md`.
- GitHub Actions [run 48996589229](https://github.com/petabytedesigner/Algin/actions/runs/48996589229), artifact 16625997445, ZIP sha256 `38f5a730f7082c249dfffa64f42dc9fa9ebbb0183a6c012f7faf8d178524803f`; [run 49002391957](https://github.com/petabytedesigner/Algin/actions/runs/49002391957), artifact 16629295838, sha256 `2415ef839e565a4907f2d56108925e30c1e324a08af316b41c95d3adad3cbf84`.
- `evaluate_gj4.py` kontrollon hash-in e ZIP-ve e të pjesëve, paritetin e S0 në 46 checkpoint-e (ledger hash, sequence, cash), kandidatë dhe summary, vendimet, numrat, net/gross/fees/financing dhe ndarjet e tregtive; prodhon `GJ4_evidence.json`. Ky është verifikim i përmbledhjeve dhe gjurmëve të GJ.3, jo replay i tretë i tick-eve. Workflow GJ.4 rikrijon JSON-in byte-for-byte nga artifact-et e palëvizshme. Artifact-et kanë retention të kufizuar; pas skadimit hash-et dhe përfundimi mbeten në repo, riprodhimi nga ZIP kërkon kopje me hash identik. Mbeten edhe kodet/manifests e replay-ve origjinale.

## 2. Kampioni dhe kufijtë

46 muaj (2023-01–2026-10), EUR/USD: 105,035,436 tick, 95,235 bars, 36,025,386 tick me spread zero në burimin e G. S0 = G6, model kushtor i stream MT5, ora kandidate Europe/Helsinki. Prej këtej nuk provohet feed i OANDA, timezone real apo tradeability e brokerit. G strict B.4 ndal në zero në kuotën e parë të hapur; B.4 nuk është certifikuar nga replay kërkimor. Asnjë gap nuk bëhet quote i vlefshëm. Kalendari strict point-in-time mbetet UNKNOWN; 123 ngjarjet pa UTC ruhen siç janë, pa orë të sajuar. OFF është referencë diagnostike, M10/M30 janë maska retrospektive, jo clearance real. Kapitali fillestar sintetik 10,000 USD; DD vetëm në vëzhgimet e disponueshme, jo kufi absolut, 16 UNKNOWN NAV events në S0. Nuk ka llogari reale ose P/L të vërtetuar.

## 3. Shkaqet, nga sinjali deri te tregtia

- 6,760 breakouts → 655 valid structural retest attempts → 527 refuzime trend/reset (200 vetëm direction, 250 vetëm overextension, 77 të dyja) → 12 pattern/candle hard reject → 116 me score: 22 B, 80 C, 14 D. Këta janë numërime të gjurmës, jo mundësi fitimi të vërtetuara. Trend dhe score janë ngushticat kryesore të sinjalit; kufizimet nuk hiqen pa evidencë.
- 22 kandidatë S0, jo 22 tregti: 5 hyrje/mbyllje (1 fitim, 4 humbje); terminalet e 17 të tjerëve: 5 loss streak, 5 invalid spread, 6 session, 1 stale quote. First reason nuk është njëkohësisht të gjitha portat potenciale. GJ.3 ka treguar se ulja e portave të trendit rrit sinjalet por sjell 3 humbje të njëpasnjëshme dhe lock më herët.
- S0 net -71.90174 USD = -1.417853 R, expectancy -14.380348 USD/trade (-0.283571 R), PF 0.634016, DD observed 1.526377%, NAV i fundit i raportuar 9,928.09826. Gross -53.36666; fees 14.53508; financing -4. MFE mesatare 27.475618 USD, MAE mesatare -38.68578 USD (në vëzhgimet modeled); turnover 453,508 units, hyrje+dalje. Pesë tregti janë tepër pak për inferencë.
- Lock S0: 2024-11-04 13:23:56.761 model UTC deri në horizon 2026-10-31 22:00 UTC (~726 ditë). 10 kandidatë pas lock: 5 first loss limit, 3 invalid spread, 2 session. S11 pesë episode të izoluara: katër trades (1W/3L), një nonfill; asnjë reset i portofolit dhe asnjë equity e kombinuar. 19 skenarë të plotë portofoli, të gjithë lock pas tri humbjeve radhazi, **asnjë hyrje në 2025–2026**. Zero hyrje në periudhë ≠ zero mundësi ose robustësi. Edhe S6a/b lock më 2024-09-02. Mekanizmi nuk është gabim thjesht sepse frenon humbjen; mungon procesi i kontrolluar i rikuperimit pas lock.

## 4. Vendimet e varianteve (jo përzgjedhje për live)

Kandidatët / mbyllur / net USD llogariten në `GJ4_evidence.json`. KEEP BASELINE nënkupton referencë të ngrirë për krahasim, jo miratim për përdorim. REJECT = nuk e çojmë këtë variant siç u testua, jo provë e përgjithshme matematikore. RESEARCH FURTHER = nevojiten specifikimi/validimi, jo autorizim. Asnjëri CANDIDATE FOR INDEPENDENT VALIDATION në këtë fazë; nuk kemi kampion të mjaftueshëm ose burim të certifikuar.

| Variant | Kandidatë | Mbyllur | Net USD | Vendim dhe arsye |
|---|---:|---:|---:|---|
| S0 baseline | 22 | 5 | -71.90174 | KEEP BASELINE: paritet; NO_GO live |
| S1 depth .50 | 26 | 5 | -77.68980 | REJECT: më shumë sinjale, më keq net |
| S2 expiry 8 | 33 | 5 | -71.49308 | RESEARCH FURTHER: më shumë sinjale, hyrje të njëjta në numër, lock më herët; prioritet i ulët |
| S3 gradual cross | 22 | 5 | -71.90174 | REJECT si variant aktual: 643 arms, 249 matured, 0 A/B shtesë, paritet i plotë |
| S4 previous setup | 24 | 5 | -72.68466 | REJECT: churn, DD më i lartë, lock më herët |
| S5 re-confirm pre-intent | 23 | 5 | -71.90174 | REJECT si optimizim performance; asnjë hyrje shtesë |
| S6a EMA normalization | 38 | 7 | +4.43624 | RESEARCH FURTHER: PF 1.01835, 2W/5L, lock më herët; jo provë fitimi |
| S6b EMA duplicate weight | 56 | 11 | -12.53787 | RESEARCH FURTHER: 3W/8L, DD 2.223%, lock më herët; mos promovo |
| S7 multiplier 1 | 28 | 5 | -70.23075 | REJECT: asnjë hyrje shtesë, lock më herët |
| S8 grade C | 80 shadow | — | N/A | RESEARCH FURTHER: vetëm sinjale diagnostike, pa risk allocation |
| S9a no overextension | 96 | 3 | -132.70127 | REJECT: 0W/3L, lock në 2023 |
| S9b no EMA direction | 71 | 3 | -134.47712 | REJECT: 0W/3L, lock në 2023 |
| S10 reset normal closure | — | — | N/A | RESEARCH FURTHER / NOT_RUN: kërkon clock/closure coverage të verifikuar |
| S11 independent shadows | 5 episodes | 4 | N/A | RESEARCH FURTHER: 1W/3L, një nonfill; rikuperim i mbikëqyrur, kurrë auto-reset |
| S12 wait positive quote | 22 | 5 | -71.90174 | RESEARCH FURTHER: pesë waits, dy rezervime anulohen në zero pasuese, tre loss limit; ledger path ndryshon, jo fitim |
| S13 outside session | — | — | N/A | RESEARCH FURTHER / NOT_RUN: tradeability e paverifikuar, weekly closed mbetet closed |
| S14 target 2R | 22 | 5 | -113.26455 | REJECT: rezultat më i keq se 3R |
| S15 BE/partial | — | — | N/A | RESEARCH FURTHER / NOT_RUN: pret modelin e eventeve J.3 |
| N1 exact doji | 22 | 5 | -71.90174 | RESEARCH FURTHER: korrektësi numerike e izoluar, jo optimizim P/L; një C shtesë |
| C1 exit slip 2 pip | 22 | 5 | -79.10520 | KEEP BASELINE: stress, jo zbutje e kostove |
| C2 variable fee double | 22 | 5 | -74.00889 | KEEP BASELINE: stress, jo zbutje e kostove |
| C3 spread cap 1.5 pip | 22 | 5 | -71.90174 | KEEP BASELINE: test i pamjaftueshëm për kalibrim |
| M10 news mask | 22 | 5 | -71.90174 | KEEP BASELINE: vetëm retrospektive, strict UNKNOWN |
| M30 news mask | 22 | 5 | -71.90174 | KEEP BASELINE: vetëm retrospektive, strict UNKNOWN |

## 5. Pasiguria dhe mbulimi i statistikave

`GJ4_evidence.json` përmban për çdo skenar cash, gross/net/R, PF (null kur s'ka humbje), expectancy, MFE/MAE, turnover, DD observed, UNKNOWN NAV, entry year, first/terminal reasons, lock, kandidatët dhe trade counts sipas vitit, periudhës, drejtimit, BOS/CHoCH/unclassified, grade dhe sesionit në signal (policy timezone; rend prioritar London/New York/Asia, jo tradeability). Tregtitë që kalojnë kufirin ndahen në CROSS_YEAR ose CROSS_PERIOD dhe nuk numërohen dy herë. S0: 2023 një humbje -43.88576; 2024 tri humbje -152.57558; trade që kalon vitin 2023/24 +124.55960; 2025 dhe 2026 zero hyrje. Volatiliteti/regjimi i formalizuar i pavarur nuk është matur; structure classification nuk është zëvendësues për të. Gap excess nuk mund të certifikohet vetëm nga summary-t, raw gap/zero counters mbahen. Nuk nxirret CI ku varësia dhe kampioni i vogël e bëjnë të paqëndrueshme; nën 30 të pavarura = evidencë e pamjaftueshme (30 nuk do të provonte profit). Nuk bëhet optimizim pas shikimit apo seleksion sipas fitimit të vetëm.

## 6. Detyra e parë e hapur dhe vendimi për fazat pasuese

1. Para promovimit të ALGIN: pronari miraton një rishikim të izoluar të D/DH/E/F. Prioritet 1: specifikim i supervised recovery/shadow pas lock, me reconciliation broker/cash/positions/ledger, risk limits, incident review, miratim manual; mos reset historinë, drawdown-in ose streak-un me kalim kohe apo një fitore shadow. Prioritet 2: analizë e score EMA (S6a dhe S6b veç, no double-counting i paarsyetuar), dhe korrigjim numerik N1 me regression tests veç. Prioritet 3: saktësim provenance raw feed/clock/closure/quote validity dhe S12 si vëzhgim pa rezervim para quote të vlefshme; mos riprovo një intent me rezultat të paqartë.
2. Mbyll varësitë e S10/S13 (burimi, clock dhe tradeability), S15 në J.3; mos ndrysho 123 ngjarjet pa UTC. Kalendar strict mbetet UNKNOWN derisa evidenca as-of e kërkuar ekziston. Mos rrëzo hard gates dhe mos syno numër arbitrar tregtish.
3. Përpara një backtest-i të ri, ngrij formulat, variantet, testet dhe periodën e pavarur me verifikim provenance (ose forward paper read-only pas ngrirjes). Testo në GitHub Actions me candidate commit/hash; krahaso me S0, përfshi cost stress, sample size, regimes, data coverage, drawdown dhe dështimet. Jo rank sipas profitit të vëzhguar në të njëjtën periudhë. Asnjë order brokeri, automatizim i recovery apo promovim pa miratim dhe gate të veçantë.
4. Grupi H është hapi pasues i planit teknik; inventari i tij mund të vazhdojë i ndarë nga promovimi i strategjisë, vetëm pas miratimit të pronarit. Ky dorëzim nuk fillon H. GJ.1/GJ.2 të dokumentuara, GJ.3 e përfunduar me përjashtime NOT_RUN, GJ.4 mbyll analizën me INSUFFICIENT EVIDENCE. NO_GO për live, demo order dhe profit certification; **nuk përjashtohet rishikimi i strategjisë ose kërkimi i mëtejshëm**.
