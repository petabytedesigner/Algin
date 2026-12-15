"""Causal adapter from D MID trace to the DH global grid."""
from collections import Counter
import hashlib
from ..signal_engine.engine import FastEngine,ReferenceEngine
from ..execution_engine.models import BAR
from ..portfolio_engine.rules import Candidate
from ..portfolio_engine.ledger import canon
from ..statistics_engine.funnel import SignalFunnel
from ..data_pipeline.diagnose_pilot import require
from .inputs import mid

class Router:
    def __init__(self,dataset,*,cut=None,reference=False):
        self.data=dataset;self.cut=cut or dataset.end
        self.next=dataset.start;self.terminal=False;self.engines={}
        self.funnel=SignalFunnel();self.hash=hashlib.sha256();self.prefix=hashlib.sha256()
        self.candidates=[];self.emitted=0;self.terminal_candidates=0;self.excluded_grades=Counter()
        self.volatility=Counter();self.regimes={};self.reference=reference
        for pair,s in sorted(dataset.series.items()):
            if s.rows:
                cls=ReferenceEngine if reference else FastEngine
                self.engines[pair]=cls(pair,[mid(r) for r in s.warmup+s.rows])
    def __call__(self,t,prior):
        return self.observe(t,prior)
    def observe(self,t,prior,*,terminal=False):
        require(not self.terminal and t==self.next and self.data.start<=t<=self.data.end and
                terminal==(t==self.data.end),"INTEGRATION_SIGNAL_GRID")
        actual={} if t==self.data.start else self.data.at(t-BAR)
        require(prior==actual,"INTEGRATION_SIGNAL_PRIOR_MBA_BINDING")
        out=[]
        for pair,b in sorted(prior.items()):
            s=self.data.series[pair];j=s.index[b.time];i=j+len(s.warmup);e=self.engines[pair]
            require(e.times[i]==b.time and b.time+BAR==t,"INTEGRATION_SIGNAL_CLOSE_BINDING")
            trace=e.at(i);self.funnel.record(trace)
            data=canon(trace)+b"\n";self.hash.update(data)
            if t<=self.cut:self.prefix.update(data)
            # Measure only, no blocking and no attribution to news.
            rows=s.warmup+s.rows if self.reference else None
            atr=None
            if i>0 and e.times[i-1]+BAR==e.times[i]:
                if not self.reference:atr=e.atr[i-1]
                else:
                    prev=e.at(i-1);atr=None if prev.indicators is None else prev.indicators[2]
            if atr is None or atr<=0:bucket="UNKNOWN"
            else:
                r=s.rows[j];ratio=float(r["mid_high"]-r["mid_low"])/float(atr)
                bucket="LT_2" if ratio<2 else "2_TO_2_5" if ratio<2.5 else "2_5_TO_3" if ratio<3 else "GE_3"
            self.volatility[(pair,bucket)]+=1
            if trace.selected_direction is None:continue
            d=next(x for x in trace.directions if x.direction==trace.selected_direction)
            if d.grade not in ("A","B"):
                self.excluded_grades[d.grade]+=1;continue
            c=Candidate.from_trace(trace)
            self.candidates.append(c)
            self.regimes[(pair,c.intent.setup_id,c.intent.candle_time)]=bucket
            if terminal:self.terminal_candidates+=1
            else:out.append(c);self.emitted+=1
        self.next=t+BAR;self.terminal=terminal
        return tuple(out)
    def finish(self):
        require(self.next==self.data.end and not self.terminal,"INTEGRATION_ROUTER_NOT_AT_HORIZON")
        self.observe(self.data.end,self.data.at(self.data.end-BAR),terminal=True)
        report=self.funnel.report()
        require(sum(x["bars"] for x in report["pair_year"].values())==
                sum(len(s.rows) for s in self.data.series.values()),"INTEGRATION_SIGNAL_COUNT")
        selected=sum(x["selected_signals"] for x in report["pair_year"].values())
        require(selected==self.emitted+self.terminal_candidates+sum(self.excluded_grades.values()),
                "INTEGRATION_SELECTED_COUNT")
        return {"trace_sha256":self.hash.hexdigest(),"prefix_trace_sha256":self.prefix.hexdigest(),
                "funnel":report,"emitted":self.emitted,"terminal_candidates":self.terminal_candidates,
                "excluded_grades":dict(self.excluded_grades),"volatility":{f"{k}:{b}":v for (k,b),v in sorted(self.volatility.items())}}
