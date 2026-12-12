# Grupi G — Rruga e riprodhueshme

Varësitë: Ë, F. Përgjegjësia: Integruesi me përgjegjësin e fushës.

Pika e nisjes në repo: analytics/historical_planned_execution.py, .github/workflows/. Lexo thirrësit e versionit aktiv para ndryshimit.

## G.1

Lidh kandidatë, ticks, kalendar dhe politika në një komandë kërkimore

**Pranimi.** Komanda e dokumentuar lidh politikën, kalendarin, kuotat dhe rezultatin e të gjithë kandidatëve.

## G.2

Verifiko hash-et reale në hyrje dhe ruaj versionet e kodit/varësive

**Pranimi.** Ndryshimi i një bajti në dataset raportohet para përdorimit.

## G.3

Vendos checkpoint mujor dhe kontroll të përbashkët të muajve në Actions

**Pranimi.** Përmbledhja dallon muaj bosh, të humbur dhe të përfunduar; rifillimi ruan punën e vlefshme.

## G.4

Ndaj raportet historike nga artefaktet operative; dokumento adapterët e vjetër

**Pranimi.** Një operator tjetër mund të rindërtojë rezultatet nga manifesti dhe udhëzimi.

## Vazhdimi i miratuar më 10.12.2026 (G.5–G.9)

### G.5 — Auditimi i kuotave
Klasifiko të gjithë ticks, spread zero, seri dhe intervale. Pranimi: 46 muaj të verifikuar pa modifikim të burimit.

### G.6 — Trajtimi i intervaleve të pasigurta
Përcakto shkakun e provueshëm dhe metodën që ruan kontratën B.4. Pranimi: burim/evidencë e kualifikuar ose miratim i ndryshimit të deklaruar të modelit; pa imputim të fshehtë apo lirimin e riskut.

### G.7 — Auditimi i pengesave
Ekzekuto diagnostikën për secilin kandidat dhe klasifiko refuzimet, intervalet dhe rezultatet e papërcaktuara. Pranimi: gjurmë e verifikuar për çdo kandidat, pa e quajtur portofol.

### G.8 — Riekzekutimi
Riekzekuto backtest-in kronologjik në Actions. Pranimi: të gjithë muajt, ledger i rakorduar, pa pozicion të papërcaktuar që bllokon portofolin.

### G.9 — Verifikimi përfundimtar
Verifiko mbulimin, rakordimin, checkpoint-et dhe riprodhueshmërinë financiare. Pranimi: rezultat i plotë i vlefshëm për skenarin e dokumentuar; GJ vetëm me miratim.

Statusi aktual 12.12.2026: [G_EVENT_RESULT.md](../../g_work/G_EVENT_RESULT.md). G.1–G.9 MBYLLUR për skenarin e miratuar EVENT_DRIVEN_MT5_V1; [baseline strict](../../g_work/G_CONTINUATION.md) mbetet UNKNOWN. GJ.1 pret miratim.

## Dorëzimi

Udhëzim i vetëm ekzekutimi, manifest hyrjesh/daljesh dhe gjurmë vendimi. Regjistro commit-in, skedarin e provës, çdo kufizim dhe detyrën e parë ende të hapur.

Përditësim 11.12.2026: [Rishqyrtimi OANDA](../../g_work/G6_OANDA.md) verifikoi 14 raste me referencën OANDA v20 dhe tick-et MT5. Nuk ndryshoi asnjë rregull; G.6 mbetet pika e rifillimit, G.8/G.9 të bllokuara.

Prova e autorizuar [S5](../../g_work/G6_S5.md), 11.12.2026, përfundoi 8/8 HTTP 200, pa urdhra; referenca nuk zëvendëson MT5. Hapi i radhës: vendim për model historik të veçantë, pa ndryshuar strict B.4.

12.12.2026: [kontrata](../../g_work/G6_EVENT.md) dhe [raporti](../../g_work/G_EVENT_RESULT.md) dokumentojnë Actions 48918343745, 46/46 muaj, 5/5 pozicione të mbyllura, NAV 9928.09826 USD, të gjitha rezervimet të rakorduara në skenarin e miratuar. Nuk pretendohet ekzekutim apo performancë e certifikuar; GJ nuk ka nisur.
