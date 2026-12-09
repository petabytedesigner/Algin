# Vendimet që kanë ndikim në sjellje

| Vendimi | Kur mbyllet dhe kush e mbyll | Propozimi për shqyrtim | Çfarë ndodh nëse mbetet hapur |
|---|---|---|---|
| Orët dhe mbulimi i burimit | B/C, integruesi me prova nga datat përkatëse | Korrigjim i versionuar për interval ose familje release; ngjarjet pa orë mbeten date-only | Përjashtim ose skenar pasigurie me ndikim të raportuar |
| Retesti i pivotit dhe breakout gradual | Para DH, pronari i strategjisë te D | Ruaj bazën aktuale. Specifiko veç alternativën që pranon pivotin dhe kalimin gradual | Krahasimi mbetet në versionin aktual, sjellja e re nuk merr etiketë të miratuar |
| ATR në çastin e breakout-it | D, pronari i strategjisë | Përdor ATR të qiriut para breakout-it për pragun, për të shmangur vetëndikimin nga impulsi. Ruaj edhe ATR të breakout-it për analizë | Ndal ndryshimin e formulës deri në vendim |
| Konsumimi i setup-it dhe skadimi | D/E, pronari | Propozim: retesti i parë që plotëson kriteret strukturore fikson konfirmimin. Gates japin refuzim për atë sinjal. TTL i hyrjes përcaktohet në sekonda nga mbyllja | Blloko promovimin e sinjalit me afat të papërcaktuar |
| Filtri i lajmeve | C/E dhe para Practice, pronari | Historik ±10 minuta, datë pa orë dhe mbulim të panjohur të shënuar. Operim ON kërkon provider me freski dhe mbulim të provuar | Zhvillimi mund të vazhdojë me profil OFF. Për operim përdoret vetëm politika e miratuar |
| Kostot dhe renditja brenda një timestamp-i | Ë, integruesi | Ruaj ordinalin burimor. Për evente nga burime të pavarura përdor rend konservativ të dokumentuar dhe raport sensitiviteti | Ekzekutimi i paqartë etiketohet i tillë |
| BE / partial / emergjencë | J para LL, pronari | Konfirmo rendin kur koinçidojnë, njësitë minimale dhe nëse BE llogaritet në entry apo pas kostove | Veprimi mbetet preview |
| Forward dhe kriteret ekonomike | Para GJ/M, pronari | Shkruaj minimumin e tregtimeve, periudhën, riskun, tolerancën ndaj kostove dhe kriteret e ndalimit para shikimit të rezultateve | EVIDENCË E PAMJAFTUESHME ose NO_GO |
| Hosti, rezervat dhe alarmet | K/L, operatori dhe pronari | Zgjidh Termux ose host të dedikuar, cakto RTO/RPO, monitor të jashtëm dhe kontakt kujdestar | Vëzhgim i mbikëqyrur |
| Live ose zgjerim i fushës | N/O/P, pronari | Miratim i veçantë për mjedis, kapital, instrument dhe version | Ruhet profili i fundit i autorizuar |

Për çdo vendim shto datën, autorin, variantet, arsyen, skemën ose parametrin e prekur, versionin që hyn në fuqi dhe kriterin për ta rihapur. Ndryshimi i kërkesës hap revision të re dhe lidhet me grupet e prekura.

## Vendimi i miratuar C.3e — 08.12.2026

Pronari miratoi mbylljen e grupit C për projektim/kërkim, jo pranimin strikt. Ruhet mekanizmi i lajmeve, kalendari, +/-10 minuta historike dhe rastet pa orë origjinale/propozim. Ndërpritet kërkimi individual si kusht për zhvillimin; nuk ndryshon politika UNKNOWN kur filtri ON. Certifikimi point-in-time/plotësia dhe integrimi operacional rihapen përpara pranimit përkatës ose me burim të versionuar të përshtatshëm. Prova dhe arsyet: burime/C/C3e_Raporti_final_2026-12-08.md.

## Vendimet aktuale 09.12.2026
D: R1–R4 finalizuar në bisedë; Ç: qirinj midpoint, feed-e të ndara, prehistory e munguar e dokumentuar; DH: snapshot immutable dhe tranzicione; E: profile news + TTL 30 min/kuotë 20s/llogari 20s si kandidat kërkimor, risk baseline; Ë: ordinal, rend eventesh, bound, gap halt. Shih raportet përkatëse në burime. Nuk ndryshon konfigurimi operacional; miratimi për live/Practice është veçmas. F radha.
