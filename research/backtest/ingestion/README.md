# B — ingestimi i ri OANDA, pilot

Ky implementim i izoluar përdor vetëm Python stdlib + PyArrow decimal128 dhe Parquet. NumPy është varësi e fiksuar e stack; Pandas/Numba/SciPy do të përdoren në fazat ku duhen, jo në parser-in e integritetit.

- Endpoint fiks OANDA Practice account candles, GET MBA, M15, units=1, smooth=false, includeFirst=true; dritare [from,to) UTC, maksimum 4000 slot-e. Maksimo 366 ditë për invocation; projekti 2016–2026 do të ndahet sipas viteve/instrumenteve.
- Validim i payload: source/instrument/timeframe, complete, tipet, UTC grid, order, duplicate, OHLC positive decimal deri 10 vende, open/close bid<ask, pa sort ose fill. Extrema nuk krahasohen si të sinkronizuara.
- Retry GET vetëm për 429/500/502/503/504 ose transport, maksimum 3 përpjekje, retry-after numeric i kufizuar; pa redirect, secret log, broker write ose legacy imports.
- Raw response bytes dhe receipts SHA256 sipas dritares, resume vetëm për raw+receipt exact, partial orphan fail-closed; lock i staging, no overwrite. Parquet me schema decimal e UTC, logical digest, SHA256 i bytes dhe re-read exact table. Për pilot një skedar Parquet për intervalin e një çifti; bashkimi i shard-eve dhe versionimi i plotë një instrument/11 vite është detyrë e ardhshme. Resume këtu është staging i të njëjtit host, jo ende cross-run/host.
- Coverage: missing sipas muajit, vitit, total, nominal FX week NY/DST dhe jashtë mbulimit të vëzhguar. Klasifikimi nominal nuk provon holiday/tradeability. `ACQUIRED_UNCERTIFIED` nuk autorizon backtest; C verifikon continuity, holiday/broker metadata dhe mbulimin.
- Testet dhe piloti ekzekutohen vetëm në GitHub Actions. Workflow-n trigger vetëm push në degën e dedikuar; unit job pa secrets; pilot 2019 EUR_USD (development, jo final holdout). Output vetëm JSON receipt agregat pa çmime/credential, raw dhe Parquet mbeten në runner e nuk ruhen publikisht. Prandaj ky pilot nuk është dorëzim i historikut durable. Para harvest të plotë duhet zgjedhur vendi i autorizuar i ruajtjes/load i dataset-eve identike pas skadimit të artifacts dhe verifikimi i kushteve të përdorimit.
- Dokumentacion i API: https://developer.oanda.com/rest-live-v20/pricing-ep/

Statusi aktual: pilot i përgatitur; rezultati regjistrohet vetëm pas run real. Asnjë dataset i vjetër MT5/OANDA nuk përdoret.
