# Grupi F — Rakordimi

Varësitë: E, Ë. Përgjegjësia: Integruesi me përgjegjësin e fushës.

Pika e nisjes në repo: broker/financial_ledger.py, storage/intent_journal.py. Lexo thirrësit e versionit aktiv para ndryshimit.

## F.1

Nda vëzhgimin e qiriut nga rezervimi i urdhrit

**Pranimi.** Procesi i ndërprerë tregon dallimin midis qiriut të rezervuar dhe vendimit të përfunduar.

## F.2

Lidh intent, attempt dhe transaksion; rikupero pas restart pa retry të verbër

**Pranimi.** Një timeout ruan riskun e rezervuar dhe hap rakordim me identitetet origjinale.

## F.3

Posto kostot, mbylljet e pjesshme dhe NAV me një kalim mbi eventet

**Pranimi.** Bilanci pas mbylljes së pjesshme përputhet me transaksionet e realizuara.

## F.4

Rakordo cash, pozicionet, rezervimet dhe ledger në kufirin ditor

**Pranimi.** NAV dhe rezervimet e ditës së re rindërtohen edhe për pozicion të hapur në mesnatë.

## Dorëzimi

Për çdo ndryshim kapitali ekziston event burimor; çdo UNKNOWN ka rezervim dhe status. Regjistro commit-in, skedarin e provës, çdo kufizim dhe detyrën e parë ende të hapur.
