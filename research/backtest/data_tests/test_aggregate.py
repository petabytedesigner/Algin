from datetime import timedelta
from decimal import Decimal
import pyarrow as pa
import pytest
from data_pipeline.oanda_mba import SCHEMA, parse_page, canonical_json, IngestError
from data_pipeline.aggregate import aggregate_m5, compare_direct
from data_tests.test_oanda_mba import START, PAIR, candle

def make(rows, granularity="M5"):
    raw=canonical_json({"instrument":PAIR,"granularity":granularity,"candles":rows})
    return pa.Table.from_pylist(parse_page(raw,PAIR,START,START+timedelta(hours=1),granularity),schema=SCHEMA)

def series(n):
    return [candle(START+timedelta(minutes=5*i)) for i in range(n)]

def test_exact_decimal_ohlc():
    rows=series(3)
    rows[1]["bid"]["h"]="1.10035"
    rows[1]["ask"]["h"]="1.10055"
    rows[1]["mid"]["h"]="1.10045"
    rows[2]["bid"]["c"]="1.10012"
    rows[2]["mid"]["c"]="1.10022"
    rows[2]["ask"]["c"]="1.10032"
    a,r=aggregate_m5(make(rows),PAIR,"M15")
    row=a.to_pylist()[0]
    assert r=={"source_rows":3,"full_groups":1,"partial_groups":0,"partial_source_rows":0}
    assert row["bid_open"]==Decimal("1.10000")
    assert row["bid_high"]==Decimal("1.10035")
    assert row["bid_low"]==Decimal("1.09990")
    assert row["bid_close"]==Decimal("1.10012")
    assert row["volume"]==36

def test_partial_group_never_filled():
    a,r=aggregate_m5(make([series(6)[i] for i in (0,2,3,4,5)]),PAIR,"M15")
    assert r["partial_groups"]==1 and r["partial_source_rows"]==2
    assert a.num_rows==1 and a.to_pylist()[0]["time"]==START+timedelta(minutes=15)

def test_compare_exact_and_different():
    a,_=aggregate_m5(make(series(3)),PAIR,"M15")
    direct=candle()
    direct["volume"]=36
    b=make([direct],"M15")
    assert compare_direct(a,b,PAIR,"M15")["status"]=="EXACT_MATCH"
    direct["volume"]=35
    report=compare_direct(a,make([direct],"M15"),PAIR,"M15")
    assert report["status"]=="PARITY_NOT_PROVEN" and report["mismatch_by_field"]["volume"]==1

def test_empty_not_accepted_and_alignment_guard():
    t=make([])
    a,_=aggregate_m5(t,PAIR,"M15")
    assert compare_direct(a,a,PAIR,"M15")["status"]=="PARITY_NOT_PROVEN"
    with pytest.raises(IngestError,match="AGG_TARGET_ALIGNMENT_UNVERIFIED"):
        aggregate_m5(t,PAIR,"H4")

@pytest.mark.parametrize("target,count",[("M30",6),("H1",12)])
def test_higher_complete_groups(target,count):
    a,r=aggregate_m5(make(series(count)),PAIR,target)
    assert r["full_groups"]==1 and a.to_pylist()[0]["volume"]==12*count
