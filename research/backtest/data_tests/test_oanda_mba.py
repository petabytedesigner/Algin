import json
from datetime import datetime, timedelta, timezone
from io import BytesIO
from urllib.error import HTTPError

import pytest

from data_pipeline.oanda_mba import (
    BAR, INSTRUMENTS, IngestError, acquire, canonical_json, coverage, parse_page,
    parse_time, request_page, windows,
)

START = parse_time("2019-01-01T00:00:00Z")
PAIR = INSTRUMENTS[0]


def candle(t=START):
    return {"time":t.isoformat().replace("+00:00","Z"), "complete":True,
            "volume":12, "mid":{"o":"1.10010","h":"1.10040","l":"1.10000","c":"1.10020"},
            "bid":{"o":"1.10000","h":"1.10030","l":"1.09990","c":"1.10010"},
            "ask":{"o":"1.10020","h":"1.10050","l":"1.10010","c":"1.10030"}}


def payload(candles):
    return canonical_json({"instrument":PAIR,"granularity":"M15","candles":candles})


def test_windows_4000_no_overlap():
    end=START+BAR*8001
    spans=list(windows(START,end))
    assert spans==[(START,START+BAR*4000),(START+BAR*4000,START+BAR*8000),
                   (START+BAR*8000,end)]


@pytest.mark.parametrize("bad", ["2019-01-01T00:00:00+01:00","2019-01-01T00:01:00Z",
                                "2019-01-01T00:00:00.001Z"])
def test_invalid_time(bad):
    with pytest.raises(IngestError):
        parse_time(bad)


def test_oanda_nanosecond_zero_timestamp():
    assert parse_time("2019-01-01T00:00:00.000000000Z")==START


@pytest.mark.parametrize("mutate", [
    lambda c:c.update(complete=False),
    lambda c:c.pop("ask"),
    lambda c:c["bid"].update(o="NaN"),
    lambda c:c["bid"].update(h="1.00000"),
    lambda c:c["ask"].update(o=c["bid"]["o"],l=c["bid"]["o"]),
    lambda c:c.update(volume=True),
    lambda c:c.update(time="2019-01-01T00:15:00Z"),
])
def test_bad_candles(mutate):
    c=candle()
    mutate(c)
    with pytest.raises(IngestError):
        parse_page(payload([c]),PAIR,START,START+BAR)


def test_duplicate_and_reverse():
    for rows in ([candle(),candle()], [candle(START+BAR),candle()]):
        with pytest.raises(IngestError):
            parse_page(payload(rows),PAIR,START,START+BAR*2)


def test_invalid_payload_duplicate_json_key():
    with pytest.raises(IngestError, match="DUPLICATE_JSON_KEY"):
        parse_page(b'{"instrument":"EUR_USD","instrument":"EUR_USD","granularity":"M15","candles":[]}',
                   PAIR,START,START+BAR)


def test_empty_page_is_absence_not_failure():
    assert parse_page(payload([]),PAIR,START,START+BAR)==[]


def test_weekend_and_in_week_missing():
    friday=parse_time("2019-01-04T21:45:00Z")
    end=friday+BAR*3
    result=coverage([],friday,end)
    assert result["total"]["missing"]==3
    assert result["total"]["missing_nominal_week_open"]==1
    assert result["total"]["missing_nominal_week_closed"]==2


def test_acquire_and_resume_parquet(tmp_path):
    calls=[]
    def fetch(i,a,b):
        calls.append((i,a,b))
        return payload([candle(a)]),1
    end=START+BAR*3
    one=acquire(PAIR,START,end,tmp_path,fetch,max_slots=2)
    assert len(calls)==2
    assert one["parquet"]["rows"]==2
    assert one["coverage"]["total"]["missing"]==1
    assert one["data_certified"] is False
    assert one["pages_fetched"]==2
    two=acquire(PAIR,START,end,tmp_path,lambda *args:pytest.fail("unexpected GET"),max_slots=2)
    assert two["pages_reused"]==2
    assert two["parquet"]==one["parquet"]
    assert two["pages"]==one["pages"]
    assert len(calls)==2


def test_tampered_receipt_fails(tmp_path):
    end=START+BAR
    acquire(PAIR,START,end,tmp_path,lambda *args:(payload([candle()]),1))
    receipt=next(tmp_path.glob("**/*.receipt.json"))
    d=json.loads(receipt.read_bytes())
    d["sha256"]="0"*64
    receipt.write_bytes(canonical_json(d))
    with pytest.raises(IngestError, match="STAGING_RECEIPT_MISMATCH"):
        acquire(PAIR,START,end,tmp_path,lambda *args:pytest.fail("unexpected GET"))


def test_all_empty_coverage(tmp_path):
    r=acquire(PAIR,START,START+BAR,tmp_path,lambda *args:(payload([]),1))
    assert r["status"]=="NO_DATA"
    assert r["parquet"]["rows"]==0


def test_get_only_no_count_fixed_query():
    class Response:
        status=200
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def read(self,n):return payload([])
    class Fake:
        def open(self,req,timeout):
            assert req.get_method()=="GET"
            assert req.full_url.startswith("https://api-fxpractice.oanda.com/v3/accounts/")
            assert "/instruments/EUR_USD/candles?" in req.full_url
            assert "price=MBA" in req.full_url and "smooth=false" in req.full_url
            assert "count=" not in req.full_url
            assert "units=1" in req.full_url
            return Response()
    raw,attempts=request_page(PAIR,START,START+BAR,token="fake",account="test-1",opener=Fake())
    assert raw==payload([]) and attempts==1


def test_auth_failure_not_retried():
    class Fake:
        count=0
        def open(self,req,timeout):
            self.count+=1
            raise HTTPError(req.full_url,401,"secret body",{},BytesIO(b"private"))
    f=Fake()
    with pytest.raises(IngestError, match="^HTTP_401$"):
        request_page(PAIR,START,START+BAR,token="fake",account="test",opener=f,
                     sleep=lambda _:pytest.fail("unexpected retry"))
    assert f.count==1


def test_429_backoff_bounded():
    class Fake:
        count=0
        def open(self,req,timeout):
            self.count+=1
            raise HTTPError(req.full_url,429,"private",{"Retry-After":"1"},BytesIO(b"private"))
    f=Fake()
    sleeps=[]
    with pytest.raises(IngestError,match="HTTP_RETRY_LIMIT_429"):
        request_page(PAIR,START,START+BAR,token="fake",account="test",opener=f,sleep=sleeps.append)
    assert f.count==3 and sleeps==[1,2]


def test_future_blocked(tmp_path):
    with pytest.raises(IngestError,match="FUTURE_WINDOW"):
        acquire(PAIR,START,START+BAR,tmp_path,lambda *args:pytest.fail("unexpected GET"),now=START)

# The same validated schema, different time grid; no mixing M5 and M15.
def test_m5_window_and_grid():
    from data_pipeline.oanda_mba import BARS
    m5=BARS["M5"]
    assert parse_time("2019-01-01T00:05:00Z","M5")==START+m5
    with pytest.raises(IngestError):
        parse_time("2019-01-01T00:05:00Z")
    assert list(windows(START,START+m5*4001,granularity="M5")) == [(START,START+m5*4000),(START+m5*4000,START+m5*4001)]

def test_m5_payload_and_isolated_storage(tmp_path):
    from data_pipeline.oanda_mba import BARS
    m5=BARS["M5"]
    def fetch(i,a,b):
        return canonical_json({"instrument":PAIR,"granularity":"M5","candles":[candle(a)]}),1
    r=acquire(PAIR,START,START+m5*3,tmp_path,fetch,granularity="M5",max_slots=1)
    assert r["granularity"]=="M5" and r["parquet"]["rows"]==3
    assert r["coverage"]["total"]["requested_slots"]==3
    assert next(tmp_path.glob("**/*.parquet")).relative_to(tmp_path).parts[0]=="M5"
    with pytest.raises(IngestError):
        parse_page(payload([candle()]),PAIR,START,START+m5,"M5")

def test_m5_request_contract():
    class Response:
        status=200
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def read(self,n):return b'{}'
    class Fake:
        def open(self,req,timeout):
            assert req.get_method()=="GET"
            assert "granularity=M5" in req.full_url
            assert "price=MBA" in req.full_url and "count=" not in req.full_url
            return Response()
    assert request_page(PAIR,START,START+timedelta(minutes=5),token="fake",account="test",
                        opener=Fake(),granularity="M5")== (b'{}',1)
