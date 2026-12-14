# B — politika e ruajtjes (vendim i rishikuar 2026-12-14)

**ALGIN publik = kodi dhe ekzekutimi; Data private = vetëm dataset-e dhe evidencë e dataset-eve.** Repo `petabytedesigner/Data` ID 1495404540. Vendimi i pronarit zëvendëson arkitekturën e përkohshme ku pipeline-i ishte në Data. Asnjë sekret OANDA në Data. Vetëm arkivim sipas kushteve të zbatueshme të llogarisë OANDA; private nuk është provë automatike e licencës.

## Kontrata e sistemit
- `research/backtest/data_pipeline/`, `data_tests/`, `.github/workflows/algin-backtest-b-private-data.yml`: të gjitha në degën e izoluar ALGIN. Source, konfigurime, manifest universi, testim dhe metrika/raporte agregate. Pa ndryshim `main`, pa broker writes, pa lajme apo MT5.
- Data: skedarë Parquet dhe receipts/manifests për çdo snapshot; raw HTTP temporary staging. Asnjë kod ekzekutues ose Actions për ingestim në Data. Kontrollet e ID/visibility/permissions para OANDA GET dhe para privat push. Checkout i Data vetëm nën RUNNER_TEMP, jashtë ALGIN workspace; asnjë market data në public Git, LFS, releases, artifacts/cache ose log. No force push, no blind retry. Snapshot immutable. 
- ALGIN secrets ekzistuese `OANDA` + `OANDA_ACCOUNT_ID`; secret i ri `DATA_REPO_TOKEN` fine-grained PAT vetëm Data, contents read/write, expiry. Broker secrets vetëm në acquisition step; Data token vetëm në checkout/push steps. GitHub_TOKEN read-only, real job vetëm nga branch i miratuar dhe kërkesë e re me storage authorization. Request për real pilot nuk aktivizohet me push të kodit ose rerun; request i ri kërkon miratim të pronarit.
- Pilot EUR_USD 2019 direct M5 dhe M15; M15 aggregation parity exact ose `PARITY_NOT_PROVEN`; coverage uncertified edhe në exact match. M5→M30/H1 complete groups; H2/H4 presin alignment të brokerit dhe shembuj të pavarur. M1 jashtë fillimit. Universe 29 candidate (15 FX, 8 indices, 2 metals, 2 energy, 2 crypto); 8 FX M15 janë R0, universi zgjeruar nuk ndryshon botin.
- Full harvest 2016–cutoff i qiririt të fundit complete 2026, vetëm pas miratimit, pilotit, storage scale/cross-run resume, katalogut dhe coverage gates. Pa mbushje artificiale; exact hash verifikim. Mos pretendoni EUR/USD i pavarur 2025–2026 kur është parë historikisht.

## Kufizime
Testet e mëparshme private dokumentohen si evidencë e migrimit; real-pilot nuk u ekzekutua. Credential transfer, real acquisition, private push dhe cross-run restoration duhet të verifikohen me Actions. Kur user të ketë krijuar token-in dhe konfirmuar kushtet e arkivimit, krijo request të ri të fiksuar në branch. Shih [data pipeline](data_pipeline/README.md).
