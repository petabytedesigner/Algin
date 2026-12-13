# B — politika e ruajtjes për repo publike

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
