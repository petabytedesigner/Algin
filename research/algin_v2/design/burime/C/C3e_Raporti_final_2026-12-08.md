# C.3e — Mbyllja e grupit C për projektim dhe kërkim • 08.12.2026

## Vendimi i pronarit
Pas diskutimit të C.3d, pronari konfirmoi se rastet pa orë UTC u lanë qëllimisht pa u plotësuar gjatë konsolidimit të mëparshëm. Kalendari dhe mekanizmi i lajmeve ruhen. Pas propozimit për C.3e si etapë përfundimtare, pronari autorizoi: “Ok vazhdo me grupin C dhe përfundoje”. Ky miratim mbyll punën kërkimore, jo certifikimin e të dhënave ose autorizimin operativ. Nuk kërkohen më 1,432 verifikime individuale si kusht për vazhdimin e projektimit. Evidencat dhe kufizimet nuk fshihen.

## Pranimi i detyrave origjinale
- C.1: MBYLLUR. 26,518 rreshta unikë; 2,490 HIGH EUR/USD; 398 review; SHA i paketës dhe ledger-it të pandryshuar.
- C.2: MBYLLUR për gjurmueshmëri kërkimore. 274 propozime me burim; ruhet dallimi scheduled/actual/tentative/date-only. Asnjë orë nuk certifikohet artificialisht.
- C.3: MBYLLUR për projektim/kërkim me kufizimet e miratuara. Modeli offline [T−10,T+10) dhe bashkimi u realizuan; 09:54:59 jashtë, 09:55:00 brenda, 10:14:59 brenda, 10:15:00 jashtë për T=10:05 UTC. Me T2=10:12 bashkimi është [09:55,10:22). 29/29 teste të ripërsëritura. Maska e orareve paraprake kandidate: 461 intervale / 10,720 minuta; me boshllëqet paraprake GDP/ISM 10,765 minuta. Asnjë maskë nuk është leje hyrjeje.
- C.4: MBYLLUR për raportim. 2,016,000 minuta gjithsej; 2,008,800 UNKNOWN dhe 7,200 EXCLUDED; 0 minuta strict të certifikuara. Ndarja origjinale C4_partition.csv ruhet.

## Ruajtja e vendimeve UTC
2,367/2,490 kanë një orë origjinale ose të propozuar; 123 nuk kanë asnjërën. Brenda 123: 71 UNRESOLVED, 27 DATE_ONLY_NO_SINGLE_CLOCK, 21 SECONDARY_DATE_CLOCK_CONFLICT, 4 DATE_CONFIRMED_CLOCK_UNRESOLVED. 7 nga 123 kanë vetëm referenca alternative të pasigurta (Lagarde), ndërsa 116 nuk kanë asnjë reference clock. Kjo shpjegon diferencën e dy metrikave. Nuk plotësohet asnjë fushë, nuk fshihet asnjë identitet dhe nuk promovohet asnjë alternativë. C3e_preserved_without_utc.csv është inventar vetëm-lexim i këtyre 123 rreshtave, jo një ledger i ri. Të gjithë gjenden brenda 1,432 rreshtave me evidencë paraprake të pamjaftueshme.

1,058/2,490 (42.49%) me orar paraprak kandidat dhe 1,432 të mbetur: kjo mat evidencën paraprake, jo mbulimin e orëve UTC dhe jo progresin e zhvillimit. Mungesat GDP, ISM, Flash PMI dhe EIA të dokumentuara në C3–C3d, përfshirë dallimin date-only/embargo, statuset dhe referencat, mbeten të gjitha të ruajtura. Nuk ndryshojnë union-et ose të dhënat burimore. C3d mbetet raport historik i gjendjes së asaj etape.

## Kushtet e përdorimit dhe detyrat e hapura
1. Vetëm skenar kërkimor i etiketuar me version, proveniencë, pasiguri dhe kufizime. Kandidati retrospektiv nuk është orar i provuar para ngjarjes.
2. Kur filtri i lajmeve është ON dhe mbulimi është UNKNOWN, mos lejo hyrje të re; mbrojtja/menaxhimi i pozicioneve nuk bllokohet. Mos interpreto mungesën e një ngjarjeje ose të një dritareje si clearance.
3. Certifikimi point-in-time, plotësia, revizionet/anulimet dhe mbulimi i përbashkët me tick-et B mbeten të hapura dhe bllokojnë pranimin strikt të backtest-it me news gate ON. Rihap kërkimin vetëm nëse nevojitet për këtë pranim ose disponohet burim i versionuar i përshtatshëm. Nuk kërkohet pranim artificial i të dhënave të paplota.
4. Integrimi operacional nuk është kryer. Kontrata half-open e projektimit ndryshon nga skaji fundor inclusive i modulit historik të audituar. Përpara integrimit miratohet kontrata dhe testohen thirrësit. Në snapshot: ENABLE_NEWS_FILTER=False, 30/30 operacional; asnjë ndryshim. Në E miratohen profilet. Aktivizimi operacional kërkon vendim të veçantë dhe burim me freski/mbulim të provuar.
5. Pika e rifillimit: D.1, vetëm pasi pronari të miratojë fillimin e D. Grupi D ka varësi A; certifikimi strikt i kalendarit nuk është pengesë e projektimit të strategjisë.

## Evidencat finale
C3e_closure_summary.json; C3e_preserved_without_utc.csv; C3e_tests.txt; C3e_GitHub.json. Krahasimi GitHub read-only: main c6e423198f4575e1f0980e56c26ee5d822e87721; research/category30-prebacktest-04-execution-2026-12-06 94d000210234484320976e955799ea6949a24936, identik me C3d (0 ahead/behind). Pa ndryshim kodi/dege, merge, commit, push, broker, apo fillim të D.
Riprodhim testesh: nga burime/C, python -B -m unittest -v test_calendar_contract test_c3b test_c3c test_c3d. Dosja origjinale C3d ruhet e veçuar; C3e përditëson statusin e projektimit dhe shton evidencën e mbylljes, jo kalendarin.
