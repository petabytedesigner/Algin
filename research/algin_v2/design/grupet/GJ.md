# Grupi GJ — Vlerësimi dhe dorëzimi

Varësitë: G. Përgjegjësia: Integruesi me përgjegjësin e fushës.

Pika e nisjes në repo: analytics/historical_evidence_gate.py, analytics/walk_forward.py. Lexo thirrësit e versionit aktiv para ndryshimit.

## GJ.1

Ngrij politikat dhe ndarjen zhvillim/holdout para analizës

**Pranimi.** Periudhat development/holdout dhe kriteret janë regjistruar para shqyrtimit të holdout-it.

## GJ.2

Raporto qirinj, setup-e, refuzime, hyrje dhe humbje mbulimi

**Pranimi.** Tabela shpjegon kalimin nga qirinj te setup-e, hyrje dhe dalje të rakorduara.

## GJ.3

Krahaso ndjeshmërinë ndaj kostove dhe dritareve të lajmeve me të njëjtët kandidatë

**Pranimi.** Raport sensitiviteti për kalendarin, spread, slippage dhe BE/partial, me politikë të ngrirë.

## GJ.4

Dorëzo rezultatin me pasigurinë, kufijtë dhe vendimin për fazën pasuese

**Pranimi.** Përfundim që citon kampionin, përjashtimet, kufijtë dhe vendimin për fazën pasuese.

## Dorëzimi

Raport i riprodhueshëm ose përfundim i dokumentuar se evidenca është e pamjaftueshme. Regjistro commit-in, skedarin e provës, çdo kufizim dhe detyrën e parë ende të hapur.

## Përditësim 12.12.2026 — GJ.0 auditim i miratuar

GJ.0a–g është mbyllur në scope auditim i pandryshuar, me [raportin dhe regjistrin e vendimeve](../../gj_work/GJ0_AUDIT.md), [evidencën e funnel](../../gj_work/GJ0_trace_evidence.json) dhe [skanimin diagnostik](../../gj_work/GJ0_scan_summary.json). Actions 48992011561, 46/46 muaj, 22/22 payload-e, barazi e plotë e trace me G.8. Asnjë ndryshim operacional, input, broker order ose baseline. Raporti i GJ.0 ndan shkaqet e provuara nga hipotezat dhe identifikon defektin numerik 20% (dy raste, një first denial).

GJ.1: [protokolli](../../gj_work/GJ1_PROTOCOL.md) dokumenton metodologjinë, ndarjen eksploruese dhe kriteret; holdout real nuk është i disponueshëm, skenarët e rinj që kërkojnë semantikë ende duhen specifikuar përpara testit. Nuk pretendohen kushtet e pranimit strikt të holdout-it. GJ.2 për baseline e dokumentuar dhe rakorduar. GJ.3 dhe GJ.4 ende të hapura; hapi i parë i radhës është të ngrijmë skenarët konkretë dhe të bëjmë sensitivitetin e izoluar në Actions, jo të ndryshojmë strategjinë operative.
