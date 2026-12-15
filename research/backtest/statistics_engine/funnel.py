"""Streaming D BarTrace totals, distinct from DH candidate decisions."""
from collections import Counter
from ..signal_engine.engine import BarTrace,DIRECTIONS
from ..data_pipeline.oanda_mba import INSTRUMENTS
from .metrics import fail,stamp

class SignalFunnel:
    def __init__(self):
        self.last={};self.rows={};self.setup_ids=set()
    def record(self,t):
        if not isinstance(t,BarTrace) or t.instrument not in INSTRUMENTS:fail("SIGNAL_TRACE")
        time=stamp(t.candle_time);pair=t.instrument;key=(pair,time.year)
        if pair in self.last and time<=self.last[pair]:fail("SIGNAL_TRACE_ORDER")
        if tuple(d.direction for d in t.directions)!=DIRECTIONS:fail("SIGNAL_TRACE_DIRECTIONS")
        self.last[pair]=time
        row=self.rows.setdefault(key,{"scan":Counter(),"LONG":Counter(),"SHORT":Counter(),
             "evaluated_grade":Counter(),"observed_grade":Counter(),"selected":Counter(),
             "score_bands":Counter(),"duplicate_selected":0})
        row["scan"][t.scan_reason or "DIRECTIONAL_EVALUATION"]+=1
        for d in t.directions:
            row[d.direction][d.reason_code]+=1
            if d.grade is not None:row["evaluated_grade"][d.grade]+=1
            if d.score is not None:
                s=float(d.score)
                if not 0<=s<=100:fail("SCORE_RANGE")
                row["score_bands"][str(min(int(s)//10*10,100))]+=1
            if d.signal is not None:row["observed_grade"][d.grade]+=1
        if t.selected_direction is not None:
            selected=[d for d in t.directions if d.direction==t.selected_direction and d.signal is not None]
            if len(selected)!=1:fail("SIGNAL_SELECTION")
            d=selected[0];setup=d.signal["setup_id"];identity=(pair,setup)
            if not setup:fail("SIGNAL_SETUP")
            row["selected"][d.direction+"_"+d.grade]+=1
            row["duplicate_selected"]+=int(identity in self.setup_ids);self.setup_ids.add(identity)
    def report(self):
        output={}
        for (pair,year),row in sorted(self.rows.items()):
            n=sum(row["scan"].values())
            if n!=sum(row["LONG"].values()) or n!=sum(row["SHORT"].values()):fail("SIGNAL_FUNNEL_RECONCILIATION")
            output[f"{pair}:{year}"]={**{k:dict(v) if isinstance(v,Counter) else v for k,v in row.items()},
                "bars":n,"direction_records":2*n,"selected_signals":sum(row["selected"].values())}
        return {"scope":"D_FIRST_REASON_NOT_ALL_OVERLAPPING_FILTERS","pair_year":output,
            "unique_selected_setups":len(self.setup_ids),"coverage_verified":False}
