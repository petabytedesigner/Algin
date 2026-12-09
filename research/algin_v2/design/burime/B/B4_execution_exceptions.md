# Kontrata e përjashtimeve — vetëm projektim, jo integrim në prodhim

- RAW_PRESENT_RESEARCH_ONLY nuk nënkupton mbulim 100%, tradeability, fill ose autorizim backtest-i.
- Identiteti i tick-ut mbetet (burimi, muaji, time_msc_raw, ordinal). UTC kandidate është kolonë e ndarë; nuk zëvendëson raw.
- POSITIVE_PRESENT: vetëm ekzistenca e të paktën një quote ask>bid në qelizë M15. Nuk provon vazhdimësi dhe nuk lejon përdorim të gjithë qelizës pa kontroll të tick-ut, intervalit dhe kostove.
- ZERO_ONLY: të gjitha kuotat e qelizës janë bid=ask>0; ruaj raw dhe flags, por asnjë fill/entry/exit i modeluar mbi to. Mos shto spread artificial, mos fshi dhe mos forward-fill.
- WEEKEND_REFERENCE_CANDIDATE / HOLIDAY_REFERENCE_CANDIDATE: përputhje koha kandidate me referencë OANDA; jo orar i certifikuar MT5. Asnjë fill i sajuar.
- DST_NONEXISTENT_CANDIDATE: qelizë e orës lokale që nuk ekziston sipas modelit +02/+03 europian; nuk është mungesë e certifikuar tick-esh. DST_AMBIGUOUS_REFERENCE: të dy UTC-të trajtohen veçmas, pa zgjedhje arbitrare.
- REFERENCE_OPEN: referenca OANDA ka qiri; raw MT5 nuk ka tick në qelizë. Mund të jetë mospërputhje seance ose mbulim i pjesshëm i historikut. Blloko përdorimin e intervalit për ekzekutim derisa të provohet.
- REFERENCE_UNCOVERED: referenca e certifikuar kërkimore nuk e mbulon intervalin. Blloko përdorimin.
- MISSING_EXPORT: mungesë e plotë; mos plotëso me tjetër burim pa kontratë të veçantë.
- Nëse një pozicion hipotetik kalon në interval të pasigurt, rezultati i replay është i papërcaktuar (jo SL/TP arbitrar, jo exit i supozuar, jo rikrijim nga OHLC). Raporto dhe përjashto skenarin nga statistikat e ekzekutimit derisa të zgjidhet.
- Të dhënat e riprovuara trajtohen si evidencë e re me origjinë; kurrë mos mbishkruaj origjinalin, mos bashko automatikisht dhe mos interpreto zero rows si prova e mbylljes së tregut apo e plotësisë së feed-it.
- Ndryshimi i kontratës së motorit aktual kërkon testim dhe miratim veçmas. Nuk është kryer në B.4.
