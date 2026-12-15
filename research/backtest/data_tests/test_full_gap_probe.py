from datetime import timedelta
import numpy as np
import pytest
from data_pipeline import full_gap_probe as g
from data_pipeline.oanda_mba import BAR, IngestError, canonical_json, parse_page, parse_time
from data_tests.test_oanda_mba import candle

PAIR="EUR_USD"
def data(times):
    return canonical_json({"instrument":PAIR,"granularity":"M15","candles":[candle(t) for t in times]})

def test_same_contiguous_gap_definition_includes_weekend():
    a=parse_time("2019-01-04T21:30:00Z")
    b=parse_time("2019-01-06T22:15:00Z")
    plan=g.gap_plan([a,b],a,b+BAR)
    assert len(plan)==1 and plan[0][4:]==(2,False)
    assert plan[0][2:4]==(a,b+BAR)

def test_edge_and_internal_plan():
    a=parse_time("2019-01-02T12:00:00Z")
    plan=g.gap_plan([a+BAR,a+BAR*3],a,a+BAR*5)
    assert len(plan)==3
    assert [x[4:] for x in plan]==[(1,True),(1,False),(1,True)]

def test_exact_source_match_and_changed_return():
    a=parse_time("2019-01-02T12:00:00Z")
    b=a+BAR*3
    raw=data([a,a+BAR*2])
    rows=parse_page(raw,PAIR,a,b)
    same=g.probe(rows,PAIR,lambda lo,hi:(raw,1),start=a,end=b,expected=(1,1,0))
    assert same["status"]=="ALL_GAPS_REPRODUCED_AT_SOURCE"
    assert same["counts"]["nominal_open_still_absent"]==1 and same["counts"]["identical_groups"]==1
    new=g.probe(rows,PAIR,lambda lo,hi:(data([a,a+BAR,a+BAR*2]),1),start=a,end=b,expected=(1,1,0))
    assert new["status"]=="SOURCE_DIFFERENCES_REVIEW_REQUIRED"
    assert new["counts"]["new_nominal_open_rows"]==1 and new["counts"]["nominal_open_still_absent"]==0
    assert new["data_writes"] is False

def test_scope_change_fails_before_request():
    a=parse_time("2019-01-02T12:00:00Z")
    with pytest.raises(IngestError,match="GAP_SCOPE_MISMATCH"):
        g.probe([],PAIR,lambda *a:pytest.fail("unexpected GET"),start=a,end=a+BAR,expected=(2,1,0))

def test_cross_market_overlap_counts():
    masks=np.array([[True,False,False,True],[True,True,False,False]],dtype=bool)
    nominal=np.array([True,True,True,False],dtype=bool)
    n,c=g.overlap_counts(masks,nominal)
    assert n.tolist()==[0,1,2,0] and c.tolist()==[1,1,1]
