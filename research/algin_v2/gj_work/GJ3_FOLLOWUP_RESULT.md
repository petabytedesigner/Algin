# GJ.3 — S3/S12 follow-up, 12.12.2026

Supersedes the NOT_RUN entries S3 and S12 in the original GJ3_RESULT, not the original evidence. Parent main `9b94689ff0e0a9e6e48ddf7686cb38aa01283ee9`. Pre-registered [manifest](GJ3_FOLLOWUP_MANIFEST.md), commit `89c44847086c197f32b28d3251123b366376599e`, [Actions run 49002391957](https://github.com/petabytedesigner/Algin/actions/runs/49002391957) SUCCESS, 39/39 unit+regression tests, 46/46 monthly candidate payload and ledger hash/seq parity S0, artifact [16629295838](https://github.com/petabytedesigner/Algin/actions/runs/49002391957/artifacts/16629295838), archive SHA256 `2415ef839e565a4907f2d56108925e30c1e324a08af316b41c95d3adad3cbf84` checked against GitHub metadata, expires 12.03.2027. Same frozen raw input, 105035436 ticks, 95235 bars, 46 months; no new holdout. Conditional event model only, no broker verification or orders.

| Skenari | Sinjale | Hyrje/mbyllje | F/H | Net USD | NAV USD | DD observed % |
|---|---:|---:|---:|---:|---:|---:|
| S0 |22|5/5|1/4|-71.90174|9928.09826|1.526377|
| S3 |22|5/5|1/4|-71.90174|9928.09826|1.526377|
| S12 |22|5/5|1/4|-71.90174|9928.09826|1.526377|

Financial parity S3 and S12, no unresolved horizon. S3 candidate payload and ledger SHA identical S0; S12 same candidate payload but different decision sequence and hash. Drawdown is conditional known-event sample, not guaranteed. Independent verifier reconciles all monthly S0 hashes with prior GJ3, candidate identities, wait provenance/TTL, cross provenance, cash and trade counts.

## S3 — gradual crossing
643 first close-cross arms; 249 mature on next closed bar, 324 insufficient buffer, 68 pivot changed, 2 reset; no unresolved arms at horizon. Breakout count rises 6760 -> 7009, valid retests 655 -> 680, consumed 680, trend/reset rejects 527 -> 548, grade C 80 -> 84; 22 B and 14 D unchanged. None of 249 graduated snapshots generated an A/B candidate; no new/lost ID, full candidate payload and ledger parity. Isolated change does not solve scarcity. Preserve baseline in absence of independent evidence; no live change.

## S12 — wait for first valid quote
| Candidate UTC modeled coordinate | Wait | Re-evaluation | Terminal |
|---|---:|---|---|
|2024-02-09 10:15|793ms|RESERVED_MODELED|NO_ENTRY_UNUSABLE_QUOTE at 10:15:00.941, 148ms after reserve and before modeled 1s latency|
|2024-06-12 10:00|8509ms|RESERVED_MODELED|NO_ENTRY_UNUSABLE_QUOTE at 10:00:09.711, 1202ms after reserve|
|2026-03-11 15:45|2ms|LOSS_STREAK_LIMIT|LOSS_STREAK_LIMIT|
|2026-07-10 14:00|57ms|LOSS_STREAK_LIMIT|LOSS_STREAK_LIMIT|
|2026-08-06 00:00|368ms|LOSS_STREAK_LIMIT|LOSS_STREAK_LIMIT|

All 5 first zero-spread observations found a new positive quote before original TTL. Three failed risk recheck (post-lock first denials become 8 streak + 2 session); two reserved in the research model only, then zero spread caused original pending cancellation. No further retries, no extra trades. Existing `Replay.quote` rejects a pending zero before checking `ready`; first case at 148ms proves early cancellation in the model; second at 1202ms occurs beyond latency. No evidence of actual broker order failure. Separate prospective S12b research might distinguish observation before modeled readiness from post-submission uncertainty, with explicit causal semantics, no synthetic fills and no retry after ambiguous submission. Do not modify this frozen test after results.

## Recovery and remaining scope
[Recovery audit/design](GJ3_RECOVERY.md) identifies all 17 initial scenarios' lock chronology (and S0/S3/S12 follow-up). GJ3_RECOVERY baseline/followup JSON are reproducible via recovery_audit.py. This is no reset or loss lock removal. No live proposal based on 5 trades or shadow episodes. S12 rechecks lock as intended. S3/S12 now tested; S10 and S13 NOT_RUN due verified clock/normal closure and outside-session tradeability lacking (G6_EVENT and G_coverage_evidence; broker_verified/clock_certified false). S15 NOT_RUN until J.3 event management. These cannot be honestly certified by further repetitions of same dataset; record as deferred dependencies, not passed tests. Strict news point-in-time remains UNKNOWN (no UTC imputation). GJ.4 can interpret tested matrix separately without pretending unresolved dependencies were solved.

## Durable evidence
- GJ3_FOLLOWUP_summary.json SHA256 `0b65ed2684b0e5dba9d96ccc6291dc32f9f79c570a256c03addaa9b8298a5f0e`
- GJ3_FOLLOWUP_months.json SHA256 `f17b2e5e4a249443bc973d4da7243ac2ca083cc9102620b07d40915229f9b3a1`
- GJ3_FOLLOWUP_verification.json reproducible via `verify_followup.py <new-extracted-artifact> <prior-extracted-artifact> --output verification.json`.
- GJ3_RECOVERY_baseline.json SHA256 `7b28ecd15d3b2fccf086b57e7bc29bbbe90f8d68d71f1b6447f795a666d1d57f`, GJ3_RECOVERY_followup.json SHA256 `eef1eade4a0dbfbfab642732feec95e50f1a7d45e0abd9c3624286598cb77581`.
- Artifact raw audit candidates.jsonl `8366755170827bd826635c460b874271446137677af37d0a104bf611e5a83294`, decisions.jsonl `ad945ef9820f2be34d466c48059b6c962ea57b8e7fa6c42993a7a3baaade3bb1`, gradual.jsonl `87e6aef43b3353cf9864b53524e576bb2c78b3025b82f435359e12b1bf36faca`. Raw artifact has expiration; repository stores durable summary, month chains, detailed verification, recovery evidence and reproducible runner. No raw price files uploaded to repo.
