# Grupi L — Vëzhgimi dhe incidentet

Varësitë: I, J, K. Përgjegjësia: Operatori.

Pika e nisjes në repo: storage/heartbeat.py, storage/decision_trace.py, operations/audit_archive.py. Lexo thirrësit e versionit aktiv para ndryshimit.

## L.1

Gjurmë nga cycle/candle deri te setup, signal, plan, intent, broker transaction dhe close. Ruaj arsyet për çdo refuzim.

**Pranimi.** Nga një ID rindërtohet vendimi dhe gjendja në kohën kur u mor.

## L.2

Ndaj metrikat e strategjisë nga shëndeti i procesit. Mat moshën e kuotës, vonesën, gabimet e bro­kerit, hapësirën dhe kohën nga rakordimi i fundit.

**Pranimi.** Panel ose raport i lexueshëm edhe kur numri i tregtimeve është zero.

## L.3

Vendos heartbeat të jashtëm me alarm te operatori. Cakto pragje dhe afat reagimi sipas hostit.

**Pranimi.** Alarm i verifikueshëm kur procesi, hosti ose shkrimi i logut ndërpritet.

## L.4

Instalo ndalimin e hyrjeve dhe vazhdimin e vëzhgimit të pozicioneve. Përgatit udhëzime për disk të mbushur, clock drift dhe pozicion pa mbrojtje.

**Pranimi.** Çdo incident ka shkak, pronar, kufi veprimi dhe provë para rifillimit.

## Dorëzimi

Çdo incident ka shkak, pronar, kufi veprimi dhe provë para rifillimit. Regjistro commit-in, skedarin e provës, çdo kufizim dhe detyrën e parë ende të hapur.
