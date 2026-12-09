# Grupi H — Integrimi i kodit dhe konfigurimi

Varësitë: A. Përgjegjësia: Integruesi i projektit.

Pika e nisjes në repo: operations/runtime_audit.py, config.py. Lexo thirrësit e versionit aktiv para ndryshimit.

## H.1

Inventarizo degët edhe për ndryshime të barasvlershme të bashkuara me squash. Shëno modul, pronar dhe thirrës.

**Pranimi.** Tabelë me vendimin ripërdor, migro ose arkivo për çdo ndryshim relevant.

## H.2

Nga commit-i i identifikuar përgatit ndryshime të vogla me adapter kompatibil. Mbaj emrat publikë gjatë migrimit.

**Pranimi.** Secili ndryshim ka diff të kufizuar, sjellje të pritshme dhe mënyrë rikthimi.

## H.3

Lidh konfigurimin e lexuar nga runtime dhe replay me skemë, version e digest. Refuzo fusha të panjohura, njësi të papërcaktuara dhe profile të përziera.

**Pranimi.** Një manifest rindërton parametrat efektivë dhe mjedisin.

## H.4

Përgatit publikim nga commit i fiksuar, me varësi të fiksuara, kontroll të ndryshimeve dhe ndarje të sekreteve nga CI e kërkimit.

**Pranimi.** Paketë e riprodhueshme dhe evidencë CI për commit-in kandidat.

## Dorëzimi

Paketë e riprodhueshme dhe evidencë CI për commit-in kandidat. Regjistro commit-in, skedarin e provës, çdo kufizim dhe detyrën e parë ende të hapur.
