"""Point-in-time modeled EUR/USD account marks, not broker margin evidence."""
from dataclasses import dataclass, field
from decimal import Decimal
from analytics.conservative_backtest import dec
from analytics.historical_calendar import utc

@dataclass
class PositionMarks:
    starting_balance: Decimal
    margin_rate: Decimal
    marks: list = field(default_factory=list, init=False)

    def __post_init__(self):
        self.starting_balance = dec(self.starting_balance, "balance")
        self.margin_rate = dec(self.margin_rate, "margin rate")
        if self.starting_balance <= 0 or not 0 < self.margin_rate <= 1:
            raise ValueError("Invalid modeled account inputs")

    def record(self, mark):
        t = utc(mark["time"])
        if self.marks and t <= self.marks[-1]["time"]:
            raise ValueError("Nonchronological account marks")
        units, ask, realized, unrealized, fees, financing = [
            dec(mark[k], k) for k in ("remaining_units", "ask", "realized_gross",
                                    "unrealized", "fees", "financing")]
        if units < 0 or ask <= 0 or min(fees, financing) < 0:
            raise ValueError("Invalid account mark")
        balance = self.starting_balance + realized - fees - financing
        nav = balance + unrealized
        margin = units * ask * self.margin_rate
        peak = max(self.starting_balance, self.marks[-1]["peak_nav"] if self.marks else self.starting_balance, nav)
        self.marks.append(dict(time=t, balance=balance, nav=nav, margin_used=margin,
            margin_available=max(Decimal("0"), nav-margin), peak_nav=peak,
            drawdown_pct=(peak-nav)/peak*100, margin_deficit=nav<margin,
            research_only=True, broker_verified=False))
