# Verifikimi, incidentet dhe procedura e publikimit

## Shtresat e provës
Në analizën statike ndiq nga burimi i kuotës deri te shkrimi në ledger dhe kontrollo ku ndryshon kuptimi i kohës, riskut ose statusit. Një kalim CI nuk mbyll një problem semantik. Në fazën e ndërtimit, për çdo ndryshim të sjelljes ruaj një shembull normal dhe një shembull kufitar me hyrje, rezultat të pritshëm dhe rezultat faktik. Tabela më poshtë është projektim për pranimin e ardhshëm.

| Rasti | Injektimi / gjendja | Çfarë duhet vërejtur |
|---|---|---|
| Ndryshimi i orës | Javë kur SHBA dhe Evropa ndryshojnë orën në data të ndryshme | Konvertim sipas zonës dhe datës. E njëjta UTC në strategji, lajme dhe quote |
| Qiri nga e ardhmja | Vendimi merret një sekondë para mbylljes së M15/H1 | Qiriu mbetet i paarritshëm për indikatorin |
| Lajm tentative | Vetëm data, dy evente të ngjashme ose korrigjim pas ngjarjes | Nuk krijohet minutë sintetike. Ruhet arsyeja dhe ndjeshmëria e përfundimit ndaj përjashtimit |
| Dy sinjale/kuota me të njëjtën kohë | Dy instrumente konkurrojnë për buxhet | Përparësia e deklaruar jep të njëjtin rezultat pas rinisjes, me risk brenda kufirit |
| Gap përmes SL | Kuota e parë e ekzekutueshme pas gap-it ka kaluar stop-in | Modeli raporton çmimin e arritshëm ose ekspozimin e panjohur. Shënon tejkalimin e humbjes së planit |
| Rrjeti bie pas dërgimit | Brokeri ekzekuton, përgjigjja humbet | Një rezervim, asnjë ridërgim automatik, lidhje e mëvonshme me transaction ID |
| BE dhe partial në të njëjtin tick | Plotësohen dy kushte menaxhimi | Veprime të serializuara, gjendje e rifreskuar dhe mbrojtje e verifikuar midis tyre |
| Pozicion manual | Sasi e hapur ndryshon jashtë procesit | Evidencë e ndërhyrjes, bllokim i hyrjeve, rakordim i njësive dhe kapitalit |
| Shkrim i ndërprerë | Rrëzim para/pas commit-it lokal, ose hapësirë e pamjaftueshme | Ruhet checkpoint-i i fundit i vlefshëm. Hyrjet mbeten të bllokuara deri në rakordim |
| Kredencial i skaduar | 401 pas rikthimit | Alarm me llogari të maskuar. Ekspozimi mbahet i panjohur derisa të lexohet brokeri |
| Raport me pak raste | Pak tregti në një regjim ose inpute pa mbulim | Kampioni dhe përjashtimet shfaqen. Evidenca e pamjaftueshme lejon ndalimin e promovimit |

## Për operuesin
**Nisje.** Kontrollo tag-un, hash-in e politikës, mjedisin dhe orën. Nisu në vëzhgim. Kontrollo diskun, pronarin e lock-ut, heartbeat dhe hyrjet e fundit të journal-it. Lexo account/trades/orders dhe transaksionet pas cursor-it të ruajtur. Në mospërputhje ruaj snapshot-et dhe qëndro në rakordim. Pas rakordimit, kontrollo portën e profilit dhe autorizimin për atë llogari.

**Humbje komunikimi pas një urdhri.** Regjistro çastin dhe identitetin e tentativës. Ndal tentativat e reja sipas fushës së rrezikut. Lexo historinë që nga cursor-i i fundit i sigurt. Lidh urdhrin, trade, njësitë dhe mbrojtjen me transaksionin. Në dyshim mbaj rezervimin, njofto operatorin dhe shëno incidentin të hapur. Mos e mbyll me një timeout, 404 ose hamendësim.

**Fill pa mbrojtje të verifikuar.** Kalo në karantinë dhe alarmo operatorin menjëherë. Lexo pozicionin dhe urdhrat mbrojtës. Veprim korrigjues vetëm sipas procedurës së miratuar për llogarinë. Regjistro kush autorizoi, efektin dhe rakordimin terminal.

**Ndalim dhe rikthim versioni.** Ndal vetëm hyrjet e reja, inventarizo veprimet në pritje dhe vazhdo mbikëqyrjen e ekspozimit ekzistues. Eksporto journal, ledger, cursor dhe versionet. Nëse skema ka ndryshuar, rikthe në kopje të izoluar, importo transaksionet e reja dhe krahaso NAV, njësitë dhe SL/TP. Rifillo nga gjendja e brokerit e rakorduar. Një rollback i kodit nuk zhbën një transaksion.

**Publikim.** Ndaji lejet për kërkim, vëzhgim, Practice dhe live. Dosja e release përmban SHA-në, manifestet, shembujt e pranimit, incidentet e hapura, personin përgjegjës, mjedisin dhe mënyrën e ndalimit. Owner-i përcakton hostin, kufijtë e ekspozimit, afatin e ndërhyrjes, objektivin e kohës së rikthimit dhe humbjen e tolerueshme të të dhënave. Një prag i pacaktuar që kërkohet për release është vendim i hapur.

## Provat historike dhe forward
Pararegjistro ndarjen kronologjike të të dhënave, metrikat, pragjet e kalimit, minimumin e rasteve të pavarura, kohëzgjatjen dhe mënyrën e trajtimit të rezultateve të papërcaktuara. Eksperimentet krahasuese mbajnë të njëjtët kandidatë para filtrit. Për menaxhimin raporto si ndryshojnë edhe kandidatët e mëvonshëm kur koha e mbajtjes së pozicionit ndryshon. Mbaj një raport për eksperiment të izoluar dhe një për rrjedhën e plotë të portofolit. Nëse një holdout është parë gjatë projektimit, shënoje dhe cakto një periudhë të re të paprekur ose forward për pretendimin e ardhshëm.

Regjistro gross result, komisione, financing, net result, risk në R, drawdown nga NAV, streak, profit factor, shpërndarje sipas muajit dhe sesionit. Kur emëruesi është zero shëno të papërcaktuar. Përllogarit spread-in vetëm një herë kur është tashmë në bid/ask. Ruaj ndarjen midis kostos së modeluar dhe tarifës së konfirmuar nga brokeri.
