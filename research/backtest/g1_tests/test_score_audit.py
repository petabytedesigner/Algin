"""Synthetic regression safeguards for G1; never fetch real market data."""
from dataclasses import asdict, replace
import hashlib
import pytest
from risk.scoring_engine import ScoringConfig, ScoringEngine
from research.backtest.g1_score_audit import Audit, AuditedFastEngine, check_scored, distribution, reference, audit_public
from research.backtest.signal_engine.engine import FastEngine, DirectionTrace, evaluate
from research.backtest.portfolio_engine.ledger import canon
from research.backtest.signal_tests.test_engine import random_candles, positive_fixture
from utils.time_tools import parse_utc
from research.backtest.signal_engine.engine import BAR

def test_reference_digest_and_protocol():
    f,p=reference()
    assert f["native_rows"]==1193664
    assert p["single_factor"]=={"name":"w_ema_alignment","baseline":1,"variant":0}

def test_weight_only_hand_example_and_saturation_counts():
    m={"trend_strength":1.0,"structure_quality":.8,"retest_quality":.9,
       "candle_quality":1.0,"ema_alignment":.1,"atr_normalized":1.0,
       "pattern_quality":1.0,"in_reset_zone":False}
    a=ScoringEngine();b=ScoringEngine(ScoringConfig(w_ema_alignment=0.0))
    assert a.score(m)==pytest.approx(80.0)
    assert b.score(m)==pytest.approx(94.0)
    assert a.grade_from_score(a.score(m))=="A"
    assert b.grade_from_score(b.score(m))=="A"
    assert distribution([.1,.3,1,1],True)["at_one"]==2
    assert distribution([.1,.3,1,1],True)["le_0_1"]==1

@pytest.mark.parametrize("direction,ind",[("LONG",(1.1020,1.1008,.001)),("SHORT",(1.0980,1.0992,.001))])
def test_exact_score_only_source_candidate(direction,ind):
    rows=positive_fixture(direction)
    e=AuditedFastEngine("EUR_USD",rows,Audit())
    e.breakout.set_window(0,len(rows))
    now=parse_utc(rows[-1]["time"])+BAR
    base=evaluate(e.strategy,"EUR_USD",e.rows,ind,now,direction)
    v=e.directional(e.rows,ind,now,direction)
    assert base==e.original_directions[0]
    assert base.signal is not None and v.signal is not None
    assert base.signal["setup_id"]==v.signal["setup_id"]
    assert base.metrics==v.metrics
    assert v.score>base.score
    check_scored(base,v)
    with pytest.raises(Exception):
        check_scored(base,replace(v,score=v.score+.01))

def test_baseline_trace_hash_and_variant_prefix():
    rows=random_candles(420)
    original=FastEngine("EUR_USD",rows)
    a=Audit();variant=AuditedFastEngine("EUR_USD",rows,a)
    prefix=AuditedFastEngine("EUR_USD",rows[:280],Audit())
    digest=hashlib.sha256()
    for j in range(len(rows)):
        base=original.at(j)
        digest.update(canon(base)+b"\n")
        v=variant.at(j)
        if j<280:assert v==prefix.at(j)
    assert a.baseline_hash.hexdigest()==digest.hexdigest()
    assert a.rows==len(rows)

def test_public_projection_rejects_private_fields():
    audit_public({"summary":{"closed":1,"expectancy_r":.5}})
    with pytest.raises(Exception):audit_public({"nested":[{"setup_id":"private"}]})
