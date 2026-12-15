"""Deterministic append-only research journal; prices stay in runner-private output."""
import hashlib,json
from dataclasses import is_dataclass,asdict
from datetime import datetime
from decimal import Decimal
from ..data_pipeline.fx_conversion import utc
from ..data_pipeline.oanda_mba import IngestError

ZERO_HASH="0"*64

def serial(x):
    if isinstance(x,Decimal):
        return str(x)
    if isinstance(x,datetime):
        utc(x)
        return x.isoformat()
    if is_dataclass(x):
        return asdict(x)
    raise TypeError("Unsupported ledger value")

def canon(obj):
    return json.dumps(obj,default=serial,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")

class Ledger:
    def __init__(self,*,retain=True,sink=None):
        self.retain=retain;self.sink=sink;self.records=[];self.head=ZERO_HASH
        self.count=0;self.last_time=None
    def append(self,t,phase,kind,data):
        utc(t)
        if self.last_time is not None and t<self.last_time:
            raise IngestError("PORTFOLIO_LEDGER_TIME_ORDER")
        row={"sequence":self.count,"event_time":t.isoformat(),"phase":phase,"kind":kind,"data":data,"previous":self.head}
        # Convert to immutable wire-equivalent JSON before hashing; no later
        # mutation of original dictionaries can change stored evidence.
        row=json.loads(canon(row))
        digest=hashlib.sha256(canon(row)).hexdigest()
        row["sha256"]=digest
        if self.sink is not None:self.sink(canon(row)+b"\n")
        if self.retain:self.records.append(row)
        self.count+=1;self.head=digest;self.last_time=t
        return digest

def verify(records):
    from utils.time_tools import parse_utc
    previous=ZERO_HASH;last=None
    for n,row in enumerate(records):
        clean={k:v for k,v in row.items() if k!="sha256"}
        t=parse_utc(clean["event_time"])
        if (clean["sequence"]!=n or clean["previous"]!=previous or
            (last is not None and t<last) or hashlib.sha256(canon(clean)).hexdigest()!=row["sha256"]):
            raise IngestError("PORTFOLIO_LEDGER_HASH_MISMATCH")
        previous=row["sha256"];last=t
    return previous
