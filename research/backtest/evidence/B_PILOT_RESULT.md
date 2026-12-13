# B — rezultat i pilotit EUR/USD 2019 (13.12.2026)

**B pilot: ACQUIRED_UNCERTIFIED / REPORT_VERIFIED. Grupi B i plotë mbetet i hapur.** Pilot real GET-only OANDA Practice v20, M15 MBA për [2019-01-01T00:00:00Z, 2020-01-01T00:00:00Z). Zhvillim, jo holdout. Asnjë order, asnjë kërkesë lajmesh, asnjë përdorim MT5. Asnjë code runtime modifikuar.

- [Kodi i ekzekutuar](https://github.com/petabytedesigner/Algin/commit/452bb7a1c0806289d71fb99aabd8d5e26baeb83a); [Actions 49150668445](https://github.com/petabytedesigner/Algin/actions/runs/49150668445): unit 23/23, pilot SUCCESS. 9/9 dritare, 9 GET të suksesshme me 1 attempt secila. Parquet re-read exact table në job-in acquisition. 
- [Artifact 16692130350](https://github.com/petabytedesigner/Algin/actions/runs/49150668445/artifacts/16692130350), vetëm receipt agregat, ZIP 1781 bytes, SHA-256 `585b4a31724ed33192776483b7bc0f7265540782787358b3190fe1dc34c32298`, expires 2027-03-13. [Actions verify 49150839064](https://github.com/petabytedesigner/Algin/actions/runs/49150839064): ZIP digest, receipt, page windows/counts, aggregate/month/year reconciliation SUCCESS. Receipt SHA-256 `a178ca352ba989bfff103c3d0a1ee0341bf6d1c973b60b9aa8bef04e6a4190ac`. Evidence [B_PILOT_RECEIPT.json](B_PILOT_RECEIPT.json) është JSON i sanitizuar i raportuar nga verifikuesi; jo dataset raw.
- Dritarja e vëzhguar 2019-01-01T22:00:00Z..2019-12-31T21:45:00Z. 35,040 slot-e kalendarike gjithsej, 24,838 complete MBA, 10,202 missing (9,983 nominal week closed, 219 nominal week open). Prej 219, 96 slots jashtë kufijve të vëzhguar; 123 brenda. 1 received jashtë nominal week; zero volume rows 0. Nominal week open nuk është provë tradeability/holidays. Logu nuk pretendon asnjë datë feste e verifikuar. Mungesat nuk janë mbushur.
- Parquet ephemeral 1,003,559 bytes, 17 columns, decimals exact, SHA256 `8b36668acbdb61dda7026c47883a071ec40c8c09f602febb1fe5169569997764`, logical SHA256 `967147810e0c96e871a9c83d1f9477f8c54417ad0fa0a3cbf94457f3dda36142`. Verifikimi i dytë verifikon **receipt**, jo raw mba ose Parquet të pavarur, sepse ato nuk u publikuan në repo publik. Raw response hashes në receipt. Shard resume në të njëjtin staging host u testua; cross-run restore dhe viti i parë real 2016 nuk janë testuar.

| Muaji | Qirinj | Mungojnë në javë nominalisht të hapur |
|---|---:|---:|
| 2019-01 | 2120 | 88 |
| 2019-02 | 1919 | 1 |
| 2019-03 | 2020 | 0 |
| 2019-04 | 2112 | 0 |
| 2019-05 | 2195 | 1 |
| 2019-06 | 1932 | 0 |
| 2019-07 | 2207 | 1 |
| 2019-08 | 2100 | 0 |
| 2019-09 | 2028 | 1 |
| 2019-10 | 2195 | 13 |
| 2019-11 | 2002 | 2 |
| 2019-12 | 2008 | 112 |
| **Gjithsej** | **24,838** | **219** |

## Pika e rifillimit
1. Mirato ruajtjen e autorizuar/private dhe kushtet e përdorimit të data OANDA. Raw pilot u la vetëm në runner dhe nuk është dataset i përdorshëm në runs të ardhshme. Receipt është durable në Git; nuk mund të zëvendësojë raw.
2. Hartimi i manifestit të harvest të plotë 8×2016–2026 (ndarje instrument/vit, cutoff real, optional pairs holdout untouched); implemento cross-run retained staging/resume, immutable consolidation një Parquet për çift dhe provenance. Asnjë harvest multipair deri në storage vendim.
3. C: validim i pavarur, 219 missing nominal-open (holidays/normal closure vs gaps) dhe një returned outside nominal schedule. Pa fake fills; pa backtest para validimit. Nuk është certifikuar historiku, nuk është startuar C.
