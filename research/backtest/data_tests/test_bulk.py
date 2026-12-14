import json
from datetime import timedelta
from pathlib import Path
import pytest
from data_pipeline import bulk,bulk_gate
from data_pipeline.oanda_mba import INSTRUMENTS, IngestError, canonical_json, parse_time
from data_tests.test_oanda_mba import candle

def req(shards,**over):
    return canonical_json({**bulk_gate.BASE,"request_id":"test-batch-1","shards":shards,**over})

def test_bounds():
    assert bulk.bounds(2016)==("2016-01-01T00:00:00Z","2017-01-01T00:00:00Z")
    assert bulk.bounds(2026)[1]==bulk.CUTOFF
    with pytest.raises(IngestError): bulk.bounds(2027)

def test_gate_scope_and_freshness():
    items=[{"instrument":"EUR_USD","year":2016}]
    raw=req(items)
    assert bulk_gate.matrix(raw,None)==items
    assert bulk_gate.matrix(raw,raw)==[]
    for invalid in (req(items,source="MT5"),req(items+items),req(items*12),req([{"instrument":"NAS100","year":2016}]),req(items,owner_confirmed_storage=False)):
        with pytest.raises((ValueError,IngestError)): bulk_gate.matrix(invalid,None)
    with pytest.raises(IngestError): bulk_gate.matrix(req([{"instrument":"EUR_USD","year":2027}]),None)
    with pytest.raises(ValueError): bulk_gate.matrix(req([{"instrument":"EUR_USD","year":2017}]),raw)

def test_catalog_fixed_get_and_all_baseline():
    class Response:
        status=200
        def __init__(self,names): self.names=names
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def read(self,n): return canonical_json({"instruments":[{"name":i} for i in self.names]})
    class Client:
        def __init__(self,names): self.names=names
        def open(self,r,timeout):
            assert r.get_method()=="GET"
            from urllib.parse import urlsplit, parse_qs
            u=urlsplit(r.full_url)
            assert u.scheme=="https" and u.netloc=="api-fxpractice.oanda.com" and u.path=="/v3/accounts/test/instruments"
            assert parse_qs(u.query)=={"instruments":[",".join(INSTRUMENTS)]}
            return Response(self.names)
    assert bulk.verify_catalog("fake","test",Client(INSTRUMENTS))
    with pytest.raises(IngestError,match="BASELINE_INSTRUMENT_UNAVAILABLE"):
        bulk.verify_catalog("fake","test",Client(INSTRUMENTS[:-1]))

def build(monkeypatch,tmp_path):
    pair,year="GBP_USD",2016
    lo="2016-01-01T00:00:00Z"
    hi="2016-01-01T00:15:00Z"
    base=tmp_path/"data"
    root=base/"snapshots"/"v1"/pair/str(year)
    stage=tmp_path/"stage"
    base.mkdir()
    monkeypatch.setattr(bulk,"bounds",lambda y:(lo,hi))
    monkeypatch.setattr(bulk,"private_paths",lambda *args:(base,root,stage))
    monkeypatch.setenv("GITHUB_SHA","a"*40)
    monkeypatch.setenv("GITHUB_RUN_ID","123")
    monkeypatch.setattr(bulk,"verify_catalog",lambda *args:True)
    calls=[]
    def fetch(i,a,b,**kw):
        assert i==pair
        gran=kw["granularity"]
        calls.append(gran)
        bars=[]
        for j in range(3 if gran=="M5" else 1):
            c=candle(a+timedelta(minutes=5*j))
            if gran=="M15": c["volume"]=36
            bars.append(c)
        return canonical_json({"instrument":pair,"granularity":gran,"candles":bars}),1
    monkeypatch.setattr(bulk,"request_page",fetch)
    return pair,year,root,calls

def test_shard_publish_restore_without_new_get(monkeypatch,tmp_path):
    pair,year,root,calls=build(monkeypatch,tmp_path)
    manifest,mode=bulk.run(pair,year)
    assert mode=="NEW_SHARD" and calls==["M15","M5"]
    assert manifest["source"]==bulk.SOURCE and manifest["status"]=="OBSERVED_PARITY_COVERAGE_UNCERTIFIED"
    assert manifest["group_counts"]["full_exact"]==1 and manifest["data_certified"] is False
    monkeypatch.setattr(bulk,"request_page",lambda *a,**k:pytest.fail("duplicate GET"))
    monkeypatch.setattr(bulk,"verify_catalog",lambda *a,**k:pytest.fail("duplicate catalog GET"))
    restored,mode=bulk.run(pair,year)
    assert restored==manifest and mode=="REUSED_VERIFIED"

def test_reject_tampered_source_receipt(monkeypatch,tmp_path):
    pair,year,root,calls=build(monkeypatch,tmp_path)
    bulk.run(pair,year)
    path=root/"M15.receipt.json"
    obj=json.loads(path.read_bytes()); obj["source"]="MT5"
    path.write_bytes(canonical_json(obj))
    with pytest.raises(IngestError,match="RECEIPT_SCOPE_MISMATCH"):
        bulk.run(pair,year)
    assert calls==["M15","M5"]

def test_reject_partial_or_foreign_shard(monkeypatch,tmp_path):
    pair,year,root,calls=build(monkeypatch,tmp_path)
    root.mkdir(parents=True)
    (root/"M5.parquet").write_bytes(b"foreign")
    with pytest.raises(IngestError,match="SHARD_INCOMPLETE_OR_UNEXPECTED"):
        bulk.run(pair,year)
    assert not calls


def test_catalog_redirect_never_followed_or_exposes_account():
    from urllib.error import HTTPError
    from io import BytesIO
    class Client:
        calls=0
        def open(self,r,timeout):
            self.calls+=1
            raise HTTPError(r.full_url,307,"private",{"Location":"https://other.example/private"},BytesIO(b"private"))
    client=Client()
    with pytest.raises(IngestError,match="^CATALOG_HTTP_307_OTHER_ORIGIN$"):
        bulk.verify_catalog("fake","test",client)
    assert client.calls==1


def test_full_grid_only_for_large_batch():
    grid=[{"instrument":i,"year":y} for i in INSTRUMENTS for y in range(2016,2027)]
    assert len(grid)==88 and bulk_gate.matrix(req(grid),None)==grid
    for subset in (grid[:12],grid[:-1]):
        with pytest.raises(ValueError,match="FULL_GRID_REQUIRED"):
            bulk_gate.matrix(req(subset),None)
