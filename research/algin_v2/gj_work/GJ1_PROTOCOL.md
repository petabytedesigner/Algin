# GJ.1 — protokoll kërkimor i ngrirë, 12.12.2026

Status: metodologji për studimin e radhës, jo miratim ndryshimi të strategjisë ose certifikim i performancës. Baza `bd05344db1436098b5ef09652d26468d2e82e71e`, [G6_EVENT](../g_work/G6_EVENT.md), [GJ.0](GJ0_AUDIT.md). Raporti i parë i G dhe shifrat e përgjithshme 46 muaj tashmë janë parë. Nuk quajmë asnjë nënperiudhë të tyre "holdout i paprekur"; nuk ka dataset të pavarur të verifikuar sot.

## Ndarja dhe replikimi
- Përsëritje e pandryshuar: Jan 2023–Tet 2026 (koha UTC kandidat MT5, sipas manifesteve të muajve raw), 46 muaj, identik policy, dataset, arbitrazh e ledger. B.4 strict UNKNOWN veç nga EVENT_DRIVEN_MT5_V1 model only.
- Eksplorim: Jan 2023–Dhj 2024; kontroll i qëndrueshmërisë retrospektive Jan 2025–Tet 2026. Rezultatet raportohen edhe për vit, muaj, regjim, drejtim, BOS/CHoCH/UNCLASSIFIED, grade, sesion dhe mbulim. Mos numëro një tregti/dataset dy herë; purge pozicione që kalojnë kufirin nga statistikat e ndara, raporto veç; ruaj rrugën e plotë të kapitalit.
- Holdout real: versioni i përzgjedhur/ngrirë, hash dhe lista e varianteve miratohen **para** qasjes në një periudhë të re të pavarur, të verifikuar për feed/clock/kalendar. Regjistro intervalin e saj konkret para shqyrtimit; sot nuk shpikim datë të përfunduar ose mbulim. Përndryshe forward paper read-only pas ngrirjes. Ndryshim i mëvonshëm krijon version dhe holdout tjetër.
- Pa model fitting/coarse grid kërkimi në gjithë periudhën dhe pa përzgjedhje pas rezultateve të mirëmbajtura. Të gjitha eksperimentet përfshirë negative/UNKNOWN ruhen me version, input hashes, raw stats, kostot, parameter IDs dhe log.

## GJ.2 — në funnel
- Rakordo source bars, warm-up dhe përjashtime, breakouts/terminal, retest sub-reasons dhe joint flags, grades, kandidatë, entry first reason, attempt, exit, close; nxirr episode diagnostike (jo equity) veç portofolit. Mat jo vetëm sa refuzohen por edhe kufizimet e matjes. Mos interpreto një terminal si provë për të gjithë qirinjtë e setup-it.
- Deklaro no-lookahead, fill vetëm quote pozitiv të freskët, asnjë urdhër. First reason ≠ arsye e vetme; do të duhen flag paralelë dhe counterfactual research vetëm me rregull të paracaktuar.

## GJ.3 — familje të hipotezave, të izoluara
Këto janë vlerat e propozuara për testim kërkimor, jo konfigurim real. Nëse një variant nuk ka implementim kauzal të kontrolluar, etiketo NOT_RUN, pa imputim. Përpara ekzekutimit financiar regjistro plotësisht policy manifest dhe skenarët në commit; mos ndrysho pasi shihen rezultatet. Një ndryshim në herë ndaj bazës, pastaj vetëm kombinime që kanë arsye ekonomike të dokumentuar para run-it.

| Skenari | Faktor | Test i propozuar |
|---|---|---|
| S0 | baseline | identik G6 |
| S1 | D.R1 | depth max .50 (prek pivotin), zone/afati të pandryshuar |
| S2 | D.R3 | expiry 8 qirinj kundrejt 4, depth i pandryshuar |
| S3 | D.R2 | gradual cross në deri 2 qirinj të mbyllur nga P në P±buffer, ATR_ref në cross, invalidim/ID i dokumentuar; kërkon specifikim të plotë |
| S4 | DH latest | shadow i setup-it të mëparshëm aktiv vetëm deri në expiry; arbitrazh unik, pa retry |
| S5 | D.R3 consume | shadow retest deri në expiry nëse jo intent dhe konfirmimi i parë nuk kalon strategjinë; no duplicate |
| S6 | D.R4 | vetëm EMA normalization dhe peshë e dyfishtë, veç; formulë e re duhet të specifikohet para run-it |
| S7 | D.R4 | multiplier diagnostik 1 (pattern hard gates mbahen); vetëm për sensitivitet |
| S8 | D.R4 | C shadow, pa autorizim ose risk allocation real; mos ndrysho grade gjatë run |
| S9 | Trend | overextension diagnostik veç direction; variante pragjesh vetëm pas specifikimit të miratuar dhe para rezultateve të varianteve |
| S10 | Data | compare reset vetëm në mbyllje të klasifikuar normal, pa mbushur gaps; UNKNOWN i paparashikuar mbetet bllokues; clock/coverage duhet verifikuar |
| S11 | E/F | shadow independent episodes pas lock vs locked portfolio; mos auto-reset streak ose lejo hyrje reale |
| S12 | E/Ë | quote zero në signal: pending observation pa rezervim, vetëm kuotë e re pozitive brenda TTL, recheck gates dhe bound; no blind retry |
| S13 | E session | shadow kandidatët e bllokuar jashtë sesioneve, vetëm kur tradeability verifikohet; weekly closed mbetet closed |
| S14 | SL/TP | MFE/MAE, stop struktural i pandryshuar; test target gross 2R vs baseline 3R në replay të izoluar me kosto |
| S15 | BE/partial | vetëm pas specifikimit J.3 të eventeve (barrier quote, units rounding, fee, remaining protection, restart) dhe tests; deri atëherë NOT_RUN |

**Sensitivitet me kandidatët identikë të G (pa rigjenerim sinjali):** baseline OFF; mask retrospektiv 10 min (0/22 në evidencën e GJ.0) dhe audit 30 min me burim të njëjtë e windows të paracaktuara; strict 10 min mbetet UNKNOWN për mbulim point-in-time dhe 123 ngjarjet pa UTC, jo një backtest me clearance të sajuar. Kalendar mask nuk ndryshon burimin dhe nuk pretendon që orët njiheshin në kohën e sinjalit. Për kostot: baseline spread cap 2.5 pip, latency 1s, entry bound 2 pip, exit slip 1 pip, fee/financing nga receipt. Skenar i izoluar me exit slip 2 pip; skenar i izoluar fee variable double, pa reduktim risk; skenar spread cap 1.5 pip. Këto janë stress sensitivities, jo rekomandime praktike. Riekzekutim kauzal për çdo skenar sepse sizing, fill, exit dhe loss streak varen nga rruga. Nuk llogarisim një P/L të ri thjesht duke zbritur një kosto nga 5 trades. BE/partial nuk është implementuar në G; NOT_RUN deri sa modeli të mbulojë të gjitha eventet.

## Pranimi dhe vendimi GJ.4
- Kriter i detyrueshëm: paritet baseline, hash/evidencë, qirinj të mbyllur, asnjë lookahead, input i paimputuar, risk/quote/ledger/integritet i pandryshuar. Raste UNKNOWN, invalid raw, gap dhe mungesë as-of nuk shndërrohen në zero trade ose zero P/L.
- Mat success frequency, candidate/entry/exit count, net R, expectancy net, profit factor (N/A kur s'ka humbje), P/L pas kostove, gjendje kapitali, drawdown me UNKNOWN, turnover, adverse/favorable excursion, gap excess, cash dhe risk reconciliation. Nën 30 trade të pavarura: insuficient për konkluzion inferencial; 30 vetë nuk është provë (varësi, confidence, multiple comparisons dhe uncertainty). Raporto pa interpolim kur të dhënat s'mjaftojnë.
- Nuk vihet objektiv arbitrar i numrit të tregtive ose përqindje fitimi për të detyruar seleksion. Mos hiq mbrojtje në mënyrë që fitimi historik të rritet; kërko robustësi dhe validim të pavarur para ndryshimit operacional.
- Për çdo variant: KEEP BASELINE / REJECT / RESEARCH FURTHER / CANDIDATE FOR INDEPENDENT VALIDATION. Vetëm evidenca dhe miratimi i pronarit mund të ndryshojnë D/DH/E/F; GJ.4 nuk është autorizim për live.
