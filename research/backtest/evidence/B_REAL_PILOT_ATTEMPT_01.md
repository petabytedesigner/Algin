# B — owner-authorized real pilot attempt 01 (2026-12-14)

Owner confirmed private OANDA historical archiving rights and creation of DATA_REPO_TOKEN in ALGIN. Request commit `160081a7e3a9cb453c13d6a71ebb4abdf857049b`. [Actions run 49390674784](https://github.com/petabytedesigner/Algin/actions/runs/49390674784).

- Unit: SUCCESS; request authorized. Real job 152013940632: FAILED at private destination preflight. Nonempty token check passed; the GitHub API GET for `petabytedesigner/Data` returned HTTP 404. Current Data identity confirmed separately via connector; repo remains private.
- OANDA acquisition, private push, parity gate all SKIPPED; no OANDA GET, no new data, no broker writes. Data main unchanged from cleanup commit `06603ed8e586b628a36b85112142b430145ff283`.
- Likely token scope/authorization/secret mismatch; HTTP 404 cannot identify precise root cause. Owner should verify resource owner, Data repository selected, Contents read/write permission, validity and actual secret value. No token printed. No rerun/retry until corrected; issue a new authorized request ID only after owner confirms correction. Do not weaken destination gate or make Data public.
