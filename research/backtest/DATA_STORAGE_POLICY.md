# B — politika e ruajtjes (rishikim 2026-12-13)

**Vendimi i ri i pronarit:** ALGIN mbetet publik; repoja e veçantë private `petabytedesigner/Data` është krijuar dhe aksesueshme. Ky vendim zëvendëson vetëm vendimin e mëparshëm për moskrijim repoje tjetër. Raw market data nuk publikohet në ALGIN. Marrja/arkivimi privat është ende subjekt i kushteve të llogarisë OANDA.

## Organizimi i ri
- Data: pipeline i izoluar, Parquet vjetor i pandryshueshëm, receipt/digests, krahasim M5/M15 dhe verifikim i integritetit. Raw HTTP nuk ruhet në Git; staging ephemeral, receipts private. Repository visibility kontrollohet para marrjes dhe para push-it. ALGIN: kod, eksperimentim, rezultate agregate pa quote individuale; lidhja vetëm me snapshot-e të autorizuara/pin-uara, cross-repo access i kufizuar dhe ende i pakonfiguruar.
- Pilot EUR_USD 2019 M5 + M15 direct; krahasimi i qirinjve M15 nga M5 duhet të jetë exact ose të etiketohet parity not proven. Pa M1 në fazën fillestare. M30/H1 grupim UTC i plotë; H2/H4 kërkojnë konfirmim të day/session alignment dhe direct samples. Nuk certifikohen mbylljet/gap-et. Raste intrabar mbeten conservative stop-first kur renditja e M5 nuk mjafton.
- Universi i planifikuar për kërkim: 15 FX (8 baseline + 7 shtesë), 8 indekse, 2 metale, 2 energji, 2 kripto = 29 kandidatë. Grupet e reja nuk shtohen në konfigurimin operacional. Simbolet broker-specific, katalogu, sesionet, mbulimi, kostot dhe kontratat non-FX janë ende për t'u verifikuar. R0 e pandryshuar: 8 FX M15, pa kalendar lajmesh. Varianti i timeframe/instrumentit i veçuar; holdout i pavarur duhet ngrirë para përdorimit.
- Full harvest 2016–qiriri i fundit complete i 2026 vetëm pas pilotit, autorizimit të arkivimit, planit të ruajtjes/versionimit dhe mbulimit të katalogut. Mos prek holdout-in për zgjedhje parametrash. Asnjë broker write.

## Politika historike (superseded vetëm për destinacionin)
Vendim i pronarit, 2026-12-13: `petabytedesigner/Algin` mbetet publike; puna vazhdon në të njëjtën repo. Nuk krijohet repo tjetër dhe nuk ndryshohet visibility. Kjo politikë plotëson parakushtin e visibility, jo parakushtin e ruajtjes së qëndrueshme apo të licencës së OANDA.

## E lejuar për modalitetin e pilotit
- Kodi, konfigurimet, testet sintetike, manifestet, SHA-256, numërimet dhe raportet agregate pa kuotime individuale ruhen në degën e izoluar `research/algin-backtest-v1-2026-12-13`.
- Raw OANDA MBA dhe Parquet mbeten vetëm në staging të përkohshëm të runner-it të autorizuar, me leje të kufizuara. Asnjë raw ose candle/quote/trade-level export në Git, LFS, Releases, Actions artifacts/cache, logs apo PR. Asnjë artifact i enkriptuar publik pa miratim të veçantë dhe verifikim të kushteve të përdorimit.
- GET-only nga OANDA Practice; secrete vetëm në hapin e shkarkimit; asnjë urdhër. Simulimi i ardhshëm offline nga staging i të njëjtit job, jo me token në ambient. Pa lajme, MT5 ose ndryshim `main`.

## Dy mënyra të riprodhimit
1. **Ekzekutim i ri on-demand**: shkarkim, validim, simulim dhe raportim brenda një job-i; i njëjti input konsumohet nga të gjitha variantet që krahasohen në atë job. Manifest i fiksuar (instrumentet, intervalet, parametrat, versionet), hash logjik i çdo Parquet dhe SHA-256 fizike. Për run të mëvonshëm, krahasohen hash-et me snapshot-in e referencës. Në mospërputhje `DATA_VERSION_CHANGED`; asnjë pretendim për krahasim identik ose rezultat të riprodhuar. Hash-i nuk mund të rindërtojë çmimet e humbura.
2. **Snapshot i qëndrueshëm**: ende i hapur. Ruajtja e raw të rikthyeshëm kërkon mekanizëm të autorizuar, të mbrojtur, kontroll të aksesit, verifikim të integritetit dhe konfirmim të kushteve të llogarisë. Nuk supozohet se enkriptimi ose një degë Git publike e zgjidh licencën.

## Gate
Pilot B i përfunduar në modalitetin e përkohshëm; full harvest dhe C certification mbeten të hapura. Para harvest-it të plotë zgjidhet nëse pranohet kufizimi i modalitetit on-demand apo kërkohet snapshot i qëndrueshëm i autorizuar. Pa prova të gap-ve dhe pa ruajtje/verifikim të manifestit nuk kalon certifikimi. Holdout nuk përdoret për eksperimente zhvillimi. Asnjë ndryshim në strategjinë ose konfigurimin operacional.
