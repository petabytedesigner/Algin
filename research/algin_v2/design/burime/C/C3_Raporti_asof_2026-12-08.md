# C.3 — Rikuperimi i orareve të njoftuara paraprakisht • 08.12.2026
## Rezultati
Përmirësim i dokumentuar, jo certifikim i plotë. Nga 2,490 rreshta HIGH të kalendarit të fiksuar, 777 (31.20%) janë lidhur me dokumente institucionale të datuara para publikimit. Të 777 përputhen me të paktën një orë kandidate UTC të versionit C1. Nga ato, 761 (30.56%) janë të përshtatshme për maskën kërkimore të orarit të njoftuar: 622 dokumente/rreshta të lidhur në komunikata të mëparshme dhe 139 rreshta me kalendar vjetor indikativ + rregull të orës. 16 konferenca Fed 2023/24 janë të shënuara approximate dhe nuk futen në dritaret me orar të saktë. 1,729 rreshta nuk plotësojnë kriterin e kësaj maske. Një komunikatë mund të mbulojë disa rreshta të raportit (p.sh. NFP, papunësia, paga), që nuk duhen numëruar si publikime të pavarura.

315 kontrolle komunikatash: 273 data pasardhëse përputhen, 13 mospërputhje, 29 dokument/pattern i pagjetur. Një nga 13 mospërputhjet (GDP 2024) u shpjegua nga dy publikime që mungojnë në ledger, dhe burimi pasardhës i saktë u shtua si kontroll i veçantë. Nuk promovohen 12 mospërputhjet e tjera vetëm mbi bazën e rezultatit retrospektiv. 81 nga 81 kontrollet BEA fillestare me datë të përputhur dhe kontrolli shtesë kanë edhe datën e header-it të përputhur. Për BLS data burimore identifikohet nga komunikata e arkivuar me datën në emër; për Census retail data e header-it kontrollohet. EST/EDT kontrollohet kundër IANA America/New_York; ECB përdor Europe/Berlin (zona lokale e Frankfurtit). Orët nuk zhvendosen për të detyruar përputhje. Evidenca e marrë më 08.12.2026 nga arkivat zyrtare të datuara, jo kopje e marrë në kohë reale në vitet historike. known_at_utc është kufiri konservativ (mesnata lokale pas datës së komunikatës), jo timestamp i ingjestimit; historia e revizioneve/anulimeve dhe attestimi i plotësisë mungojnë. verified në overlay nënkupton dokument të paraprakshëm të përputhur, jo certifikim të burimit, aktualit apo gate-it operativ. Evidenca ID është hash i lidhjes së fakteve me identitetin; nuk është hash i HTML origjinal. Nuk janë ndryshuar datat historike të arkivit C1.

## Numërimi sipas familjeve
| Familja | Lidhur | Orar i përdorshëm kërkimor |
|---|---:|---:|
| Employment Situation | 120 | 120 |
| CPI USD | 190 | 190 |
| PPI | 39 | 39 |
| JOLTS | 39 | 39 |
| PCE | 82 | 82 |
| GDP USD | 82 | 82 |
| Retail Sales | 70 | 70 |
| Fed | 62 | 46 |
| ECB | 93 | 93 |
| Gjithsej | 777 | 761 |

## Mangësi në ledger
BEA njoftoi më 21.12.2023 publikimin GDP advance të 25.01.2024 08:30 ET dhe më 25.01.2024 publikimin second estimate të 28.02.2024 08:30 ET. Komunikatat e të dy ditëve ekzistojnë në arkivin BEA. Kërkimi në të gjithë 26,518 rreshtat (jo vetëm HIGH) nuk gjen asnjë USD event_name që përmban GDP në këto dy data. Krahasim me po atë familje të klasifikuar HIGH në ledger. Kjo është provë e dy mungesave konkrete — jo vetëm mungesë prove as-of. Janë regjistruar në C3_confirmed_ledger_gaps.json, secila pa value_id/event_id artificial, me burimin e njoftimit, publikimit dhe dritaren [13:20,13:40) UTC. Nuk janë shtuar në totalin e pandryshuar 2,490; maska e veçantë plus gap është kërkimore.

## Dritaret
C3_published_plan_windows.csv: 341 dritare të bashkuara, 7,210 minuta, në brendësinë konservative [2023-01-04,2026-10-30). C3_plan_plus_external_gap_windows.csv: 341 dritare, 7,240 minuta pas bashkimit të dy gap-eve; shtesë neto 30 min (mbivendosje 10 min). Nuk janë zona të certifikuara të riskut; mungesa e dritares nuk nënkupton leje. Rishikimi i contract tests 10/10 PASS. Union [T−10,T+10) nuk është ndryshuar në repo. Strict: 0 min të certifikuara për plotësi as-of, 2,008,800 UNKNOWN dhe 7,200 EXCLUDED; mbulimi real i përbashkët me tick-et B nuk është vërtetuar. C4 partition C1 mbetet një snapshot i pandryshuar.

## Evidenca
- C3_asof_release_checks.json: çdo kontroll i komunikatës (URL, datë e kërkuar, datë pasardhëse, ecuri, referenca/linja e burimit kur ka).
- C3_central_bank_sources.json: datat zyrtare të kalendarëve Fed/ECB dhe rregullat e orës (për Fed 2023–24 konferenca approximate).
- C3_asof_overlay.jsonl: lidhje 777 identitetesh dhe provat e orareve të njoftuara, me status/provenance/known_at bound.
- C3_remaining.csv: 1,729 rreshta pa dritare të pranueshme.
- C3_confirmed_ledger_gaps.json: dy publikime të munguar. Burime: https://bea.gov/news/2023/gross-domestic-product-third-estimate-corporate-profits-revised-estimate-and-gdp ; https://www.bea.gov/news/2024/gross-domestic-product-fourth-quarter-and-year-2023-advance-estimate ; https://bea.gov/news/2024/gross-domestic-product-fourth-quarter-and-year-2023-second-estimate .
- C3_asof_summary.json, build_asof_evidence.py, CSV dritaret e planifikuara dhe gap. Riprodhim offline: python -B build_asof_evidence.py; python -B test_calendar_contract.py.
- C3_asof_GitHub.json: main identik c6e423198f4575e1f0980e56c26ee5d822e87721; research identik 94d000210234484320976e955799ea6949a24936. Lexim vetëm; asnjë merge, push, ndryshim kodi operacional ose urdhër brokeri.

Pika e parë e hapur C.3: rikuperimi i provave për 1,729 identitete dhe rakordimi i mbulimit (përfshirë 2 GDP gaps), rishikimet e orareve dhe vërtetimi i plotësisë as-of. Për burimet EIA dhe DOL u gjetën orare rutinë/arkiva, jo prova të datuara për çdo datë historike; nuk u promovuan. Për new-home sales/durable goods, datat e ardhshme nga raportet nuk dëshmojnë domosdoshmërisht orën. Për BLS 2025/26 njoftimi i përditësuar për shtyrjet tregon datat e reja, por versioni i disponueshëm nuk provon kohën e publikimit të çdo korrigjimi: https://www.bls.gov/bls/2025-lapse-revised-release-dates.htm. D nuk u nis.
