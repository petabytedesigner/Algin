"""H regressions; synthetic only."""
import hashlib,random
import pytest
from collections import Counter
from strategy.breakout_retest import BreakoutRetest
from strategy.retest_engine import RetestEngine
from research.backtest.h_retest_audit import (Audit,DepthAuditEngine,DepthRetestEngine,
    qualifier_reason,explain_breakout,protocol_check,DEPTH)
from research.backtest.signal_tests.test_engine import random_candles,positive_fixture
from research.backtest.signal_engine.engine import FastEngine,ReferenceEngine
from research.backtest.portfolio_engine.ledger import canon

def candle(o,h,l,c):return {"open":o,"high":h,"low":l,"close":c}

@pytest.mark.parametrize("direction,bar",[
    ("LONG",candle(100.8,102.1,100,102)),
    ("SHORT",candle(99.2,100,97.9,98))])
def test_pivot_touch_rejected_at_30_accepted_at_60_both_gates(direction,bar):
    assert qualifier_reason(bar,direction,99,101,.30)=="DEPTH"
    assert qualifier_reason(bar,direction,99,101,DEPTH)=="QUALIFYING"
    assert BreakoutRetest()._qualifying_retest(bar,direction,99,101) is None
    assert BreakoutRetest(max_retest_depth=DEPTH)._qualifying_retest(bar,direction,99,101)==.5
    assert not RetestEngine().check_retest(bar,99,101,direction).is_valid
    assert DepthRetestEngine(DEPTH).check_retest(bar,99,101,direction).quality==.5

def test_original_downstream_gate_copy_at_reference_30():
    rng=random.Random(187)
    for _ in range(1000):
        o,x=[rng.uniform(97,103) for _ in range(2)]
        bar=candle(o,max(o,x)+rng.random(),min(o,x)-rng.random(),x)
        for d in ("LONG","SHORT"):
            assert RetestEngine().check_retest(bar,99,101,d)==DepthRetestEngine(.3).check_retest(bar,99,101,d)
            for n in (.3,.6):
                e=BreakoutRetest(max_retest_depth=n)
                assert (qualifier_reason(bar,d,99,101,n)=="QUALIFYING")==(e._qualifying_retest(bar,d,99,101) is not None)

def test_synthetic_trace_parity_and_prefix_no_lookahead():
    rows=random_candles(420)
    base=FastEngine("EUR_USD",rows);a=Audit();new=DepthAuditEngine("EUR_USD",rows,a)
    prefix=DepthAuditEngine("EUR_USD",rows[:280],Audit())
    ref=ReferenceEngine("EUR_USD",rows)
    ref.strategy.breakout_retest=BreakoutRetest(max_retest_depth=DEPTH)
    ref.strategy.retest_engine=DepthRetestEngine(DEPTH)
    digest=hashlib.sha256()
    for i in range(len(rows)):
        digest.update(canon(base.at(i))+b"\n")
        v=new.at(i)
        if i<280:assert v==prefix.at(i)
        if i%7==0:assert v==ref.at(i)
    assert a.baseline_hash.hexdigest()==digest.hexdigest()
    assert a.report()["bars"]==len(rows)

def test_positive_fixture_explanation():
    for d in ("LONG","SHORT"):
        rows=positive_fixture(d);e=BreakoutRetest()
        expected=e.confirm(rows,d,.001);assert expected is not None
        c=Counter();explain_breakout(e,rows,d,.001,c,expected)
        assert c["CONFIRMED"]==1 and c["attempts"]==sum(v for k,v in c.items() if k!="attempts")

def test_protocol_binding():
    f,p=protocol_check()
    assert f["native_rows"]==1193664 and p["single_factor"]["variant"]==DEPTH
