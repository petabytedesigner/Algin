# Statusi aktual — 11.12.2026

**Grupi G HAPUR: G.6/G.8/G.9 BLLOKUAR.** G.1–G.4 janë të përfunduara për mekanizmin, jo backtestin e plotë financiar. Vazhdimi G.5–G.9 dhe rezultatet e reja: [G_CONTINUATION.md](G_CONTINUATION.md). Pika e rifillimit G.6; [rishqyrtimi OANDA 11.12.2026](G6_OANDA.md) verifikoi 14 raste në 12 muaj, 33,646,807 tick. [Prova S5](G6_S5.md) përfundoi (8/8 HTTP 200, run 48840793426); gjetjet dokumentohen në [evidencë](G6_S5_evidence.json). Hapi pasues kërkon vendim për një skenar historik të veçantë me supozime të ngrira. Kontrata strict mbetet e pandryshuar; GJ nuk është nisur.

---

## Raporti historik i 09.12.2026 (pika e rifillimit më poshtë është e tejkaluar)

# Grupi G — rruga e riprodhueshme (09.12.2026)

**G.1–G.4: MBYLLUR për integrimin kërkimor dhe verifikimin e riprodhueshmërisë. Rezultati financiar i backtestit: I PAZGJIDHUR (RESEARCH_HALTED_UNKNOWN).** Ky është rezultat negativ i modelit mbi të dhënat aktuale, jo dështim i job-it dhe jo certifikim i strategjisë. GJ.1 ishte pika e propozuar para vazhdimit G.5–G.9; tani pika e radhës është G.6. Mos kalo në operim.

## Evidenca e GitHub Actions

- Baza e harmonizuar: `0e150a73812609277e0942bb4e99840a0c3912c2` (PR #47).
- PR #48; commit i ekzekutuar `20eac53a203e58a94a70380a840b42393dae77e2`.
- [Run përfundimtar #48425007081](https://github.com/petabytedesigner/Algin/actions/runs/48425007081): unit 15/15; historical SUCCESS; 16/16 workflows të PR në commit-in e kodit me success. Ekzekutimi i mëparshëm #48424163167 (14/14) kishte të njëjtin rezultat semantik dhe hash ledger. Ndryshimi i dytë shtoi vetëm evidencën e DH dhe kuotës së refuzuar.
- [Artifact #16343968012](https://github.com/petabytedesigner/Algin/actions/runs/48425007081/artifacts/16343968012): SHA-256 `9161fddf8aa39694ce1c10a56a3ab6dfe31fa91db6d9c770f0155903e068aadd`. Metadata e skadimit: 09.03.2027. Hash-i i ZIP-it, 46 checkpoint-e, 184 skedarë hash-uar dhe 405 evente të F u verifikuan veçmas nga artifact-i i shkarkuar. `G_evidence.json` ruan run receipt, rezultat, përmbledhje mujore dhe SHA-t e checkpoint-eve.
- Rifillim real i procesit pas 2023-02: `96e0d3d9cd63de9968a5b2c230f5847784e2b521b5029feb2d3787f452c4edfa`; tail `7f0096856b18eea89f4aea2a5a36b1029356a55b3eb14414a9c21c93ddad73ec`. Ledger: `e8dcad39e0091a589abb46ac649f583b26099994467a00d1ae6f1f8d2ad0e7aa`. Manual restore i artifact-it në një workflow tjetër është implementuar; rifillimi i provuar është dy procese në të njëjtin job, jo provë e një hosti të dytë.
- Burime: 46 ID immutable të artifact-eve, SHA-256 të ZIP/CSV/M15 dhe kalendarit, Python dhe varësitë fikse në manifest/receipt. Artifact-et kanë retention të kufizuar; pas skadimit kërkohen kopjet identike të A.4, asnjë rikonstruksion pa provë. Nuk u publikuan arkivat raw në Git.

## Çfarë ndodhi në simulim

46/46 muaj raw MT5 (2023-01–2026-10), 105,035,436 ticks, 95,235 M15; 0 muaj të munguar ose bosh. 6,760 breakout; 655 retest të konsumuara; 527 TREND_OR_RESET, 80 GRADE_C, 14 GRADE_D, 12 PATTERN_OR_CANDLE_REJECTED; 22 A/B, 22 kandidatë pas arbitrazhit. 2,523 expired, 2,893 invalidated, 634 superseded, 55 unknown. Këto janë numra të skenarit konservativ, jo mbulim i certifikuar i tregut.

Më 27.09.2023, 09:45:06.317 sipas koordinatës UTC kandidate, u modelua një hyrje SHORT. Më 09:49:13.697, burimi dha bid=ask=1.05582000, ordinal=0, raw flags=134. Spread zero nuk provon kuotë të tregtueshme; u shënua UNUSABLE_QUOTE. Rezervimi 50 USD mbeti aktiv; 0 dalje të rakorduara; 21 kandidatë të mëvonshëm EXCLUDED_AFTER_HALT. Cash-i i njohur 9998.62602 USD përfshin tarifën e hyrjes, nuk është NAV ose humbja përfundimtare e strategjisë. NAV final null. Asnjë urdhër brokeri, asnjë rregullim i pragjeve ose optimizim për të shmangur këtë halt.

Grupi GJ duhet të trajtojë pasigurinë, të ngrijë politikat dhe planin e development/holdout para analizës, të dallojë hendekun e mbulimit dhe të shqyrtojë, si skenar më vete, një metodë të vlefshme për spread zero/gaps pa simulim të pabazuar ose lirimin artificial të riskut. Kërkimi RESEARCH_OFF nuk certifikon C strict, 123 pa UTC, kohën MT5 ose tradeability. BE/partial dhe runtime janë jashtë implementimit G. Mos përdor rezultatet e G për të deklaruar fitim, win rate, drawdown final ose gatishmëri live.
