# B — real private Data pilot attempt 02 (2026-12-14)

Owner corrected Contents permission on DATA_REPO_TOKEN; new authorized request commit `f08b72324fa18a743984cdd98c99fbe3e7d241fc`. [Actions run 49397356555](https://github.com/petabytedesigner/Algin/actions/runs/49397356555), real-pilot job 152037770332.

- Unit 42/42 passed. Data identity/visibility/push authorization/clone preflight SUCCESS. GET-only EUR_USD M15 and M5 2019 SUCCESS. Private immutable snapshot push SUCCESS. Final parity gate FAILED as designed. No broker order, no news, no raw in ALGIN. Current operational main unchanged.
- Verified private repo compare: one new commit relative to `06603ed8e586b628a36b85112142b430145ff283`, precisely five previously absent files: `snapshots/pilot/EUR_USD/2019/{M15.parquet,M5.parquet,M15.receipt.json,M5.receipt.json,comparison.json}`. Read three JSON files in Data; aggregate counts match run log. No independent Parquet re-restoration/rehash yet.

| | M15 direct | M5 direct |
|---|---:|---:|
| Complete rows received | 24838 | 73983 |
| GET pages | 9 | 27 |
| Parquet bytes | 1003559 | 2509795 |
| Nominal week-open missing slots (unclassified) | 219 | 1186 |

M15 SHA-256 `8b36668acbdb61dda7026c47883a071ec40c8c09f602febb1fe5169569997764` matches initial 2019 direct pilot. M5 SHA-256 `702d0b77772ed515c91d858c7d6a4f1c7ad9d203ced2508eb16a50a604192da2`. Both receipts mark ACQUIRED_UNCERTIFIED.
Comparison: 24375 complete M5→M15 groups from 73983 actual M5 rows; 463 partial groups containing 858 source rows. 24375 overlapping direct/derived rows match all fields exactly; zero field mismatches, 463 M15 direct-only rows, zero derived-only. Strict parity NOT_PROVEN due only to incomplete M5 groups. No synthetic fills. Do not assume missing slots indicate data corruption/market holiday without evidence.

Next: independently re-read private Parquet from stored commit, verify hash, investigate partial-group/gap taxonomy and compare OANDA market coverage. Keep direct M15 as baseline; don't silently accept derived incomplete coverage. No full harvest or backtest authorized by this result. Data remains private, ALGIN public, no changes to operational main.
