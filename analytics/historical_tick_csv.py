"""Import already normalized, explicitly UTC EUR/USD tick CSV, never candles."""
import csv
from datetime import datetime, timezone, timedelta
from analytics.historical_quote_execution import Quote
from analytics.conservative_backtest import dec

def read_ticks(file):
    """Stream exact timestamps; identical repeats collapse, conflicting ties fail.
    Input clock must have been independently validated by the dataset provider.
    """
    reader = csv.DictReader(file)
    if reader.fieldnames != ["time_utc","bid","ask"]:
        raise ValueError("Expected normalized tick CSV: time_utc,bid,ask")
    previous = None
    for row in reader:
        if None in row or any(v is None for v in row.values()):
            raise ValueError("Malformed tick row")
        raw = row["time_utc"]
        t = datetime.fromisoformat(raw.replace("Z","+00:00"))
        if t.tzinfo is None or t.utcoffset() != timedelta(0):
            raise ValueError("Explicit UTC timestamp required")
        t = t.astimezone(timezone.utc)
        bid, ask = dec(row["bid"],"bid"), dec(row["ask"],"ask")
        if bid <= 0 or ask <= bid:
            raise ValueError("Invalid executable quote")
        q = Quote(t,bid,ask)
        if previous is not None:
            if t < previous.time:
                raise ValueError("Out-of-order tick")
            if t == previous.time:
                if q == previous:
                    continue
                raise ValueError("Conflicting timestamp: event ordering unsupported")
        previous = q
        yield q
