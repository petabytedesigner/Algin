# Grupi K — Hosti, siguria dhe rikuperimi

Varësitë: H, F. Përgjegjësia: Operatori.

Pika e nisjes në repo: storage/intent_journal.py, storage/lifecycle_state.py, operations/forward_supervisor.py. Lexo thirrësit e versionit aktiv para ndryshimit.

## K.1

Zgjidh hostin përfundimtar dhe regjistro versionet, sinkronizimin UTC, hapësirën, energjinë, rrjetin dhe mbikëqyrjen e procesit. Në Android përfshi kufizimet e baterisë.

**Pranimi.** Procedurë instalimi nga zero për hostin e zgjedhur.

## K.2

Izolo kredencialet sipas mjedisit, kufizo aksesin, masko loget dhe cakto rotacion e revokim.

**Pranimi.** Inventar i referencave të sekreteve pa vlerat e tyre.

## K.3

Siguro një shkrues të vetëm, ruajtje atomike të journal/cursor, kopje rezervë të enkriptuar dhe kontroll të integritetit.

**Pranimi.** Restaurim në dosje të re me të njëjtën gjendje ose bllokim të shpjeguar.

## K.4

Në restart ndalo hyrjet, rilidh brokerin, rikuperoni transaksionet e humbura, rakordoni ekspozimin dhe vetëm pastaj hapni ciklin e ri.

**Pranimi.** Procedurë rikuperimi me kohën e matur, humbjen e matshme të të dhënave dhe kufijtë e pranuar.

## Dorëzimi

Procedurë rikuperimi me kohën e matur, humbjen e matshme të të dhënave dhe kufijtë e pranuar. Regjistro commit-in, skedarin e provës, çdo kufizim dhe detyrën e parë ende të hapur.
