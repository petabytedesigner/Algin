# Specifikimi i sjelljes dhe krahasimi me implementimin

## Një cikël vendimi EUR/USD M15
1. Identifiko dataset-in, instrumentin, mjedisin, monedhën e llogarisë dhe versionet. Për kthimin në UTC duhen prova të orës së burimit për atë interval. Ruaj rendin burimor për çmime të ndryshme në të njëjtën milisekondë.
2. Kontrollo OHLC, vazhdimësinë, sesionin dhe ngrohjen e indikatorëve për qirinjtë e mbyllur. Si bazë ekzistuese lexohen deri në 200 qirinj, me minimum 50. Ndryshimi i fillimit të dritares mund të ndryshojë EMA. Regjistro rregullin e inicializimit.
3. EMA20/50 japin drejtimin dhe ATR14 mat lëvizjen në njësi çmimi. Implementimi i audituar përdor mesataren aritmetike të 14 true ranges. Kalimi në Wilder kërkon version të ri. Pivoti kërkon dy qirinj në secilën anë. D përcakton çastin e ngrirjes së zonës.
4. Shembull ilustrues me pivot 1.10000 dhe ATR 0.00100: zona ±0.20 ATR ka gjerësi 0.00040. Thellësia 30% lejon LONG deri në 1.10008 dhe SHORT deri në 1.09992. Te pivoti thellësia bëhet 50%. Në D.1 pronari zgjedh mes retestit të skajit ose pranimit të pivotit. Ruaj versionin ekzistues për krahasim.
5. Skadimi ekzistues është katër qirinj për retestin. Në skanim të vonuar aplikohen koha e mbylljes, skadimi i setup-it dhe afati i veçantë i sinjalit. Ruaj ATR në breakout dhe në konfirmim. Retesti dhe refuzimi i hyrjes nga risku janë dy evente të lidhura.
6. Metrikat e implementuara japin mesataren e peshuar × 100 × cilësinë e pattern-it. Metrika opsionale e pamatur hiqet edhe nga emëruesi. Pragjet ekzistuese janë A≥80, B≥60, C≥40. Vetëm A/B janë kandidatë për plan. Ruaj metrikat, faktorët shumëzues dhe arsyen e refuzimit.
7. Kodi përdor London 08–17, New York 08–17 dhe Tokyo 09–18 sipas orës lokale të secilit. Java FX e modeluar shkon nga e diela 17:00 te e premtja 17:00 në New York. Tirana përdoret për paraqitje. Statusi tradeable merret veçmas nga brokeri.
8. Në historik preferohen 10 minuta para dhe pas lajmit përkatës me ndikim të lartë. Konventa e propozuar është [T−10, T+10). Në zhvillim filtri operativ është OFF. Në snapshot parametrat operacionalë janë 30/30. Në E miratohen profile të emërtuara. Kur filtri është ON dhe besueshmëria e burimit është UNKNOWN, bllokohen hyrjet. Mbrojtja e pozicionit vijon.
9. Planifiko me bid/ask dhe funds/exposure të rakorduara. Para dërgimit kontrollo ndryshimin e kohës, çmimit dhe gjendjes së llogarisë. Ruaj intent përpara dërgimit. Efektin e urdhrit e përcakton transaksioni i rakorduar.
10. Regjistro bilancin e realizuar, P/L të hapur, NAV, marginën dhe rezervimet. Kur ndërpritet historia e çmimeve me pozicion të hapur, ruaj pikën e fundit të njohur dhe pasigurinë e intervalit pasues.

## Baza numerike për migrim
Burimi është config.py dhe risk/trade_plan.py në commit-in research të 00. Këto janë vlera ekzistuese për krahasim. Buxheti për përdorim real miratohet te N.

| Kontrolli | Baza e audituar |
|---|---|
| Risk për A / B | 1% / 0.5% e minimumit mes bilancit dhe NAV |
| Kufiri i përgjithshëm / instrument / valutë | 1% / 1% / 1%, me rezervimet |
| Pozicione | 3 gjithsej, A deri 2, B deri 3, brenda kufijve monetarë |
| Bllokim hyrjesh | 3 humbje rresht, 2% humbje ditore e realizuar ose 5% drawdown nga kulmi i NAV |
| SL dhe objektivi | maksimumi mes 1.5 ATR dhe 3 pip; zgjerim me strukturën kur aplikohet; objektivi 3R |
| Margina / kuota / spread | maksimum 50% e marginës së disponueshme të përshtatur, kuotë deri 20 sekonda, spread deri 2.5 pip |
| Menaxhim | preview ekzistues propozon BE në +1R dhe reduktim 50% në +1R; rendi kur ndodhin së bashku dhe kuptimi neto i BE mbyllen te J |

LONG hapet nga ask dhe vlerësohet për dalje nga bid. SHORT anasjelltas. Konverto riskun për njësi në monedhën e llogarisë. Pas kufizimit nga buxheti, margina dhe maksimumi i instrumentit, rrumbullako njësitë poshtë. Kontrolli përfundimtar përdor çmimin më të keq të lejuar të hyrjes dhe kostot e modeluara. Shembull aritmetik: buxheti 50 USD dhe humbja e modeluar 0.002 USD për njësi japin tavan 25 000 njësi para kufijve të tjerë. Gap në dalje mund ta kalojë humbjen e modeluar.

## Ndërfaqja dhe pronësia e gjendjes
Koordinatori merr sinjal, politika dhe snapshot të llogarisë. Kthen refuzim ose plan. Adapterët prodhojnë të njëjtën skemë ngjarjesh me identitet, kohë dhe efekt, duke ruajtur etiketën simulim/Practice/live. Journal zotëron tentativën, brokeri zotëron gjendjen e ekzekutuar, ledger regjistron pasojën financiare. CSV dhe raportet rindërtohen nga ngjarjet.

PREPARED → SENT → FILLED / REJECTED / CANCELLED / UNKNOWN. Për efekt të pjesshëm ruhen sasia kumulative, mbetja dhe statusi i saj. UNKNOWN kalon në gjendje përfundimtare nga provë e lidhur me tentativën. Mbrojtja pas fill-it kërkon trade ID, llojin, çmimin dhe statusin e SL/TP. Një 404 ose mungesa në inventar e vetme nuk vërteton mbylljen.

Para POST persistohen çelësi unik për llogari/sinjal dhe ID e tentativës. Në crash mes shkrimit dhe dërgimit kërkohet rakordim. Kursori avancon pasi ruhen efektet ose ripërpunohet idempotentisht nga pozicioni i mëparshëm. Migrimi i skemës fillon mbi kopje me kontroll versioni, identiteti dhe checksum.
