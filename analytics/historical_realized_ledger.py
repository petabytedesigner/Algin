"""Realized-only research accounting; not an account NAV or margin engine."""
from dataclasses import dataclass, field
from decimal import Decimal
from analytics.conservative_backtest import dec
from analytics.historical_calendar import utc
from risk.trade_plan import advance_loss_streak

@dataclass
class RealizedLedger:
    balance: Decimal
    consecutive_losses: int = field(default=0,init=False)
    last_close: object = field(default=None,init=False)
    blocked: bool = field(default=False,init=False)
    seen: set = field(default_factory=set,init=False)
    def __post_init__(self):
        self.balance=dec(self.balance,"starting balance")
        if self.balance<=0:
            raise ValueError("Invalid starting capital")
    def consume(self, trade_id, result):
        if self.blocked:
            raise ValueError("Ledger blocked by unresolved prior position")
        if not isinstance(trade_id,str) or not trade_id or trade_id in self.seen:
            raise ValueError("Invalid or duplicate trade id")
        if result.get("research_only") is not True or result.get("broker_verified") is not False:
            raise ValueError("Research result required")
        status=result["status"]
        if status.startswith("NO_ENTRY"):
            self.seen.add(trade_id)
            return
        if status!="RESOLVED_MODELED_EXECUTION":
            self.blocked=True
            self.seen.add(trade_id)
            return
        trace=result["trace"]
        if trace[0]["event"]!="ENTRY" or trace[-1]["event"] not in ("SL","TP"):
            raise ValueError("Incomplete execution trace")
        entry,close=utc(trace[0]["time"]),utc(trace[-1]["time"])
        if close<entry or (self.last_close is not None and entry<=self.last_close):
            raise ValueError("Overlapping or out-of-order trade")
        gross,fees,debit,net=[dec(result[k],k) for k in ("gross_usd","commission_usd","financing_usd","modeled_net_usd")]
        if min(fees,debit)<0 or gross-fees-debit!=net:
            raise ValueError("Accounting mismatch")
        self.balance+=net
        self.consecutive_losses=advance_loss_streak(self.consecutive_losses,net)
        self.last_close=close
        self.seen.add(trade_id)
        if self.balance<=0:
            self.blocked=True
