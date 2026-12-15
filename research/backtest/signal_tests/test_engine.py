from datetime import datetime,timedelta,timezone
from dataclasses import asdict
import copy
import numpy as np
import pytest
from data.candle_validation import CandleDataError
from strategy.ema_engine import EMAEngine
from strategy.atr_engine import ATREngine
from strategy.breakout_retest import BreakoutRetest
from research.backtest.signal_engine.engine import (ReferenceEngine,FastEngine,
    CachedBreakout,rolling_ema,rolling_atr,evaluate,select,WINDOW,BAR)
from utils.time_tools import iso_utc,parse_utc

def random_candles(n,seed=17):
    rng=np.random.default_rng(seed)
    t=datetime(2019,1,2,tzinfo=timezone.utc)
    p=1.10
    out=[]
    for i in range(n):
        if i in (90,223):
            t+=5*BAR
        close=float(p+rng.normal(0,.00035))
        out.append({"time":iso_utc(t),"complete":True,"open":p,"close":close,
            "high":max(p,close)+float(rng.uniform(.00001,.0003)),
            "low":min(p,close)-float(rng.uniform(.00001,.0003))})
        p=close;t+=BAR
    return out

def test_rolling_indicators_match_float_exactly():
    rows=random_candles(450)
    close,hi,lo=(np.array([c[k] for c in rows]) for k in ("close","high","low"))
    f,s,a=rolling_ema(close,20),rolling_ema(close,50),rolling_atr(hi,lo,close)
    for i in range(len(rows)):
        hist=rows[max(0,i-WINDOW+1):i+1]
        prices=[c["close"] for c in hist]
        assert f[i]==EMAEngine().ema(prices,20)
        assert s[i]==EMAEngine().ema(prices,50)
        assert a[i]==ATREngine().atr(hist,14)

def test_exact_trace_prefix_and_gap():
    rows=random_candles(420)
    ref=ReferenceEngine("EUR_USD",rows);fast=FastEngine("EUR_USD",rows)
    prefix=FastEngine("EUR_USD",rows[:280])
    fresh=FastEngine("EUR_USD",rows)
    count=0
    for i in range(len(rows)):
        a,b=ref.at(i),fast.at(i)
        assert a==b==fresh.at(i)
        if i<280:
            assert b==prefix.at(i)
        count+=a.scan_reason=="M15_INVALID"
    assert count==18
    assert fast.at(49).scan_reason is None

def test_invalid_global_input_and_flat_atr():
    rows=random_candles(55)
    for invalid in (rows[::-1],rows[:1]+rows,rows[:-1]+[{**rows[-1],"complete":False}],
                    rows[:-1]+[{**rows[-1],"high":0}]):
        for engine in (ReferenceEngine,FastEngine):
            with pytest.raises(CandleDataError):engine("EUR_USD",invalid)
    flat=[{**r,"open":1.1,"close":1.1,"high":1.1,"low":1.1} for r in rows]
    assert FastEngine("EUR_USD",flat).at(54)==ReferenceEngine("EUR_USD",flat).at(54)
    assert FastEngine("EUR_USD",flat).at(54).scan_reason=="INDICATORS_UNAVAILABLE"

def test_cached_latest_pivot_matches_source_at_sliding_boundaries():
    rows=random_candles(340)
    hi,lo=(np.array([c[k] for c in rows]) for k in ("high","low"))
    cached=CachedBreakout(rows,hi,lo)
    for end in (30,49,199,200,203,239,339):
        start=max(0,end-WINDOW+1);window=rows[start:end+1]
        cached.set_window(start,end+1)
        for k in range(5,len(window)):
            for direction in ("LONG","SHORT"):
                assert cached._pivots(window[:k],direction)==BreakoutRetest._pivots(window[:k],direction)[-1:]

def positive_fixture(direction):
    t=datetime(2019,1,2,tzinfo=timezone.utc)
    rows=[{"time":iso_utc(t+i*BAR),"complete":True,"open":1.1000,"high":1.1010,
           "low":1.0990,"close":1.1001} for i in range(60)]
    rows[30]["high"]=1.1016;rows[47]["high"]=1.1020
    rows[55].update(open=1.1000,low=1.0998,high=1.1006,close=1.1004)
    rows[56].update(open=1.1003,low=1.1002,high=1.1010,close=1.1008)
    rows[57].update(open=1.1008,low=1.1007,high=1.1028,close=1.1026)
    rows[58].update(open=1.1024,low=1.10225,high=1.1026,close=1.1023)
    rows[59].update(open=1.10225,low=1.10212,high=1.10280,close=1.10275)
    if direction=="SHORT":
        for r in rows:
            r["high"],r["low"]=2.2-r["low"],2.2-r["high"]
            r["open"],r["close"]=2.2-r["open"],2.2-r["close"]
    return rows

@pytest.mark.parametrize("direction,ind",[("LONG",(1.1020,1.1008,.001)),("SHORT",(1.0980,1.0992,.001))])
def test_positive_candidate_and_setup_identity(direction,ind):
    # Explicit fixture indicator inputs test full retained strategy path,
    # rolling indicator math is independently checked above.
    rows=positive_fixture(direction)
    fast=FastEngine("EUR_USD",rows);ref=ReferenceEngine("EUR_USD",rows)
    now=parse_utc(rows[-1]["time"])+BAR
    fast.breakout.set_window(0,60)
    a=evaluate(ref.strategy,"EUR_USD",ref.rows,ind,now,direction)
    b=fast.directional(fast.rows,ind,now,direction)
    assert a==b
    assert b.signal is not None and b.grade in ("A","B")
    assert b.signal["setup_id"].startswith("algin-setup-")
    assert fast.source_full_calls==1
    # Changing window numbering without changing breakout time keeps ID.
    shifted=evaluate(ref.strategy,"EUR_USD",ref.rows[5:],ind,now,direction)
    assert shifted.signal is not None and shifted.signal["setup_id"]==b.signal["setup_id"]
