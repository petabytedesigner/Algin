# B — migration to ALGIN-only execution (2026-12-14)

Owner correction: Data is strictly data storage. ALGIN remains public and performs all jobs on its isolated research branch. Workflow commit `faabe4bcc1465c4f2fb8546293eff841bdbef162`; [Actions run 49182186270](https://github.com/petabytedesigner/Algin/actions/runs/49182186270), job 151297460095: **42 passed in 0.62s**, request NOT_REQUESTED. Real pilot job 151297595840 SKIPPED. No OANDA calls or new market data in this run.

Data cleanup commit `06603ed8e586b628a36b85112142b430145ff283`, non-forced fast-forward from `3a9672d82b2d26261d9731a0183d562ebb4fcd75`. Current tree is README only; old code/test evidence remains recoverable in history (no dataset existed). Data visibility private, ALGIN public; operational main verified unchanged at `7cff8f064e6be755baa5b176106f536412ac1805`.

Next owner action: add fine-grained `DATA_REPO_TOKEN` to ALGIN only (scope private Data, contents read/write, expiry); confirm OANDA account terms permit private historical archiving. Do not send token via chat. Existing ALGIN OANDA secrets retained, no secret in Data needed. After confirmation add a new fixed pilot request; actual cross-repo clone/push, OANDA history and exact M5→M15 parity **not yet verified**. Full harvest, data certification, H2/H4 alignment, full catalog and cross-run storage remain open. No operational orders.
