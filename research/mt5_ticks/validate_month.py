"""Validate raw monthly collection, without claiming UTC or market coverage."""
import csv, hashlib, json, sys
from collections import Counter
from decimal import Decimal
from pathlib import Path
from datetime import datetime, timezone

def validate(directory, month):
    root=Path(directory)
    start=datetime.strptime(month,"%Y-%m").replace(tzinfo=timezone.utc)
    end=start.replace(year=start.year+(start.month==12),month=start.month%12+1)
    lo,hi=int(start.timestamp()*1000),int(end.timestamp()*1000)
    day=86400000
    with (root/"algin_tick_days.csv").open(newline="") as f:
        windows=list(csv.DictReader(f))
    expected={}
    for n,row in enumerate(windows):
        a,b,count=map(int,(row["start_msc"],row["end_msc"],row["rows"]))
        if a!=lo+n*day or b!=a+day or b>hi or count<0: raise ValueError("Invalid daily window")
        expected[a]=count
    if len(expected)!=(hi-lo)//day: raise ValueError("Missing daily window")
    actual=Counter()
    prev=None
    ties=0
    raw=root/"algin_tick_month.csv"
    with raw.open(newline="") as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=["time_msc_raw","bid","ask","flags"]: raise ValueError("Unexpected columns")
        for row in reader:
            t=int(row["time_msc_raw"]); bid,ask=Decimal(row["bid"]),Decimal(row["ask"])
            if not lo<=t<hi or (prev is not None and t<prev) or not bid.is_finite() or not ask.is_finite() or not 0<bid<=ask: raise ValueError("Invalid tick")
            ties+=int(prev==t)
            prev=t
            actual[lo+((t-lo)//day)*day]+=1
    total=sum(actual.values())
    if total<=0 or total!=int((root/"algin_tick_month.complete").read_text()) or any(actual[k]!=v for k,v in expected.items()): raise ValueError("Count mismatch")
    with raw.open("rb") as f: sha=hashlib.file_digest(f,"sha256").hexdigest()
    report=dict(month=month,rows=total,sha256=sha,timestamp_ties=ties,empty_days=[k for k,v in expected.items() if not v],clock_verified=False,coverage_verified=False,research_only=True)
    (root/"report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
if __name__=="__main__": validate(*sys.argv[1:])
