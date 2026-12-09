# Quote-event execution research kernel

Independent EUR_USD position, chronological observed bid/ask quote events, entry after explicit latency, gate at execution timestamp, explicit units and nominal risk cap, SL on executable side with adverse slippage, TP at limit, no favorable improvement. Commission charged per side, explicit rollover debit at supplied UTC times; no invented broker rates. Spread and slippage embedded in prices; no double deduction. Missing quote intervals unresolved. Risk budget is nominal, not a maximum loss guarantee.

Not a full portfolio engine: no partial fills, margin, account conversions, session calendar, BE/partial management, historical quote dataset or broker fill certification. The M15 historical candles cannot be presented as quote ticks. Existing OHLC path and production code remain unchanged. Next stage must validate actual price inputs and connect production risk/session rules. No live writes.

## Production policy bridge

`replay_planned` uses existing MarketSessions and TradePlanner, explicit RiskPolicy, contemporaneous simulated account/exposure/loss snapshot, integer EUR/USD units and USD account. It refuses weekend even when optional intraday sessions are disabled, and checks the calendar at execution time. It reduces planner units for modeled adverse entry/exit slippage and commission, never increases them. Caller must supply snapshot evidence; timestamps alone do not establish historical truth. No portfolio state generation, automatic cost schedule, BE or partial closes yet. Six integration tests exercise the actual planner and session rules. No live mutation.

## Modeled position management

Explicit optional ManagementPolicy reuses TradeRecord.break_even_target and partial_close_units; defaults mirror the production preview contract (1R, half original units). Existing SL/TP has priority. Partial and BE occur once, at a sampled quote, with immediate modeled confirmation (no broker latency/fill evidence). Partial market exit includes adverse slippage; reserve three commissions when partial enabled; rollover debit remains conservative full-position assumption. Break-even is price-level only, not guaranteed net zero. Existing default replay remains unchanged. Portfolio accounting and historic input integration remain open.
