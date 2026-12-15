from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from io import BytesIO
import json
import pytest
from urllib.error import HTTPError
from data_pipeline import financial_inputs as m,fx_conversion as f,cost_model as c
from data_pipeline.oanda_mba import IngestError,canonical_json

def catalog():
    instruments=[]
    for p in m.INSTRUMENTS:
        j=p.endswith("_JPY")
        instruments.append({"name":p,"type":"CURRENCY","pipLocation":-2 if j else -4,
          "displayPrecision":3 if j else 5,"tradeUnitsPrecision":0,"minimumTradeSize":"1",
          "maximumOrderUnits":"10000000","maximumPositionSize":"0","marginRate":"0.05"})
    return {"instruments":instruments,"lastTransactionID":"NOT_EXPORTED"}

def test_catalog_exact_and_optional_unknown():
    payload=catalog()
    p=payload["instruments"][0]
    p["commission"]={"commission":"3.5","unitsTraded":"100000","minimumCommission":"0"}
    p["financing"]={"longRate":"-0.01","shortRate":"0.02","financingDaysOfWeek":[{"dayOfWeek":"WEDNESDAY","daysCharged":3}]}
    r=m.receipt(canonical_json(payload),"123","a"*40,"2026-01-01T00:00:00Z")
    assert len(r["instruments"])==8
    assert r["instruments"][0]["commission"]["currency"]=="ACCOUNT_HOME_CURRENCY_NOT_READ"
    assert r["instruments"][1]["commission"] is None
    assert r["instruments"][2]["pip_size"]=="0.01"
    assert not r["historical_financing_verified"] and "lastTransactionID" not in r
    s=m.sanitized_summary(r,"b"*64)
    assert "margin_rate" not in json.dumps(s) and "long_annual_rate" not in json.dumps(s)

@pytest.mark.parametrize("change",[lambda p:p["instruments"].pop(),lambda p:p["instruments"].append(p["instruments"][0]),lambda p:p["instruments"][0].update(marginRate="NaN"),lambda p:p["instruments"][0].update(pipLocation=-2)])
def test_catalog_reject_invalid(change):
    obj=catalog();change(obj)
    with pytest.raises(IngestError):m.normalized(canonical_json(obj))

def test_catalog_fixed_get_and_no_redirect():
    from urllib.parse import urlsplit,parse_qs
    class Response:
        status=200
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def read(self,n):return canonical_json(catalog())
    class Client:
        def open(self,req,timeout):
            u=urlsplit(req.full_url)
            assert req.get_method()=="GET" and u.netloc=="api-fxpractice.oanda.com"
            assert u.path=="/v3/accounts/test/instruments"
            assert parse_qs(u.query)=={"instruments":[",".join(m.INSTRUMENTS)]}
            return Response()
    assert len(m.normalized(m.get_catalog("fake","test",Client())))==8
    class Redirect:
        calls=0
        def open(self,req,timeout):
            self.calls+=1
            raise HTTPError(req.full_url,307,"private",{"Location":"https://example.invalid"},BytesIO(b"private"))
    x=Redirect()
    with pytest.raises(IngestError,match="CATALOG_HTTP_307_OTHER_ORIGIN"):m.get_catalog("fake","test",x)
    assert x.calls==1

T=datetime(2022,1,5,12,tzinfo=timezone.utc)
def q(p,b,a,phase="OPEN",t=T):return f.Quote(p,t,phase,D(b),D(a))

def test_direct_inverse_gain_loss():
    quotes={"EUR_USD":q("EUR_USD","1.1000","1.1002"),"USD_JPY":q("USD_JPY","150","151"),
            "USD_CAD":q("USD_CAD","1.35","1.36")}
    assert f.convert("100","EUR","USD",T,"OPEN",quotes).amount==D("110")
    assert f.convert("-100","EUR","USD",T,"OPEN",quotes).amount==D("-110.02")
    assert f.convert("151","JPY","USD",T,"OPEN",quotes).amount==D(151)*(D(1)/D(151))
    assert f.convert("-150","JPY","USD",T,"OPEN",quotes).amount==-D(150)*(D(1)/D(150))
    assert f.liability_value("135","CAD","USD",T,"OPEN",quotes)==D(135)*(D(1)/D("1.35"))
    assert f.convert("10","USD","USD",T,"OPEN",{}).amount==D(10)

def test_static_cross_route_and_missing_fail_closed():
    quotes={"GBP_USD":q("GBP_USD","1.25","1.26"),"EUR_USD":q("EUR_USD","1.10","1.11")}
    gain=f.convert("100","GBP","EUR",T,"OPEN",quotes)
    assert gain.legs==(("GBP_USD",True),("EUR_USD",False))
    assert gain.factor==D("1.25")*(D(1)/D("1.11"))
    with pytest.raises(IngestError,match="MISSING_EXACT_CONVERSION_QUOTE"):
        f.convert(100,"JPY","EUR",T,"OPEN",{"USD_JPY":q("USD_JPY","150","151"),**quotes})
    with pytest.raises(IngestError,match="MISSING_EXACT_CONVERSION_QUOTE"):
        f.convert(100,"GBP","USD",T,"OPEN",{"GBP_USD":q("GBP_USD","1.25","1.26",t=T-timedelta(minutes=15))})
    with pytest.raises(IngestError,match="MISSING_EXACT_CONVERSION_QUOTE"):
        f.convert(100,"GBP","USD",T,"OPEN",{"GBP_USD":q("GBP_USD","1.25","1.26",phase="CLOSE")})

def test_quote_causal_event():
    r={"instrument":"EUR_USD","time":T,"complete":True,"bid_open":D("1.10"),"ask_open":D("1.11"),
       "bid_close":D("1.13"),"ask_close":D("1.14")}
    assert f.quote_from_candle(r,T,"OPEN").bid==D("1.10")
    assert f.quote_from_candle(r,T+timedelta(minutes=15),"CLOSE").bid==D("1.13")
    with pytest.raises(IngestError):f.quote_from_candle(r,T,"CLOSE")
    with pytest.raises(IngestError):f.quote_from_candle(r,T+timedelta(minutes=1),"OPEN")

def test_slippage_spread_and_costs():
    assert c.market_fill("BUY","1.1000","1.1002",".0001",".2",".00001")==D("1.10022")
    assert c.market_fill("SELL","150.00","150.02",".01",".2",".001")==D("149.998")
    assert c.widen_quote("1.1000","1.1002","1.5")== (D("1.09995"),D("1.10025"))
    assert c.commission_usd(100000,"3.5")==D("3.5")
    assert c.financing_usd(100000,".05",3)==D(15000)/365
    with pytest.raises(IngestError):c.market_fill("BUY",1.1,"1.2",".0001",".2",".00001")

def test_rollover_dst_and_same_event():
    a=datetime(2022,1,5,21,tzinfo=timezone.utc)
    b=datetime(2022,1,5,22,tzinfo=timezone.utc)
    assert list(c.modeled_rollovers(a,b))==[(b,3)]
    assert list(c.modeled_rollovers(b,b+timedelta(hours=1)))==[]
    a=datetime(2022,7,6,20,tzinfo=timezone.utc);b=datetime(2022,7,6,21,tzinfo=timezone.utc)
    assert list(c.modeled_rollovers(a,b))==[(b,3)]
