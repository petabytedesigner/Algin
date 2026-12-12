# Group G — chronological historical research

**Current status, 12 December 2026:** [G_EVENT_RESULT.md](G_EVENT_RESULT.md) completes G.1–G.9 for the separately approved conditional model. Strict B.4 retains its UNKNOWN result; no live certification. GJ.1 awaits approval. Subsequent dated sections below preserve historical findings.

Runs the EUR/USD M15 reference models in source order. The historical GitHub Actions job (or manual workflow dispatch) retrieves the 46 already-collected tick archives using their immutable ID, verifies archive size/SHA256, raw CSV SHA256, reconstructed M15 SHA256 and row/count totals. No market-data source is contacted and no broker order transport is imported. Calendar candidate masks and C4 partition files are hashed on use; calendar C3e preserves 123 events without UTC.

## Run

From the repository root, use the "ALGIN v2 Group G historical replay" workflow.
It runs unit regressions, then the integration branch push or manual dispatch runs the historical pipeline. The default scenario is RESEARCH_OFF, USD 10,000 initial simulated balance, fixed execution policy (see run.json). The job saves a verified checkpoint after February, restarts the process using that hash, and continues through October 2026. On main the automatic push runs regressions. For a fresh full run, choose workflow dispatch.

The actual historical coordinate is raw MT5 calendar month mapped by Europe/Helsinki as a candidate UTC assumption, not certified broker timezone. Nonunique local clock conversion or nonmonotone source chronology is an input failure. A modeled quote with positive spread does not establish actual tradeability. Spread zero remains in the source and in the M15 reconstruction, and cannot fill a modeled order. A zero-only or single-tick bar or missing bar resets the conservative indicator history; the 50-bar minimum and 200-bar rolling maximum are documented. EMA/gates use the existing indicator modules and DH uses immutable pivot ATR, retest and arbitration. Raw ticks remain outside version control.

E evaluates using the simulated F state on decision and again at modeled fill. No account snapshot from a synthetic fixture is reused. The decision plan is frozen, expiry is anchored to confirmation close, quote age 20 seconds, 1 second latency, positive spread cap 2.5 pips. The modeled account uses EUR/USD/USD, margin rate 2%, maximum order units 1,000,000, no broker verification, single position, full initial fill, SL/TP, 1 pip entry/exit slippage, $1 per-side commission plus 0.00001 USD/unit/side, $1 per weekday New York 17:00 rollover (max two per trade), 2 pip entry bound. The conversion bound 2 USD/EUR is a research assumption, not a broker rate. F projects cash, costs, marks, risk reservations, NAV, daily loss, loss streak and peak. The source order (timestamp, ordinal) is preserved, including equal timestamps. An unknown open position or pending outcome freezes subsequent financial decisions; the remaining input months and structural candidates are still inventoried. A halt makes final NAV unknown. Historical performance, broker tradeability, and UTC certification are not asserted. BE/partial strategy management remains a subsequent design/operational task.

The source watermark is the candidate UTC representation of the raw month's first/next day, not a verified UTC coverage claim. A candidate at the exact cut is processed before the next month's quote. A checkpoint contains the last 200 bars, active setup(s), pending/open plan, last quote, and F event chain. The reducer applies each event once; on restart it reconstructs the ledger once from completed events. Output:
- run.json records immutable commit, input manifest, exact environment versions and effective policy.
- Month folder: event ledger (modeled transactions and relevant marks only), decision trace, state, summary, and checkpoint with SHA256 of every file, predecessor SHA and ledger SHA.
- progress.json distinguishes completed, empty and missing months; result.json is produced only after all requested months are processed.
- An incomplete .partial folder never becomes a checkpoint. On failure, the artifact still includes completed months. No partial month is accepted as completed.
- To resume a workflow, use the identical commit/ref and dependency environment, the earlier checkpoint artifact ID and its independently recorded final checkpoint SHA256. The job checks all files, the chain and the complete ordered prefix before continuing. A different profile, balance, code revision, input manifest or dependency version is a different run. No blind retry of ambiguous transactions.

## Scope

RESEARCH_OFF is the agreed research baseline. C3 retrospective masks are annotated on candidate and fill events; RESEARCH_MASK_10 cannot attest clearance. RESEARCH_STRICT_10 rejects entries because C3e documented no certified strict minutes. Do not certify the research baseline as live or strict. GJ owns evaluation, frozen development/holdout split and sensitivity/reporting; do not tune or infer profitability from G's integration run. Operational integration and broker authorization remain separate.

Historical legacy adapters analytics/historical_candidate_price_paths.py, historical_planned_execution.py and historical_sequence.py remain available for existing callers and audits. The G command uses the reviewed DH, E, Ë and F contracts, with Ë shared pricing/fee helpers and F's event reducer. Legacy fixture bridge remains a regression, not historical replay.

## G.5–G.9 continuation, 10 December 2026

The group remains open: [G_CONTINUATION.md](G_CONTINUATION.md). The coverage job (integration continuation branch push or fresh RESEARCH_OFF manual workflow dispatch) separately scans the same immutable 46 months, counts positive/zero quote intervals, and replays each candidate using an independent flat synthetic reference account. It preserves the strict B.4 rejection/censoring rule and does not reset the continuous portfolio. The coverage artifact contains all 22 isolated journals and 46 monthly hash-linked reports. It is not a performance report; any UNKNOWN episode has no net/ NAV. Reproduce separately using `python -m research.algin_v2.g_work.coverage --aggregator /path/to/verified-aggregate --output /new/output` in the pinned environment with read-only artifact access. Existing continuous run and monthly restart semantics are unchanged. The coverage audit itself starts fresh; incomplete output is not a complete result. Do not combine episode totals. G.6 remains blocked until evidence or an explicitly approved alternative model; GJ not started.

## G.6 OANDA source review, 11 December 2026

See [G6_OANDA.md](G6_OANDA.md) and [G6_OANDA_evidence.json](G6_OANDA_evidence.json). The read-only oanda-audit job ran on the isolated research branch, compared the 14 case windows with the archived OANDA v20 M15 MBA reference, and changed no replay policy. Run 48787441947, source commit c87e46ea1e60d29b42eb342a13f3cee37c257252. This is not a certified portfolio or substitute tick feed. G.6 remains open; no broker credentials or orders used.

## G.6 OANDA S5 diagnostic, 11 December 2026

The operator-authorized Category12 manual main dispatch (probe `G6_S5`) completed 8/8 validated historical GETs; see [G6_S5.md](G6_S5.md) and [G6_S5_evidence.json](G6_S5_evidence.json), run 48840793426. No broker mutations; mismatched bid/ask aggregates prevent substitution. G.6 remains blocked for certification pending explicit model decision; strict replay is unchanged.

## Approved event-driven model (12 December 2026)

See [frozen contract](G6_EVENT.md), [verified result](G_EVENT_RESULT.md) and [evidence](G_EVENT_evidence.json). Select `EVENT_DRIVEN_MT5_V1` with `RESEARCH_OFF` in the manual Group G workflow (strict remains default). On the research branch push, Actions ran a 46-month portfolio with a two-process checkpoint restart; no broker I/O. Do not reuse checkpoint identities between models. The conditional simulation finished with 5 modeled exits, no outstanding risk and NAV 9928.09826 USD. No certified performance; sparse sample and gap/zero uncertainty remain for GJ.
