# Grupi I — Llogaria dhe adapteri OANDA për lexim

Varësitë: H, F. Përgjegjësia: Integrimi me brokerin.

Pika e nisjes në repo: broker/account_reconciler.py, broker/account_instruments.py, risk/reconciled_account.py. Lexo thirrësit e versionit aktiv para ndryshimit.

## I.1

Verifiko mjedisin, identitetin e maskuar të llogarisë, monedhën, llojin dhe instrumentet e autorizuara.

**Pranimi.** Profil llogarie me burim, kohë, precision dhe margin rate.

## I.2

Mblidh trades, pending orders, transaksione që nga kursori dhe snapshot të fondeve. Kur snapshot ndryshon gjatë leximit, rakordo deri në një kufi konsistent.

**Pranimi.** Inventar me cursor dhe evidencë për çdo njësi të hapur e rezervuar.

## I.3

Përkthe përgjigjet boshe, jo të plota, 401, 429 dhe ndërprerjen e rrjetit në gjendje të dallueshme. Kufizo përsëritjet vetëm për lexime të sigurta.

**Pranimi.** Tabela gabim → vendim → kohë rifillimi dhe alarm.

## I.4

Ndërto ExposureBook dhe LossState nga transaksionet. Separo depozitat dhe tërheqjet nga rezultati i strategjisë.

**Pranimi.** Snapshot i shpjegueshëm i NAV, riskut, cooldown dhe rezervimeve.

## Dorëzimi

Snapshot i shpjegueshëm i NAV, riskut, cooldown dhe rezervimeve. Regjistro commit-in, skedarin e provës, çdo kufizim dhe detyrën e parë ende të hapur.
