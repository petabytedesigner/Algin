# GJ.3 — Rezultati i studimit të izoluar (12.12.2026)

**Status: PASS për matricën e skenarëve të implementuar, jo miratim operacional.** GJ.3 S3/S10/S12/S13/S15 janë NOT_RUN me shkaqe të deklaruara në manifest; GJ.4 vendimi final mbetet i hapur. [Manifesti para run-it](GJ3_MANIFEST.md), commit `b105a45dd3610021f5ece581c1b504014ba3409e`, [Actions 48996589229](https://github.com/petabytedesigner/Algin/actions/runs/48996589229) SUCCESS, [artifact 16625997445](https://github.com/petabytedesigner/Algin/actions/runs/48996589229/artifacts/16625997445) SHA256 `38f5a730f7082c249dfffa64f42dc9fa9ebbb0183a6c012f7faf8d178524803f` (expires 12.03.2027). Arkivi u shkarkua dhe SHA verifikohet kundrejt metadata. 46/46 muaj; 105035436 ticks; 95235 M15. S0 candidate payload dhe ledger SHA/seq identik me G6 në çdo muaj. Arkivi i inputit i ngrirë, accounts të pavarura; no broker transport, news OFF vetëm referenca kërkimore. Gjithë P/L është model kushtor me koston, jo cilësi e provuar tregtimi ose holdout.

| ID | Sinjale | Hyrje/mbyllje | W/L | Net USD | Drawdown i vëzhguar % | First loss lock denials |
|---|---:|---:|---:|---:|---:|---:|
| S0 |22|5/5|1/4|-71.90174|1.526|5|
| S1 |26|5/5|1/4|-77.68980|1.584|8|
| S2 |33|5/5|1/4|-71.49308|1.522|13|
| S4 |24|5/5|1/4|-72.68466|1.988|7|
| S5 |23|5/5|1/4|-71.90174|1.526|5|
| S6a |38|7/7|2/5|4.43624|1.525|15|
| S6b |56|11/11|3/8|-12.53787|2.223|23|
| S7 |28|5/5|1/4|-70.23075|1.510|10|
| S9a |96|3/3|0/3|-132.70127|1.327|66|
| S9b |71|3/3|0/3|-134.47712|1.345|44|
| N1 |22|5/5|1/4|-71.90174|1.526|5|
| S14 |22|5/5|1/4|-113.26455|1.551|5|
| C1 |22|5/5|1/4|-79.10520|1.514|5|
| C2 |22|5/5|1/4|-74.00889|1.527|5|
| C3 |22|5/5|1/4|-71.90174|1.526|5|
| M10 |22|5/5|1/4|-71.90174|1.526|5|
| M30 |22|5/5|1/4|-71.90174|1.526|5|

S8: 80 C shadow, 22 A/B payload identik. N1: 1 C shtesë (81 kundrejt 80), asnjë ndryshim te A/B apo ledger. Nuk certifikohen drawdown continuous dhe NAV në mark-un UNKNOWN; niveli i raportuar është vetëm nga eventet e vëzhguara. Asnjë skenar portofoli nuk mbeti me pozicion/pending të hapur ose halt të pazgjidhur. S11 episode diagnostike: 5 kandidatë të bllokuar nga streak në S0; 4/5 realizohen veçmas: -45.65234, -43.97500, +122.25155, -44.16608 USD; i pesti dështon price bound. Nuk bashkohen equity, nuk provojnë meritën e reset-it dhe nuk ndryshojnë loss streak.

## Interpretimi dhe kufizimet
- Scoring EMA është prioriteti më i fortë për studim të mëtejshëm: 38/56 sinjale nga 22; 7/11 tregti nga 5. S6a PF 1.01835, +0.13076 R, P/L pothuaj zero; 5 A / 33 B sinjale, S6b 4 A / 52 B; nuk u ndryshua politika grade-risk. S6a ende dyfishon praktikisht forcën trend për të izoluar normalizimin; S6b heq metric e dytë, jo një kombinim i të dyjave. Asnjëra nuk është gati për live.
- Ndryshimet në depth/expiry/lifecycle prodhojnë pak ose aspak hyrje shtesë. S1 fiton 5 ID të reja, humb 1 bazë për shkak të konsumimit më herët; identiteti, jo vetëm numri, ka rëndësi. S2 +11 ID pa humbur bazën, por shumica refuzohen nga downstream lock. Mos bashko variante pa pararegjistrim.
- S9a/b: rritet universi i sinjaleve 4.36x/3.23x por 3 humbje të para bllokojnë portofolin më herët. REJECT eliminimin e pakushtëzuar si ndryshim operacional; nuk është provë se të gjithë sinjalet e refuzuara do të humbnin. Rregulli i drejtimit dhe overextension nuk çaktivizohen.
- Të gjithë 17 skenarët portofoli realizojnë të gjitha tregtitë në 2023–24. Në 2025–26 ka kandidatë, por ZERO hyrje në secilin skenar. Loss streak pas tre humbjeve radhazi (pa fitore/reset të autorizuar) është mekanizëm bllokimi i vazhdueshëm; denials first reason nuk janë universe i vetëm i potencialit. S11 përforcon nevojën për procedurë recovery dhe vetë kontroll, jo heqje të mbrojtjes; duhet specifikim i veçantë dhe validim jashtë historikut të parë.
- S14 2R e ul P/L edhe kur numri i tregtive nuk ndryshon; MFE/MAE në summary (USD sipas kuotave pozitive, jo tick i garantuar i ekzekutueshëm) për studim menaxhimi pas J.3. Nën 30 tregti për secilin portofol dhe 0 hyrje në periudhën e kontrollit, pa pavarësi statistikore/holdout: nuk ka kandidat të certifikuar për integrim. Dy vite më vonë pa tregti = mungesë prove, jo provë stabiliteti.
- C1/C2 rrisin humbjen; C3 nuk ndryshon rezultatin e këtij seti. M10/M30 veto në signal/fill nuk ndryshon asnjë rezultat; kjo nuk është garanci për lajmet në variante të tjera. 123 ngjarje pa UTC nuk imputohen; strict as-of mbetet UNKNOWN. News nuk është hequr nga projekti.
- NOT_RUN: S3 gradual crossing (policy e plotë kauzale), S10 data warmup/reset (clock/coverage), S12 wait quote (state+TTL+recheck, 5 zero-spread first denials në G6), S13 session (tradeability), S15 BE/partial (J.3). Këto nuk marrin P/L të sajuar. Propozohet prioritizim S12 dhe recovery diagnostik, plus S3; S10/13/15 kanë varësi të hapura. GJ.4 kërkon validim të pavarur dhe miratim para çdo ndryshimi operacional.

## Evidenca e qëndrueshme në GitHub
- [GJ3_summary.json](GJ3_summary.json) exact artifact SHA256 `5e2e5dbffccdc9b3e6fb3091c8eeb32499486a85a88ae830a21d3e888b50398c`, përfshirë trades, fees, financing, net R, excursion, decisions dhe ledger totals.
- [GJ3_months.json](GJ3_months.json) exact checkpoint-by-month SHA256 `a789aa80c04cc635b8270118155f580ace3fca8891e5a3fbb7882ccc283f469e`.
- [GJ3_analysis.json](GJ3_analysis.json) cross-year purge, periudha, klasifikimi, grade, direction dhe ID; SHA256 `35f05d876e0d0bb05c7caa5b7e442742ed1cb0d733b770bc7b83e486fcc9b6af`. `verify_variant.py <extracted-artifact-directory>` rakordon counts, cash, trade membership, closed dhe 46 muajt.
- Origjinalet në artifact: candidates.jsonl SHA256 `75b5f6ac21dcde03133ba89d9b1567af398888b46cb632d856992c7193333c50`; decisions.jsonl `49cfa56bf2213d02bfcd8503683e4741586b783f88635b052b7593bfab34a03a`; shadow_c.json `8b99765fbf7e7c0788e2efa142d03aa18833dc57f9d834f1e06150c83916283a`. Ruajtja e runner, manifest, summary, checkpoints dhe analizës siguron audit të qëndrueshëm; artifact dhe input artifacts kanë afat dhe nuk pretendohet ruajtje e përhershme e raw ticks.
