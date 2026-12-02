# Category 30 — Pre-backtest 01: Historical evidence backup

Date: 2026-12-02. Research only. The frozen price window is 2023-01-03T00:00:00Z to 2026-10-31T00:00:00Z exclusive. No November data added. No changes to prices, calendar, strategy, configuration or live gates.

## Backup verification

- Private delivery filename: ALGIN_Historiku_Backup_2026-12-02.zip
- Size: 12,190,169 bytes
- Archive SHA-256: `4266cbdea004d7dcf47a002336c1ac79c614e60cebfb73a2b1234dea791c781f`
- Embedded manifest SHA-256: `8e1e89cd76db047036b4dc07b627d36d97a7d5faf04c06eaa5ea7429a5915fff`
- 35 GitHub Actions artifact ZIPs checked byte-for-byte against API digests; 454 inner files checked and restored offline.
- OANDA 95,320 complete M15 MBA candles; payload SHA-256 `b48e0f98a2fe948d83afd1d384ae8b23e28b04c1275425c06b543cf75dce5466`.
- MT5 26,518 unique original rows (14,182 USD and 12,336 EUR), 16 quarter packages, 46 months; raw SHA-256 `a9b48206cad34e049822dcb7ebdb36b390d8332eb1f2a90c8c9defc90968e8e9`.
- Derived reference ledger SHA-256 `bb346cebbebf3c3ec1cf9cc593a6a0af7999f3e1a4f19f8c468c73b8a1f41178`; original fields matched for all 26,518 IDs.
- 46 monthly diagnostic reports and 16 candidates, not trades.
- Offline tests: clean verify and restore passed; changed manifest, changed artifact, missing artifact, existing restore destination all rejected. A clean retry passed. Tests executed locally; no claim of new GitHub Actions execution.

## Recovery

Keep the ZIP and checksum in a user-approved private long-term location, preferably with a second independent private copy. Extract only verify_restore.py, then run python verify_restore.py ALGIN_Historiku_Backup_2026-12-02.zip. Restore with --restore ALGIN_Restore (destination must not exist). Check the external ZIP digest against this attestation first, then verify the inner manifest and original artifact hashes.

## Status

BACKUP_CREATED_AND_OFFLINE_RESTORE_VERIFIED. Long-term storage is NOT attested until the owner saves the archive to an approved durable private destination and verifies the stored copy. The public repository contains metadata only, not redistributed broker/calendar data. Earliest observed evidence expiry: 2026-12-30. Existing Actions artifacts remain available according to their retention settings; no deletion or replacement was performed. No permission to enable the news filter, run the backtest, or trade. P0-03 acceptance remains NO-GO.
