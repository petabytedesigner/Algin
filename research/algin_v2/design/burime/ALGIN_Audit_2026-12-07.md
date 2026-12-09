# ALGIN — audit i pavarur, 7 dhjetor 2026

## Scope and evidence
Read-only repository audit; no source commits, no broker requests, no trades. Main c6e423198f4575e1f0980e56c26ee5d822e87721; research 223bc8aec457e7cd66c8de89a44c1ae06dffed30. Full clone, tracked inventory 287 files, 179 Python files, 37,374 Python lines, 44 workflows, 52 docs, 67 Python test files. AST parse/import inventory and compileall, full unittest on both snapshots, pip check, runtime preflight, targeted source inspection, branch ancestry, Actions run and artifact inventory. Not a line-by-line semantic certification of every file, not live/Termux evidence. No independent full tick payload download or historical calendar re-attestation in this audit.

## Verdict
Main: 758 tests passed; research: 930 discovered, 928 passed, 2 failed. Imports and dependency check pass. Research runtime preflight BLOCKED (CI_WORKFLOW_ACTION_NOT_PINNED); broker write gates LOCKED. Research branch is 99 commits ahead, 106 changed files, +12,461/-3 lines vs main. 34 remote references including HEAD; 30 branches not ancestors of main (not necessarily unintegrated content: squash/cherry-pick possible); 12 remote branches not ancestors of research. Do not merge wholesale.

## Findings register
| ID | Severity | Evidence / impact | Acceptance criterion |
|---|---|---|---|
| A01 | P0 backtest | Full suite failures in tests/test_phase_d_category20.py::DependencyAndWorkflowAuditTests tests on workflow policy and offline contract. operations/runtime_audit.py:99-120 requires pinned checkout & setup Python. category30-prebacktest-03-calendar.yml and category30-prebacktest-04-execution.yml use floating v4/v5; category30-eurostat-original-html-probe.yml and category30-mt5-tick-pilot.yml omit required setup-python. | All workflows meet reviewed policy; entire suite green, not just category tests. |
| A02 | P0 data | Actions 47696148281 failure; 45/46 monthly artifacts, February 2023 missing; 609,844,455 bytes compressed; 90-day retention expires 2027-03-06. Job 146229468984 waits 35 min then no completion marker. No terminal failure diagnostics preserved, root cause unknown. | Preserve existing packages/digests; isolate Feb and capture diagnostics; verify exact complete month inventory. |
| A03 | P0 data | research/mt5_ticks/validate_month.py:8-41 checks raw window counts not actual coverage; accepts zero-row weekdays, equal bid/ask, timestamp ties; report clock_verified=False and coverage_verified=False. | Independent gap/calendar audit and clock evidence, manifest, source identity, policy for zero spread and ties. |
| A04 | P0 integration | Raw schema time_msc_raw,bid,ask,flags vs analytics/historical_tick_csv.py:11-33 time_utc,bid,ask. Reader rejects conflicting millisecond ties/equal bid/ask which collector accepts. No normalizer or source sequence ordinal. | Preserve raw order; clock map and deterministic tie policy with tests; no invented prices/times. |
| A05 | P0 integration | git grep finds replay_sequence and read_ticks used only by unit tests, not production research CLI. No end-to-end command binding immutable candidate archive, tick data and calendar, instrument, fees, policy, output. | Single reproducible research run with input hashes/config/version and all outcomes. |
| A06 | P0 validity | analytics/historical_evidence_gate.py:26,177,192-229 locks 16 candidates (2/6/1/7 by year), 9 development and 7 holdout; insufficient sample, no realistic net P&L clearance. | Audit signal funnel and bias; freeze holdout; no parameter tuning on holdout; report insufficiency. |
| A07 | P1 policy | config.py NEWS_LOCKOUT 30/30; ENABLE_NEWS_FILTER=False. historical_calendar.py uses 10m windows, research only. Strategy replay uses separate NewsFilter. | Explicit config snapshots and compare disabled/10/30 separately with same candidate set; distinguish live and research. |
| A08 | P1 boundaries | historical_calendar.py:12-13 accepts 2023-01-04 <= t < 2026-10-30 UTC; price attested interval 2023-01-03 to 2026-10-31 UTC; raw collection Jan 1 to Nov 1 (raw clock). | Declare requested, collected, usable overlap and excluded reasons; do not extend end arbitrarily. |
| A09 | P1 risk | historical_sequence.py blocks all future entries if any unresolved quote gap; max gap can trigger expected weekend or inactivity; no explicit market-closure handling. Conservative not a bug by itself but can truncate years after first trade. | Distinguish scheduled closure from missing data; report blocked tail and unresolved exposure, never fabricate closure. |
| A10 | P1 model | historical_quote_execution.py:93-159 fixed slippage, full fills, fixed commission per side and fixed rollover debit; BE/partial immediate, not broker evidence. No partial execution fills/price-bound checks at broker, no margin liquidation. | Explicit sensitivity and independently sourced cost schedule, production parity contracts, gap stress. |
| A11 | P1 accounting | historical_sequence.py collects all PositionMarks into memory, scans rollover_times per mark; daily downside combines changes at same quote, unresolved result balance remains last settled although partial/cost marks may exist. | Streaming bounded state, separate cash/realized/unrealized/liability, explicit unresolved account, event-level reconciliation. |
| A12 | P1 policy drift | replay_sequence takes caller policy and cooldown; main.build_risk_policy uses config, production reconciled_account.py:323-339 30-min cooldown. Older analytics/strategy_replay.py imports policy factory from CLI entrypoint. | Shared typed policy factory, one versioned config, comparative parity tests. |
| A13 | P1 provenance | historical_candidate_price_paths.py:163-260 accepts payload and prints hard-coded source_price_sha256; analyze itself doesn't recompute/compare that hash. HistoricalCalendar hardcodes archive digest and 2490 count. | Verify actual bytes at input boundary and propagate manifest identity; make dataset versions explicit. |
| A14 | P1 architecture | Multiple research simulators (conservative_backtest, strategy_replay, candidate_price_paths, quote replay + sequence) with differing contracts. Legacy production risk/exposure helpers and oanda_patch coexist. | Establish canonical path per purpose; adapters for legacy, no deletion before call-site/tests/branch review. |
| A15 | P1 production readiness | main.py observe-only; config ORDER_WRITES_ENABLED=False; broker transport independent lock; trade_executor write methods disabled; current main logs RISK_NOT_RECONCILED. | Preserve locks; operational release separate from backtest. |
| A16 | P1 instrument scope | main INSTRUMENTS lists XAU_USD/BTC_USD, market_sessions.py:57-76 rejects non-FX; historical bridge only EUR_USD USD integer units. | Explicit supported-instrument registry; don't promise unsupported symbols. |
| A17 | P2 maintenance | requirements ranges not hash locked; README refers to November baseline and Python >=3.10 while runtime audit allows 3.11–3.14; docs execution stale. 44 workflows, 52 docs, 37 analytics modules. | Versioned release manifest, dependency lock, canonical docs, archive research evidence separate from runtime. |
| A18 | P1 CI | Category 4 CI tests only selected historical files; monthly runner has no aggregate all-month gate, artifacts temporary. | Mandatory full CI plus independent dataset manifest gate and archival retention; no redundant rerun of successful months. |

## Architecture direction (proposal, not changes)
Core: typed domain contracts (signal, market event, risk decision, order intent, financial event), pure strategy/risk with injected policy and clock. Application: shared decision pipeline, lifecycle and accounting orchestration. Adapters: OANDA read/write locked, historical replay, MT5 raw acquisition, calendar providers. Data: immutable raw, normalized, verified manifests. Research: distinct experiments and canonical event runner. Operations: monitoring, safe recovery, CI, release gates. Tests: contracts/unit, scenario/negative, integration golden replay, full regression, separate practice read-only verification. Preserve existing interfaces first; incremental moves only after tests.

## Recommended sequencing for later design
Freeze evidence/baseline first; fix regressions and data contracts; investigate sparse signals and parity before profit claims; normalize/validate real ticks; integrate canonical runner with shared policy and manifest; audit costs and scenario bounds; design refactor; independent release gates. Do not turn on live orders, disable tests, tune holdout, delete branches, or merge 99 commits as one unit.

## Monthly artifact inventory (observed server metadata, not independently recomputed hashes)
name,id,compressed_bytes,server_digest,expires_at
mt5-raw-ticks-2023-01,16006582933,13199363,sha256:ac7078f7cbd29da384efc6083a8d2530ef801fe5f7bf76ad14621d6373464ef8,2027-03-06T20:12:17Z
mt5-raw-ticks-2023-03,16006514013,13194150,sha256:29ca7d817ab3c5dd834900a6b535c274436a76ad151e4cd81e5c32056c5c5fcf,2027-03-06T20:12:17Z
mt5-raw-ticks-2023-04,16006879162,7111562,sha256:d65f2eac39cdc270a85cc7a43ed00c93696335bd271cb5e2b9879da8993b7f68,2027-03-06T20:12:17Z
mt5-raw-ticks-2023-05,16006248958,8392852,sha256:0bf744a0fa5534ec55100f41b18fddff2e800a5d67673b3b926d96c708231701,2027-03-06T20:12:17Z
mt5-raw-ticks-2023-06,16007267230,7998934,sha256:d63b32409e6e3d58d73160bce370ecbc4e6bd8018185ca7942d481a29a69c54f,2027-03-06T20:12:17Z
mt5-raw-ticks-2023-07,16007182443,8495077,sha256:7b64ed7696f69526e6d2aaab5b7cbff45235215d9d347559d51f93bab80642de,2027-03-06T20:12:17Z
mt5-raw-ticks-2023-08,16007615942,10037090,sha256:97115a4b773a6cc7447b8479a53a57775590cb0b6d5769ec5f9ee1c2ecdeca42,2027-03-06T20:12:17Z
mt5-raw-ticks-2023-09,16006962326,8430356,sha256:2f49cf3e5c44e63cedcf4f4665a59b0110a20f46476fa192b18a86b8296ba96d,2027-03-06T20:12:17Z
mt5-raw-ticks-2023-10,16006644328,10684192,sha256:7fd837b4b1fbce82a7038f689b986851e7c80bcd4eff55465a68f1770dcdb38f,2027-03-06T20:12:17Z
mt5-raw-ticks-2023-11,16007296694,8151712,sha256:b769d4f8fc27e41c2028ea89a22ed75b32968976a83096cb9eed06897a660c20,2027-03-06T20:12:17Z
mt5-raw-ticks-2023-12,16007248514,15878989,sha256:3264e48a02cef02186e92cd40740210161900090cb32a2eb546f06a226e803d0,2027-03-06T20:12:17Z
mt5-raw-ticks-2024-01,16007636005,31203187,sha256:91915b6565fafc2878da3a7d0da5b7f411791839b58eb2b0d914dd77bb33ed53,2027-03-06T20:12:17Z
mt5-raw-ticks-2024-02,16007428127,19082704,sha256:5d690d8a832ecb24d854205980d0d22846e1f03122d69b2b915dd62573e1bde0,2027-03-06T20:12:17Z
mt5-raw-ticks-2024-03,16007780154,10447696,sha256:d21a412ad95339c2f5fe4ef1c61085624f1351cfeae9c0369808e3f402acf4e0,2027-03-06T20:12:17Z
mt5-raw-ticks-2024-04,16007283813,8253214,sha256:863e5b0cfd7095c03a3537cf83e1dddd2922df2aadfc38ee831fc120a808dd19,2027-03-06T20:12:17Z
mt5-raw-ticks-2024-05,16007496509,5610528,sha256:cde9a7d7b6b99971fa81d0860edb85e53a3814a39b1b7a479aacdc7da038fcdd,2027-03-06T20:12:17Z
mt5-raw-ticks-2024-06,16007098206,5171641,sha256:6b97e92af4118da6df724af6ac586c809ce5753978f6956241d554367d7fc6b9,2027-03-06T20:12:17Z
mt5-raw-ticks-2024-07,16007122382,6922867,sha256:2366e703bb225185a0609358a569a6c6a4b1ff64b404f367ab9b6c25a6333991,2027-03-06T20:12:17Z
mt5-raw-ticks-2024-08,16007626707,7204964,sha256:3050bef89e77f5de920f57e4df569df995221a717dada90cbfab7b155f6bc714,2027-03-06T20:12:17Z
mt5-raw-ticks-2024-09,16007252290,7112593,sha256:25b9b854e09dfb0db5643f32a862b95aafa4f558c57e98703b50480e1339cab7,2027-03-06T20:12:17Z
mt5-raw-ticks-2024-10,16007457650,7177761,sha256:49ec1a4e9d54345cd417d7fb7ead7105bb4463de99ac690d1a1d303310ed1058,2027-03-06T20:12:17Z
mt5-raw-ticks-2024-11,16007327236,8337734,sha256:fdd6fda9463575754ce856644e2e47d9db3b9cd974394c89f5181bb93062b24e,2027-03-06T20:12:17Z
mt5-raw-ticks-2024-12,16007032873,7452343,sha256:7c4719ba072b8c78efcf08d951156443a5f664c757c3e8220cbdad31da31811c,2027-03-06T20:12:17Z
mt5-raw-ticks-2025-01,16008030438,8073515,sha256:9175b63c766fd859e894553926dc2766606bbb2219c05cc95d539ee15cb59df2,2027-03-06T20:12:17Z
mt5-raw-ticks-2025-02,16007133693,7389623,sha256:d82497c3720d9a3d489bb0bc8ddc42b08aff22cd134452a2140f45c864241aed,2027-03-06T20:12:17Z
mt5-raw-ticks-2025-03,16006858372,10278880,sha256:048d9952ec9a52938eff4ebc0c3f5212b534080469b05ff7e39866482491a9b1,2027-03-06T20:12:17Z
mt5-raw-ticks-2025-04,16007414230,20922410,sha256:07a61bf6ecc1ccf4f89723b6d47da86738b5e237b312a9c13f5bfd6757c26184,2027-03-06T20:12:17Z
mt5-raw-ticks-2025-05,16007327525,14887558,sha256:93390d8a25cf7e788214f5d77d83a498b341154b6bb74f4d2bd2c4eef94a9d57,2027-03-06T20:12:17Z
mt5-raw-ticks-2025-06,16007781129,13898160,sha256:94e43aedeed68488d8089744043f8cc6a9202ef9711e784e4b7b7c5814c34933,2027-03-06T20:12:17Z
mt5-raw-ticks-2025-07,16007876481,12036185,sha256:e94c2292e2384a63ab42e8d46c4e7bdd237eadf9b66246a201bc2fe6b4782b8d,2027-03-06T20:12:17Z
mt5-raw-ticks-2025-08,16007677255,10064245,sha256:5e41c7fd224744c692f328dd0318ec5c421d957d0e45f785693c7a22fc84957d,2027-03-06T20:12:17Z
mt5-raw-ticks-2025-09,16007424519,8184383,sha256:6300fa221caff025dd2dd3cd8ea8dfc1826254ee4704c8a332142c1801ce51ac,2027-03-06T20:12:17Z
mt5-raw-ticks-2025-10,16007494520,8075842,sha256:04016497ced981ee31b27324fd7893b9131862fd8e11fea16a44f955275c0a12,2027-03-06T20:12:17Z
mt5-raw-ticks-2025-11,16007233053,6897328,sha256:0e3a6d4e076ccc5fd44f07deaff6ce13fbebc5a596d289afe9b1219226731c41,2027-03-06T20:12:17Z
mt5-raw-ticks-2025-12,16007419779,9579426,sha256:21b9b56e4c376808f46211115d5fbfd28ea12e16533ce0bb6c0f518a32d8636d,2027-03-06T20:12:17Z
mt5-raw-ticks-2026-01,16008325289,16879600,sha256:cb3348b77bb2ed363075ff9a23fb5b02fad9dccdda26d1260deb12a601895879,2027-03-06T20:12:17Z
mt5-raw-ticks-2026-02,16007728479,16003650,sha256:76edeeee1876c80a728a0af02fe827ade721379fc285c780a20c0f9a47396099,2027-03-06T20:12:17Z
mt5-raw-ticks-2026-03,16007673737,25120156,sha256:24aa76e5a98e2ab9460c4421fdb90b7699b6208b8dc5a4acca9bea3e9de8ebad,2027-03-06T20:12:17Z
mt5-raw-ticks-2026-04,16008195985,14439839,sha256:e183788e3429da98891ff14a2a84b0b7c498e45630a18f78f7e35a50b5f89f1b,2027-03-06T20:12:17Z
mt5-raw-ticks-2026-05,16008240446,11465509,sha256:fa79fdfa81f772fde1155bd5ebac26a0a059c63a38b81c7597aac5f9594ef11c,2027-03-06T20:12:17Z
mt5-raw-ticks-2026-06,16007723671,28085098,sha256:91655dc1b310bd79f14f38f538bf3c8bf321913f2926f7c9ed14076a3d06cca7,2027-03-06T20:12:17Z
mt5-raw-ticks-2026-07,16007253550,39384837,sha256:e3c8b0c71f9eb383149386e7dfe772328d011c9d82132f5b9dfed3d2d7a1f5ae,2027-03-06T20:12:17Z
mt5-raw-ticks-2026-08,16007633276,27215021,sha256:b92b3a2b7ab71d49a7c21ae5d7dd5ed2f065a7e79583255636ba205c7aee040b,2027-03-06T20:12:17Z
mt5-raw-ticks-2026-09,16007633388,29740750,sha256:6786c9ba54413278d389868b174db8bd7d3be951ae1ee927217f77e64d8be8c7,2027-03-06T20:12:17Z
mt5-raw-ticks-2026-10,16007628409,35670931,sha256:693b25917cb9a27f95b44ebb1f4b5cba7871f2148c53e0c4221da6d168a78153,2027-03-06T20:12:17Z

