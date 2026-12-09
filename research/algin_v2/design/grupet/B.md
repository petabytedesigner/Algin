# Grupi B — Tick-et MT5

Varësitë: A. Përgjegjësia: Integruesi me përgjegjësin e fushës.

Pika e nisjes në repo: research/mt5_ticks/, analytics/historical_tick_csv.py. Lexo thirrësit e versionit aktiv para ndryshimit.

## B.1

Izolo shkarkimin e shkurtit 2023 dhe ruaj diagnostikën e ndërprerjes

**Pranimi.** Paketa e shkurtit 2023 ose shkaku i dokumentuar me intervalin e papërdorshëm.

## B.2

Krahaso orën e burimit kundrejt provave në periudha dimër/verë

**Pranimi.** Hartë kohe me burim, interval dhe prova në kufijtë DST, në të dy drejtimet.

## B.3

Normalizo tick-et me ordinal për përplasjet në milisekondë

**Pranimi.** Dy tick-e me të njëjtin timestamp dhe çmime të ndryshme ruhen sipas rendit burimor.

## B.4

Klasifiko boshllëqe, pushime dhe spread zero për muaj

**Pranimi.** 46 rreshta Jan 2023–Tet 2026 me gjendje për secilin muaj dhe hendek të shpjeguar.

## Dorëzimi

Tabelë 46 muajsh me mbulim real, UTC dhe përjashtime. Regjistro commit-in, skedarin e provës, çdo kufizim dhe detyrën e parë ende të hapur.
