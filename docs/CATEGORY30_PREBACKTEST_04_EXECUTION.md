# Quote-event execution research kernel

Independent EUR_USD position, chronological observed bid/ask quote events, entry after explicit latency, gate at execution timestamp, explicit units and nominal risk cap, SL on executable side with adverse slippage, TP at limit, no favorable improvement. Commission charged per side, explicit rollover debit at supplied UTC times; no invented broker rates. Spread and slippage embedded in prices; no double deduction. Missing quote intervals unresolved. Risk budget is nominal, not a maximum loss guarantee.

Not a full portfolio engine: no partial fills, margin, account conversions, session calendar, BE/partial management, historical quote dataset or broker fill certification. The M15 historical candles cannot be presented as quote ticks. Existing OHLC path and production code remain unchanged. Next stage must validate actual price inputs and connect production risk/session rules. No live writes.
