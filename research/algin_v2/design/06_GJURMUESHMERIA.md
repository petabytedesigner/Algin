# Mbulimi i kërkesave dhe i gjetjeve

Burimi për numrat P është README.md §12 në referencën research te 00 dhe rishikimet CATEGORY_1_REVIEW deri te CATEGORY_6_REVIEW. Statuset e vjetra janë prova historike. Kjo tabelë përcakton ku rishikohet pranimi aktual. A01–A18 dhe S01–S16 të auditimeve të dhjetorit kanë hartën përkatëse te 02. Shkronja P si grup pune ka kuptim të ndryshëm nga P1–P75 si identifikues kërkesash.

| Pikat origjinale | Objekti | Grupet e pranimit |
|---|---|---|
| P1, P2, P4, P6, P7, P8, P63 | Baza, instalimi, drejtimi, leximi dhe normalizimi i kohës | A/H/B/I/E |
| P5, P9–P18 | Plan, risk, ekspozim, limitet e ditës, margjinë dhe njësitë | E/F/I |
| P19–P24, P26–P30 | Kontrata e urdhrit, quote, kufiri i çmimit, identiteti dhe efekti | I/J/LL |
| P31–P40 | Gjendja e pozicionit, rakordimi, rikuperimi dhe veprimet e menaxhimit | F/I/J/K/LL |
| P41–P47, P50–P52, P54, P56 | Strategjia, cilësia, qirinjtë, sesionet, lajmet | B/C/Ç/D/DH/E |
| P57–P61, P64–P67, P70–P71, P74 | Evidenca, heartbeat, simulimi, zinxhiri i vendimeve dhe raportet | Ë/F/G/L/M |
| P3 | Instalimi dhe llogaria në hostin përfundimtar | I/K/N |
| P25 | Spread-i faktik sipas instrumentit dhe sesionit | E/I/M/O |
| P48 | Kalibrimi i grade-ve me rezultate të veçuara kronologjikisht | D/GJ/M |
| P49 | Ndjeshmëria sipas instrumentit dhe kostove | GJ/O |
| P53 | Instrumentet e autorizuara nga llogaria | I/O |
| P55 | Cilësia dhe freskia e provider-it të lajmeve | C/E/L |
| P62 | Qëndrueshmëria e hostit, rrjetit, restart dhe energjisë | K/L/M |
| P68 | Cikli Practice me SL/TP, BE, partial, close dhe recovery | J/LL |
| P69 | Replay kauzal me të njëjtin motor logjik | Ç/DH/Ë/G |
| P72 | Krahasimi i menaxhimit BE/partial dhe bazës | GJ/J/M |
| P73 | Periudhë e paprekur dhe regjime tregu | GJ/M |
| P75 | Forward me politika të ngrira dhe rezultat neto | M/N |

## Kontroll i ndërfaqeve që mund të humbin në migrim
- H ↔ K: aplikacioni i vendosur në host duhet të ketë të njëjtën skemë state, varësi dhe politikë si release-i.
- C ↔ E: transmeto monedhën, rëndësinë, intervalin dhe cilësinë e provës. Një kohë actual e zbuluar më vonë nuk përdoret për të ditur paraprakisht hyrjen.
- DH ↔ E ↔ J: lidh identitetin e setup-it, kohën e qiriut, versionin dhe nivelin strukturor. Kur humbet kjo lidhje, plani refuzohet.
- J ↔ F ↔ I: ruaj ID-të e fill-it, reduktimit dhe mbylljes derisa rezervimet dhe bilanci të pajtohen.
- G ↔ LL ↔ M: kur krahasohen rezultate, shkruaj qartë feed-in, spread-in, çmimin e ekzekutimit, shpenzimet dhe politikën e njëjtë ose të ndryshme.
- N ↔ NJ: pronari që mund të ndalë hyrjet ka edhe udhëzimin për mbikëqyrjen e pozicioneve të hapura.
