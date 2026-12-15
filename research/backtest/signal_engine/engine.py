"""Pure signal-only replay of the pinned ALGIN M15 strategy.

Reference: main.py's data/indicator/directional portion, no broker/session/news/order
gates. Fast: exact rolling NumPy features plus bounded pivot lookup; use untouched
Strategy.evaluate_signal for every candidate passing the cheap gates.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from datetime import timedelta
import math
import numpy as np
import config
from data.candle_validation import validate_candles, CandleDataError
from strategy.strategy import Strategy
from strategy.breakout_retest import BreakoutRetest
from utils.time_tools import parse_utc

PIN="7cff8f064e6be755baa5b176106f536412ac1805"
PAIRS=("EUR_USD","GBP_USD","USD_JPY","AUD_USD","USD_CAD","NZD_USD","EUR_JPY","GBP_JPY")
WINDOW=200
MINIMUM=50
BAR=timedelta(minutes=15)
DIRECTIONS=("LONG","SHORT")

@dataclass(frozen=True)
class DirectionTrace:
    direction: str
    decision: str
    reason_code: str
    metrics: dict | None = None
    score: float | None = None
    grade: str | None = None
    signal: dict | None = None

@dataclass(frozen=True)
class BarTrace:
    instrument: str
    candle_time: str
    scan_reason: str | None
    indicators: tuple[float,float,float] | None
    directions: tuple[DirectionTrace,DirectionTrace]
    selected_direction: str | None

def check_policy():
    if (config.EMA_FAST,config.EMA_SLOW,config.ATR_PERIOD,
        config.MAX_RETEST_BARS,config.SIGNAL_CANDLE_MAX_AGE_MINUTES)!=(20,50,14,4,45):
        raise ValueError("BASELINE_CONFIG_DRIFT")
    if config.ORDER_WRITES_ENABLED:
        raise ValueError("OPERATIONAL_WRITES_ENABLED")

def rejected(direction,reason):
    return DirectionTrace(direction,"REJECTED",reason)

def evaluate(s,pair,window,ind,now,direction):
    signal=s.evaluate_signal(pair,direction,window,*ind,
        min(c["low"] for c in window[:-1][-10:]),
        max(c["high"] for c in window[:-1][-10:]),now)
    if signal is not None:
        payload=asdict(signal)
        payload["timestamp"]=signal.timestamp.isoformat()
        return DirectionTrace(direction,"OBSERVED","OBSERVE_ONLY",
                              dict(signal.metrics),signal.score,signal.grade,payload)
    return DirectionTrace(direction,"REJECTED",s.last_rejection_reason or "UNSPECIFIED",
                          s.last_evaluation_metrics,s.last_evaluation_score,s.last_evaluation_grade)

def select(directions):
    eligible=[d for d in directions if d.signal is not None]
    return max(eligible,key=lambda d:d.score).direction if eligible else None

class BaseEngine:
    def __init__(self,pair,candles):
        check_policy()
        if pair not in PAIRS:
            raise ValueError("PAIR_NOT_IN_RESEARCH_SCOPE")
        # No arbitrary malformed data in optimized path: validate every row
        # before deriving any features. Recent-gap gate is evaluated per bar.
        self.rows=validate_candles(candles)
        self.times=[parse_utc(c["time"]) for c in self.rows]
        self.pair=pair
        self.strategy=Strategy()

    def window(self,i):
        if type(i) is not int or not 0<=i<len(self.rows):
            raise IndexError("BAR_INDEX_OUT_OF_RANGE")
        return self.rows[max(0,i-WINDOW+1):i+1]

    def skip(self,i,reason):
        return BarTrace(self.pair,self.rows[i]["time"],reason,None,
                        tuple(DirectionTrace(d,"NOT_EVALUATED",reason) for d in DIRECTIONS),None)

    def finish(self,i,ind,directions):
        return BarTrace(self.pair,self.rows[i]["time"],None,ind,
                        tuple(directions),select(directions))

class ReferenceEngine(BaseEngine):
    def at(self,i):
        window=self.window(i)
        if len(window)<MINIMUM:
            return self.skip(i,"M15_MISSING")
        now=self.times[i]+BAR
        try:
            clean=validate_candles(window,now=now,min_count=MINIMUM,
                max_age_minutes=config.SIGNAL_CANDLE_MAX_AGE_MINUTES)
        except (CandleDataError,ValueError):
            return self.skip(i,"M15_INVALID")
        closes=[c["close"] for c in clean]
        s=self.strategy
        ind=(s.ema_engine.ema(closes,config.EMA_FAST),
             s.ema_engine.ema(closes,config.EMA_SLOW),
             s.atr_engine.atr(clean,config.ATR_PERIOD))
        if not ind[2] or ind[2]<=0:
            return self.skip(i,"INDICATORS_UNAVAILABLE")
        return self.finish(i,ind,[evaluate(s,self.pair,clean,ind,now,d) for d in DIRECTIONS])

def rolling_ema(closes,period):
    """Restart EMA at first value of every trailing 200-bar window.

    Vectorize across independent windows, iterate offsets in source order.
    No closed-form approximation, cumulative long-history EMA or FMA.
    """
    n=len(closes)
    out=np.empty(n,dtype=np.float64)
    k=2/(period+1)
    # Growing prefix exactly as source; shorter-than-period returns last.
    value=float(closes[0])
    for i in range(min(WINDOW-1,n)):
        if i:
            value=float(closes[i])*k+value*(1-k)
        out[i]=float(closes[i]) if i+1<period else value
    if n>=WINDOW:
        count=n-WINDOW+1
        values=closes[:count].copy()
        for offset in range(1,WINDOW):
            values=closes[offset:offset+count]*k+values*(1-k)
        out[WINDOW-1:]=values
    return out

def rolling_atr(high,low,close,period=14):
    """Compute source true ranges, then sum the last 14 in source order."""
    n=len(close)
    out=np.zeros(n,dtype=np.float64)
    if n>period:
        tr=np.maximum(np.maximum(high[1:]-low[1:],np.abs(high[1:]-close[:-1])),
                      np.abs(low[1:]-close[:-1]))
        count=n-period
        sums=np.zeros(count,dtype=np.float64)
        for offset in range(period):
            sums=sums+tr[offset:offset+count]
        out[period:]=sums/period
    return out

class CachedBreakout(BreakoutRetest):
    """Only latest strict pivot is needed by unchanged confirm().

    Pivot center must be at least two rows after the window start, and its
    second right-hand row must be strictly before the breakout candle.
    """
    def __init__(self,rows,hi,lo):
        super().__init__()
        self.rows=rows
        self.start=None
        self.end=None
        def indices(a,d):
            if len(a)<5:
                return np.empty(0,dtype=np.int64)
            center=a[2:-2]
            compare=np.greater if d=="LONG" else np.less
            flag=np.ones(len(center),dtype=bool)
            for neighbor in (a[:-4],a[1:-3],a[3:-1],a[4:]):
                flag &= compare(center,neighbor)
            return np.flatnonzero(flag)+2
        self.indices={"LONG":indices(hi,"LONG"),"SHORT":indices(lo,"SHORT")}
        
    def set_window(self,start,end):
        self.start,self.end=start,end

    def _pivots(self,prior,direction):
        if self.start is None or len(prior)<5 or len(prior)>self.end-self.start:
            raise ValueError("PIVOT_WINDOW_NOT_BOUND")
        # Confirm that the prior slice belongs to the current causal window.
        if prior[0] is not self.rows[self.start] or prior[-1] is not self.rows[self.start+len(prior)-1]:
            raise ValueError("PIVOT_WINDOW_IDENTITY_MISMATCH")
        indices=self.indices[direction]
        last_eligible=self.start+len(prior)-3
        k=int(np.searchsorted(indices,last_eligible,side="right"))-1
        if k<0 or int(indices[k])<self.start+2:
            return []
        j=int(indices[k])
        return [(j-self.start,self.rows[j]["high" if direction=="LONG" else "low"])]

class FastEngine(BaseEngine):
    def __init__(self,pair,candles):
        super().__init__(pair,candles)
        close=np.array([c["close"] for c in self.rows],dtype=np.float64)
        hi=np.array([c["high"] for c in self.rows],dtype=np.float64)
        lo=np.array([c["low"] for c in self.rows],dtype=np.float64)
        self.ema20=rolling_ema(close,20)
        self.ema50=rolling_ema(close,50)
        self.atr=rolling_atr(hi,lo,close,14)
        self.breakout=CachedBreakout(self.rows,hi,lo)
        self.source_full_calls=0

    def directional(self,window,ind,now,d):
        s=self.strategy
        last=window[-1]
        if any(not math.isfinite(v) or v<=0 for v in ind):
            return rejected(d,"INVALID_INDICATORS")
        trend=s.trend_engine.evaluate(last["close"],*ind)
        wanted="UP" if d=="LONG" else "DOWN"
        if trend.direction!=wanted or trend.is_overextended or trend.in_reset_zone:
            return rejected(d,"TREND_OR_RESET")
        if (d=="LONG" and last["close"]<=last["open"]) or (d=="SHORT" and last["close"]>=last["open"]):
            return rejected(d,"CANDLE_DIRECTION")
        candidate=self.breakout.confirm(window,d,ind[2])
        if candidate is None or candidate.state!="CONFIRMED":
            return rejected(d,"BREAKOUT_RETEST_MISSING")
        # Do not replace BOS checks, retest, patterns, score, grade or setup
        # identity; run original source with identical validated history.
        self.source_full_calls+=1
        return evaluate(s,self.pair,window,ind,now,d)

    def at(self,i):
        window=self.window(i)
        if len(window)<MINIMUM:
            return self.skip(i,"M15_MISSING")
        # Strict order + UTC grid were checked globally. Endpoint difference
        # exactly 9 intervals iff all 9 intervals in the last ten bars exist.
        if self.times[i]-self.times[i-9]!=9*BAR:
            return self.skip(i,"M15_INVALID")
        ind=tuple(float(a[i]) for a in (self.ema20,self.ema50,self.atr))
        if not ind[2] or ind[2]<=0:
            return self.skip(i,"INDICATORS_UNAVAILABLE")
        self.breakout.set_window(max(0,i-WINDOW+1),i+1)
        return self.finish(i,ind,[self.directional(window,ind,self.times[i]+BAR,d) for d in DIRECTIONS])
