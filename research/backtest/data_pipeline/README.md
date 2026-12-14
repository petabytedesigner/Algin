# B — acquisition via ALGIN; private Data storage

Effective 2026-12-14 (user decision). **All executable code, CI and OANDA secrets remain in ALGIN.** Data is a private dataset/receipt repository only. No OANDA secrets, workflows, source code or reusable actions in Data.

- Source: isolated GET-only OANDA Practice MBA; same code as the tested private pilot adapted to the ALGIN research branch. `main` operational and legacy backtests untouched.
- `universe.json`: 29 proposed research candidates; eight FX M15 are R0. Exact broker names and coverage not yet verified. M1 excluded initially; M5 may build complete M15/M30/H1; H2/H4 pending day alignment verification. No external news/calendar.
- Private pilot: EUR_USD 2019 M15+M5. Compare direct M15 vs aggregation. Missing/partial bars reported; stop-first when order ambiguous. No data certified by parity alone.
- GitHub Actions `algin-backtest-b-private-data.yml`: test on push; real GET only when the owner has explicitly confirmed applicable data-archiving terms and a new fixed request is committed at `research/backtest/requests/pilot-2019.json`. No auto-run on ordinary code commits or workflow reruns. A new deliberately authorized request ID is required after failure.
- Credentials: existing ALGIN `OANDA` and `OANDA_ACCOUNT_ID`; separate `DATA_REPO_TOKEN` fine-grained PAT scoped solely to Data, Contents read/write, expiration and revocation managed by owner. Never paste secrets in chat. No new OANDA credential in Data.
- Public ALGIN runner checks Data repo ID, private visibility and push permission before any OANDA GET and again before publishing. Checkout and raw staging are outside public workspace; no dataset artifact/cache/log output, only aggregate counts. Git push only the five immutable shard files to Data (no force, no blind retry). Raw HTTP pages remain temporary, page receipts private.
- Full history, durable cross-run resume, quota/size/storage planning, catalog and market-specific validation remain open. No live trade or broker order.

Previous CI migration evidence: 32 synthetic tests passed in the prior Data-hosted workflow (now obsolete). Real job was skipped, no real data committed by it. New CI must verify all changes before pilot.
