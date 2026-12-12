# G.8/G.9 — Backtest kronologjik i përfunduar për skenarin e miratuar (12.12.2026)

**G.1–G.9 MBYLLUR për integrimin dhe skenarin kërkimor EVENT_DRIVEN_MT5_V1; strict B.4 mbetet UNKNOWN, performanca reale nuk certifikohet. GJ.1 pret miratim.** Nuk ka urdhër brokeri, ndryshim strategjie/risku/kalendari, apo optimizim. G.6 u miratua nga pronari pas shpjegimit të 11.12.2026; kontrata u ngrirë [para replay](G6_EVENT.md).

## Provenance
- [PR #53](https://github.com/petabytedesigner/Algin/pull/53), commit i ekzekutuar `ea1e8a577a6e5afb3f9cedb300795da3125e4ca3`; [run #48918343745](https://github.com/petabytedesigner/Algin/actions/runs/48918343745): unit 31/31, historical SUCCESS, 16/16 PR CI në commit-in e kodit. Coverage/oanda-audit qëllimisht SKIPPED; nuk u bë asnjë kërkesë te brokeri.
- 46/46 muaj janar 2023–tetor 2026; 105,035,436 ticks, 95,235 M15, 36,025,386 zero; integriteti ZIP/raw/reconstructed bars dhe numrat mujorë identik me manifestin. 22/22 payload-e kandidatësh identik SHA256 me G.7.
- [Checkpoint artifact 16592925646](https://github.com/petabytedesigner/Algin/actions/runs/48918343745/artifacts/16592925646), ZIP SHA256 `d3221893b2fb6ab4bfc64cabd1dbcfb93d1aa968bdba0cc564322bcb368852a0`; [verification 16593090122](https://github.com/petabytedesigner/Algin/actions/runs/48918343745/artifacts/16593090122), ZIP SHA256 `080a2ff87e0f43b702b6f4c67b7648b63d953bb50fc816c372888e8a1bdc0bd0`, JSON SHA256 `16b00271ac5134f17c91028402a8e607cb63b33792d6e38a32f25486ee2342c7`. Metadata skadimi 12.03.2027. Shkarkuar dhe verifikuar SHA të dy ZIP-eve, 46 checkpoint-e, 184 skedarë, 61,607 evente F, rend/hash i çdo eventi dhe cash nga transaksionet në mënyrë të pavarur. Ledger `1f69bacc91b9d68c9ea47ee18c9ad8c4164759262cd8a0e58ac4a361d387bedc`, checkpoint final `a3b84adda8aaee0db31bd6d47b9c861ccfd0865b461abb06eaef49d9162f60c4`. Restart pas shkurtit në proces tjetër në të njëjtin job; nuk pretendohet restart ndër host-e dhe as replay i dytë raw i të gjithë muajve. Verifikuesi i Actions riaplikoi F dhe kontrolloi çdo ekzekutim, kostot, statusin dhe kapitalin.
- [Evidenca numerike e qëndrueshme](G_EVENT_evidence.json), SHA256 `66d33e88476cd3a082e09c799312b73d540dccbde765fa1549318b8e7d5c70c6` përmban raportin e verifikimit, hash-et mujore, të gjitha 79 prekjet zero, maksimumin e gap, dhe hash-et e kandidatëve. Raportet raw të plota mbeten në artifacts.

## Rezultati i skenarit RESEARCH_OFF

RESEARCH_COMPLETE_MODEL_ONLY; halt=null, risk outstanding=0, pozicione/pending=0. 10,000 USD fillim, final cash=NAV 9,928.09826 USD, net -71.90174 USD (-0.7190174%); 5 hyrje/dalje, 1 fitore/4 humbje, 20% vetëm në këtë kampion të vogël; 6 rezervime, 1 anuluar. 17 pa hyrje: 6 SESSION_BLOCK, 5 QUOTE_INVALID_SPREAD, 5 LOSS_STREAK_LIMIT, 1 NO_ENTRY_STALE_QUOTE. Pas 3 humbjeve të njëpasnjëshme mbeten 5 kandidatë të bllokuar nga risku; nuk resetohet artificialisht streak. Fee 14.53508 USD, financing -4 USD, gross -53.36666 USD. Drawdown i sample-ve të vlerësuara 153.88914 USD, 1.526377%; jo maksimum i garantuar, 16 evente me NAV të papërcaktuar gjatë tranzicioneve/stale mark.

| Hyrje, UTC kandidat | Drejtimi | Dalja | Net USD | Risk nominal USD |
|---|---|---|---:|---:|
| 2023-09-27 09:45:06.317 | SHORT | SL | -43.88576 | 50 |
| 2023-12-29 20:45:01.714 | SHORT | TP | 124.5596 | 49.7805712 |
| 2024-06-26 19:15:01.022 | SHORT | SL | -46.64585 | 50.4033692 |
| 2024-09-02 18:30:05.964 | LONG | SL | -61.82893 | 50.17013995 |
| 2024-11-04 12:30:01.671 | LONG | SL | -44.1008 | 49.8609953 |

## Kufizime dhe evidencë e riskut

- 26,447 kuota zero me pozicion të hapur, 376 intervale raw >20s, të gjitha kanë tick pasues; maksimum 259,277,333 ms rreth fundvitit 29.12.2023–01.01.2024 (nuk provohet downtime i tregut). Pa MARK/fill mbi kuotë zero; 60,141 mark-e pozitive. 79 prekje TP (0 SL) nga zero në tregtinë fituese, 02.01.2024 10:12:17.132–10:12:56.639 UTC kandidat. Dalja vetëm në kuotën pozitive 10:12:56.650; koha/ekzekutueshmëria reale mbeten të pasigurta. Nuk e përdorim si provë të brokerit.
- Më 02.09.2024 humbja -61.82893 USD tejkaloi rezervimin nominal 50.17013995 USD me 11.65879005 për shkak të çmimit të modeluar në SL/gap dhe kostove. Risku i rezervuar nuk është tavan i garantuar i humbjes; nuk kufizohet P/L artificialisht. Kjo gjetje duhet vlerësuar në GJ. Asnjë ndryshim parametrash pas rezultatit.
- Modeli RESEARCH_OFF nuk provon kalendarin strict ose 123 ngjarjet pa UTC, clock UTC MT5 i pacertifikuar, tradeability dhe kostot reale të brokerit jo të verifikuara; SL/TP dhe fill i plotë, BE/partial jashtë scope. Mbulimi faktik i feed-it dhe rezultatet alternative mbeten të pasigurta. Strict B.4 i paprekur, status RESEARCH_HALTED_UNKNOWN; nuk përzihen dy NAV.
- Vetëm 5 tregti, jo bazë për përfundim mbi fitimprurjen. GJ.1: plan i ndarë vlerësimi, rreziku i gap, bllokimi pas loss streak dhe trajtimi i pasigurisë; periudhat e shqyrtuara nuk pretendohen si holdout i paprekur. Mos nis operim ose GJ pa miratim.
