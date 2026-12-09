# Grupi C — Kalendari

Varësitë: A. Përgjegjësia: Integruesi me përgjegjësin e fushës.

Pika e nisjes në repo: research/mt5_calendar_harmonization/, analytics/historical_calendar.py. Lexo thirrësit e versionit aktiv para ndryshimit.

## C.1

Lexo paketën e konsoliduar dhe riprodho numërimin sipas statusit

**Pranimi.** Numërimi i rreshtave dhe identiteteve rakordohet me versionin e paketës.

## C.2

Lidh çdo korrigjim UTC me identitet, burim dhe saktësi

**Pranimi.** Çdo UTC e korrigjuar lidhet me provën. Regjistro veç scheduled, actual, tentative dhe date-only.

## C.3

Ndërto dritaret EUR/USD nga koha e njohur para ngjarjes, bashko mbivendosjet

**Pranimi.** Për një lajm në 10:05 UTC provo të dy skajet dhe bashkimin me një lajm fqinj.

## C.4

Deklaro mbulimin dhe trajtimin e kohës së panjohur në raport

**Pranimi.** Raporti ndan minutat e mbuluara, intervalet e pasigurta dhe kohën e përjashtuar.

## Dorëzimi

Kalendar me version, total të rakorduar dhe intervale ku hyrja mbetet e papërcaktuar. Regjistro commit-in, skedarin e provës, çdo kufizim dhe detyrën e parë ende të hapur.

## Statusi i mbylljes C.3e — 08.12.2026

MBYLLUR për projektim/kërkim me kufizime të dokumentuara; jo certifikim strikt. Ruaj 123 rreshtat pa orë origjinale/propozim dhe 1,432 rastet pa provë paraprake të mjaftueshme. Kërkimi individual nuk është kusht për zhvillimin e D. Certifikimi point-in-time dhe integrimi operacional mbeten të hapura me kushtet në burime/C/C3e_Raporti_final_2026-12-08.md. Pika pasuese D.1 pret miratim.
