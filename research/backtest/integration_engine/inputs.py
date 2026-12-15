"""Mount the pinned private OANDA archive; exact native MBA row binding."""
from dataclasses import dataclass
from datetime import datetime,timezone
from bisect import bisect_left
from pathlib import Path
from ..data_pipeline.bulk import scope,validate_gran
from ..data_pipeline.full_audit import DATA_COMMIT,GapLedger,verify_provenance
from ..data_pipeline.full_gap_probe import check_repo
from ..data_pipeline.diagnose_pilot import require,read_json
from ..data_pipeline.oanda_mba import INSTRUMENTS,iso,IngestError
from ..execution_engine.models import BAR,Bar,grid
from ..signal_engine.engine import WINDOW
from ..portfolio_engine.ledger import canon
import hashlib

PILOT_START=datetime(2019,1,1,tzinfo=timezone.utc)
PILOT_END=datetime(2020,1,1,tzinfo=timezone.utc)
PILOT_CUT=datetime(2019,7,1,tzinfo=timezone.utc)
FIELDS=("open","high","low","close")

def mid(row):
    # Use the stored broker MID, never an average of independently observed extrema.
    return {"time":iso(row["time"]),"complete":row["complete"],
            **{f:row["mid_"+f] for f in FIELDS}}

@dataclass
class Series:
    pair:str
    warmup:list
    rows:list
    def __post_init__(self):
        require(self.pair in INSTRUMENTS,"INTEGRATION_PAIR")
        require(len(self.warmup)<WINDOW,"INTEGRATION_WARMUP_COUNT")
        all_rows=self.warmup+self.rows
        previous=None
        for row in all_rows:
            require(row["instrument"]==self.pair and row["granularity"]=="M15" and row["complete"] is True,
                    "INTEGRATION_NATIVE_MBA_SCOPE")
            grid(row["time"])
            require(previous is None or row["time"]>previous,"INTEGRATION_ROW_ORDER")
            previous=row["time"]
            v=[row["mid_"+f] for f in FIELDS]
            require(all(x.is_finite() and x>0 for x in v) and v[2]<=min(v[0],v[3])<=max(v[0],v[3])<=v[1],
                    "INTEGRATION_MID_INVALID")
        self.times=[r["time"] for r in self.rows]
        self.bars=[Bar.from_row(r) for r in self.rows]
        self.index={b.time:j for j,b in enumerate(self.bars)}
    def raw(self,t):
        j=self.index.get(t)
        return None if j is None else self.rows[j]
    def bar(self,t):
        j=self.index.get(t)
        return None if j is None else self.bars[j]
    def prefix(self,end):
        return Series(self.pair,list(self.warmup),self.rows[:bisect_left(self.times,end)])

@dataclass
class Dataset:
    start:datetime
    end:datetime
    series:dict
    signatures:dict
    provenance:str
    def __post_init__(self):
        grid(self.start);grid(self.end)
        require(self.start<self.end and set(self.series)==set(INSTRUMENTS),"INTEGRATION_DATA_SCOPE")
        for pair,s in self.series.items():
            require(pair==s.pair and all(r["time"]<self.start for r in s.warmup) and
                    all(self.start<=r["time"]<self.end for r in s.rows),"INTEGRATION_TIME_SCOPE")
    def at(self,t):
        return {k:b for k,s in sorted(self.series.items()) if (b:=s.bar(t)) is not None}
    def quotes(self,t,phase):
        require(phase in ("OPEN","CLOSE"),"INTEGRATION_QUOTE_PHASE")
        bars=self.at(t if phase=="OPEN" else t-BAR)
        return {k:(b.opening() if phase=="OPEN" else b.closing()) for k,b in bars.items()}
    def prefix(self,end):
        require(self.start<end<=self.end,"INTEGRATION_PREFIX_SCOPE")
        return Dataset(self.start,end,{k:s.prefix(end) for k,s in self.series.items()},self.signatures,self.provenance)
    def coverage(self):
        result={}
        for k,s in sorted(self.series.items()):
            g=GapLedger(self.start,self.end,"M15")
            for t in s.times:g.add(t)
            result[k]={**g.finish(),"warmup_rows":len(s.warmup)}
        return result

def load_pilot(repo):
    """No arbitrary year or split parameter: only 2018 warmup + 2019 pilot."""
    repo=Path(repo);check_repo(repo);series={};signatures={}
    for pair in INSTRUMENTS:
        blocks=[]
        for year in (2018,2019):
            root=repo/"snapshots"/"v1"/pair/str(year)
            m=read_json(root/"manifest.json")
            require(all(m.get(k)==v for k,v in scope(pair,year).items()),"INTEGRATION_MANIFEST_SCOPE")
            verify_provenance(m["provenance"],pair,year)
            rows,stats=validate_gran(root,pair,year,"M15")
            require(stats==m["granularities"]["M15"] and rows,"INTEGRATION_MANIFEST_M15")
            signatures[f"{pair}:{year}"]={k:stats[k] for k in ("rows","sha256","logical_sha256","receipt_sha256")}
            blocks.append(rows)
        require(len(blocks[0])>=WINDOW-1,"INTEGRATION_WARMUP_INSUFFICIENT")
        s=Series(pair,blocks[0][-(WINDOW-1):],blocks[1])
        require(len(s.rows)==signatures[f"{pair}:2019"]["rows"],"INTEGRATION_ROW_COUNT")
        series[pair]=s
    return Dataset(PILOT_START,PILOT_END,series,signatures,DATA_COMMIT)
