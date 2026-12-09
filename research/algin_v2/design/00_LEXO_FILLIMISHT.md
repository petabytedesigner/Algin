# ALGIN • Dosja inxhinierike v2.0
**9 dhjetor 2026 | A–G të trajtuara për projektim/kërkim/prototip dhe integrim offline. G.1–G.4 të verifikuara në Actions; rezultati financiar RESEARCH_HALTED_UNKNOWN. GJ.1 pas miratimit. Certifikimet dhe integrimi real të hapura.**

ALGIN merr qirinj të mbyllur, identifikon breakout dhe retest, kontrollon politikat e hyrjes, llogarit madhësinë e pozicionit dhe ndjek çdo veprim deri te transaksioni dhe rezultati financiar. Rikuperimi pas ndërprerjes është pjesë e arkitekturës. Shërbimi duhet të rindërtojë riskun e çdo pozicioni përpara se të hapë një tjetër.

## Si përdoret dosja
1. Lexo 01 për arkitekturën, 04 për sjelljen dhe parametrat, 05 për incidentet dhe pranimin.
2. Te 02 gjej grupin sipas varësive. Hap kartën përkatëse te grupet/. A–GJ ruajnë identifikuesit e v1.0. H–NJ mbulojnë zhvillimin operacional. O dhe P janë zgjerime të pavarura.
3. Te 03 kontrollo pikën e rifillimit. 03A është regjistri i detyrave. 06 lidh kërkesat origjinale me grupet. 07 mban vendimet e hapura.
4. Te burime/ ndodhen dy auditimet e datuara. Nëse kodi ka ndryshuar që prej raportit, dokumento diferencën dhe përdor evidencën e versionit aktual.
5. Për një chat të ri përdor versionin e repo-s në GitHub, lexo 00, 03 dhe 03A. Ndiq detyrën e parë të hapur me varësi të mbyllura. Regjistro provat në repo; ZIP i përditësuar vetëm kur kërkohet nga pronari.

## Burimi dhe objekti
Repo: petabytedesigner/Algin. Referencat e audituara janë main c6e423198f4575e1f0980e56c26ee5d822e87721 dhe research/category30-prebacktest-04-execution-2026-12-06 në 223bc8aec457e7cd66c8de89a44c1ae06dffed30. A.1 përcakton HEAD-in në momentin e zbatimit. Paketa përmban dokumentet. Për ndërtimin duhen repoja, paketat historike dhe, sipas fazës, hosti dhe aksesi përkatës.

EUR/USD M15 përdor MT5 për historikun dhe OANDA për operimin. Objektivi kalendarik është 1 janar 2023 deri më 31 tetor 2026 përfshirë, me kufi ekskluziv 1 nëntor 00:00 UTC. Raporto mbulimin faktik të përbashkët. Kategoria 2 dhe korrigjimet UTC ripërdoren nga ALGIN_Category2_Consolidated_2026-12-06.zip. Hulumtimi fillon nga rreshtat pa provë ose me konflikt. FMP është rrugë legacy për inventarizim. Website-i i ngarkimit manual është projekt ndihmës i veçantë.

## Kur quhet i përfunduar një version
- Kërkesat brenda fushës kanë rezultate të lidhura me commit, manifest ose transaksione. Gjurmët e vjetra pranohen kur përputhen me kontratën e synuar.
- Për EUR/USD M15 mbyllen kriteret e zhvillimit bazë dhe verifikohet instalimi, rikuperimi e rakordimi. Për live kërkohen raportet GJ dhe M, kufij të miratuar dhe vendimi i veçantë te N. NO_GO është rezultat i vlefshëm i vlerësimit.
- Për operim vlejnë provat e hostit, llogarisë dhe versionit konkret. NJ vazhdon gjatë jetës së shërbimit. Instrumentet dhe timeframe-t shtesë pranohen sipas O/P.

**Lexo statusin aktual te 03 dhe 03A përpara PDF-it të mëparshëm (manuali PDF është dokument bazë historik, jo tracker aktual).**
