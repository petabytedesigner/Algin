from datetime import timedelta
from data_pipeline import orphan_probe as p
from data_pipeline.oanda_mba import parse_time, parse_page, canonical_json
from data_tests.test_oanda_mba import candle

def test_single_orphan_reproduces():
    t=parse_time("2021-01-05T12:00:00Z","M5")
    raw=canonical_json({"instrument":p.PAIR,"granularity":"M5","candles":[candle(t)]})
    rows=parse_page(raw,p.PAIR,t,t+timedelta(minutes=5),"M5")
    def fetch(g,a,b):
        return (raw if g=="M5" else canonical_json({"instrument":p.PAIR,"granularity":"M15","candles":[]})),1
    r=p.probe(rows,[],fetch)
    assert r["status"]=="ORPHAN_REPRODUCED_AT_SOURCE" and r["orphan_requery_m15_rows"]==0

def test_new_direct_m15_is_evidence_not_auto_repair():
    t=parse_time("2021-01-05T12:00:00Z","M5")
    raw=canonical_json({"instrument":p.PAIR,"granularity":"M5","candles":[candle(t)]})
    rows=parse_page(raw,p.PAIR,t,t+timedelta(minutes=5),"M5")
    def fetch(g,a,b):
        return (raw if g=="M5" else canonical_json({"instrument":p.PAIR,"granularity":"M15","candles":[candle(t)]})),1
    r=p.probe(rows,[],fetch)
    assert r["status"]=="OANDA_REQUERY_RETURNED_MATCHING_M15_REVIEW_REQUIRED"
    assert r["data_writes"] is False and r["data_certified"] is False
