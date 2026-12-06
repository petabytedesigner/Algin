"""Read-only MT5 terminal export, raw epoch milliseconds retained for clock audit.
Run on a machine with an authenticated MT5 terminal. No order API is called.
"""
import argparse
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

def export(mt5, symbol, start, end, destination):
    if start.tzinfo != timezone.utc or end.tzinfo != timezone.utc or end <= start:
        raise ValueError("Explicit ordered UTC request bounds required")
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError(destination)
    if not mt5.symbol_select(symbol, True):
        raise RuntimeError("Symbol unavailable")
    with destination.open("x", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["time_msc_raw","bid","ask","flags"])
        cursor = start
        while cursor < end:
            stop = min(cursor+timedelta(days=1),end)
            ticks = mt5.copy_ticks_range(symbol,cursor,stop,mt5.COPY_TICKS_INFO)
            if ticks is None:
                raise RuntimeError(f"MT5 request failed at {cursor}: {mt5.last_error()}")
            lo,hi = int(cursor.timestamp()*1000),int(stop.timestamp()*1000)
            count = 0
            for tick in ticks:
                ms = int(tick["time_msc"])
                if lo <= ms < hi:
                    writer.writerow([ms,str(tick["bid"]),str(tick["ask"]),int(tick["flags"])])
                    count += 1
            print(f"{cursor.isoformat()} {stop.isoformat()} rows={count}",flush=True)
            cursor = stop

def main():
    import MetaTrader5 as mt5
    p=argparse.ArgumentParser()
    p.add_argument("--symbol",required=True)
    p.add_argument("--start",required=True)
    p.add_argument("--end",required=True)
    p.add_argument("--output",required=True)
    a=p.parse_args()
    start=datetime.strptime(a.start,"%Y-%m-%d").replace(tzinfo=timezone.utc)
    end=datetime.strptime(a.end,"%Y-%m-%d").replace(tzinfo=timezone.utc)
    if not mt5.initialize():
        raise RuntimeError(f"Terminal initialization failed: {mt5.last_error()}")
    try:
        output=Path(a.output)
        partial=output.with_name(output.name+".partial")
        if output.exists():
            raise FileExistsError(output)
        export(mt5,a.symbol,start,end,partial)
        partial.rename(output)
    finally:
        mt5.shutdown()

if __name__ == "__main__":
    main()
