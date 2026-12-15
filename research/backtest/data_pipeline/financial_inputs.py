"""Read-only OANDA account instrument snapshot; no live prices or account balances."""
import argparse
import json
import os
import re
import sys
from datetime import datetime,timezone
from decimal import Decimal,InvalidOperation
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode,urlsplit,urljoin
from urllib.request import Request,ProxyHandler,build_opener
from .bulk import BRANCH
from .full_audit import DATA_COMMIT
from .diagnose_pilot import require
from .oanda_mba import (ENDPOINT,INSTRUMENTS,MAX_RESPONSE_BYTES,NoRedirect,IngestError,
                        load_json,canonical_json,digest,hash_path)

META_BRANCH="metadata/backtest-v1"
META_PATH="metadata/backtest-v1/account-instruments.receipt.json"
SOURCE="OANDA_PRACTICE_V20_ACCOUNT_INSTRUMENTS_GET"
DAYS=("MONDAY","TUESDAY","WEDNESDAY","THURSDAY","FRIDAY","SATURDAY","SUNDAY")
def dec(value,*,positive=False,nonnegative=False):
    require(isinstance(value,str) and re.fullmatch(r"-?[0-9]{1,24}(?:\.[0-9]{1,16})?",value) is not None,"INVALID_METADATA_DECIMAL")
    try:
        d=Decimal(value)
    except InvalidOperation:
        raise IngestError("INVALID_METADATA_DECIMAL") from None
    require(d.is_finite() and (not positive or d>0) and (not nonnegative or d>=0),"INVALID_METADATA_RANGE")
    return d

def integer(value,lo,hi):
    require(type(value) is int and lo<=value<=hi,"INVALID_METADATA_INTEGER")
    return value

def normalized(raw):
    obj=load_json(raw)
    require(isinstance(obj,dict) and isinstance(obj.get("instruments"),list),"INVALID_CATALOG")
    entries={}
    for item in obj["instruments"]:
        require(isinstance(item,dict),"INVALID_INSTRUMENT")
        name=item.get("name")
        require(name in INSTRUMENTS and name not in entries and item.get("type")=="CURRENCY","INVALID_INSTRUMENT_ID")
        pip=integer(item["pipLocation"],-10,0)
        precision=integer(item["displayPrecision"],0,12)
        quantity=integer(item["tradeUnitsPrecision"],0,8)
        require(precision>=-pip and pip==(-2 if name.endswith("_JPY") else -4),"INCONSISTENT_FX_PIP")
        mn=dec(item["minimumTradeSize"],positive=True)
        mx=dec(item["maximumOrderUnits"],positive=True)
        pos=dec(item["maximumPositionSize"],nonnegative=True)
        margin=dec(item["marginRate"],positive=True)
        require(mn<=mx and margin<=1 and (pos==0 or pos>=mn),"INVALID_TRADE_LIMITS")
        step=Decimal(1).scaleb(-quantity)
        require(mn%step==0 and mx%step==0 and pos%step==0,"INVALID_UNIT_PRECISION")
        out={"instrument":name,"type":"CURRENCY","base_currency":name[:3],"quote_currency":name[4:],
             "pip_location":pip,"pip_size":format(Decimal(10)**pip,"f"),"display_precision":precision,
             "price_step":format(Decimal(1).scaleb(-precision),"f"),"trade_units_precision":quantity,
             "unit_step":format(step,"f"),"minimum_trade_size":format(mn,"f"),
             "maximum_order_units":format(mx,"f"),"maximum_position_size":format(pos,"f"),
             "margin_rate":format(margin,"f"),"commission":None,"financing":None}
        if "commission" in item:
            c=item["commission"]
            require(isinstance(c,dict),"INVALID_COMMISSION_OBJECT")
            out["commission"]={"amount":format(dec(c["commission"],nonnegative=True),"f"),
                               "units_traded":format(dec(c["unitsTraded"],positive=True),"f"),
                               "minimum":format(dec(c["minimumCommission"],nonnegative=True),"f"),
                               "currency":"ACCOUNT_HOME_CURRENCY_NOT_READ"}
        if "financing" in item:
            f=item["financing"]
            require(isinstance(f,dict) and isinstance(f.get("financingDaysOfWeek"),list),"INVALID_FINANCING_OBJECT")
            schedule={}
            for i in f["financingDaysOfWeek"]:
                require(isinstance(i,dict) and i.get("dayOfWeek") in DAYS and i["dayOfWeek"] not in schedule,"INVALID_FINANCING_DAY")
                schedule[i["dayOfWeek"]]=integer(i["daysCharged"],0,14)
            out["financing"]={"long_annual_rate":format(dec(f["longRate"]),"f"),
                              "short_annual_rate":format(dec(f["shortRate"]),"f"),
                              "days_charged":schedule,"charge_time":"ACCOUNT_DIVISION_NOT_READ"}
        entries[name]=out
    require(set(entries)==set(INSTRUMENTS),"CATALOG_SCOPE_MISMATCH")
    return [entries[n] for n in INSTRUMENTS]

def get_catalog(token,account,opener=None):
    require(token and token.isascii() and not any(c.isspace() for c in token)
            and re.fullmatch(r"[A-Za-z0-9-]{1,128}",account),"INVALID_CATALOG_AUTH")
    url=ENDPOINT+"/"+account+"/instruments?"+urlencode({"instruments":",".join(INSTRUMENTS)})
    req=Request(url,method="GET",headers={"Authorization":"Bearer "+token,"Accept":"application/json"})
    client=opener or build_opener(ProxyHandler({}),NoRedirect())
    try:
        with client.open(req,timeout=30) as r:
            require(r.status==200,"CATALOG_HTTP_STATUS")
            raw=r.read(MAX_RESPONSE_BYTES+1)
        require(0<len(raw)<=MAX_RESPONSE_BYTES,"CATALOG_RESPONSE_SIZE")
        return raw
    except HTTPError as exc:
        # Classify only; never transmit credentials to a redirect target.
        suffix=""
        if exc.code in (301,302,303,307,308):
            location=exc.headers.get("Location","") if exc.headers else ""
            try:
                origin=urlsplit(req.full_url)
                target=urlsplit(urljoin(req.full_url,location))
                if not location:
                    suffix="_NO_LOCATION"
                elif target.scheme!="https" or target.netloc!=origin.netloc:
                    suffix="_OTHER_ORIGIN"
                elif target.path.rstrip("/")==origin.path.rstrip("/") and target.query==origin.query:
                    suffix="_SAME_RESOURCE"
                else:
                    suffix="_OTHER_RESOURCE"
            except ValueError:
                suffix="_INVALID_LOCATION"
        exc.close()
        raise IngestError("CATALOG_HTTP_"+str(exc.code)+suffix) from None
    except IngestError:
        raise
    except Exception:
        raise IngestError("CATALOG_REQUEST_FAILED") from None

def receipt(raw,run_id,code_sha,captured_at):
    require(re.fullmatch(r"[0-9]+",run_id) and re.fullmatch(r"[0-9a-f]{40}",code_sha),"INVALID_PROVENANCE")
    return {"schema_version":1,"source":SOURCE,"data_price_commit":DATA_COMMIT,
            "captured_at_utc":captured_at,"workflow_run_id":run_id,"code_sha":code_sha,
            "raw_response_sha256":digest(raw),"instruments":normalized(raw),
            "historical_metadata_verified":False,"historical_commission_verified":False,
            "historical_financing_verified":False,"account_home_currency_read":False,
            "account_balance_read":False,"broker_writes":False,"news_used":False}

def sanitized_summary(r,sha):
    return {"status":"CURRENT_METADATA_SNAPSHOT_VERIFIED_NOT_HISTORICAL",
            "source":r["source"],"data_price_commit":r["data_price_commit"],"receipt_sha256":sha,
            "instrument_count":len(r["instruments"]),"captured_at_utc":r["captured_at_utc"],
            "structural":[{"instrument":i["instrument"],"pip_size":i["pip_size"],
                           "display_precision":i["display_precision"],"trade_units_precision":i["trade_units_precision"],
                           "commission_present":i["commission"] is not None,
                           "financing_present":i["financing"] is not None} for i in r["instruments"]],
            "historical_metadata_verified":False,"historical_costs_verified":False,"broker_writes":False}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    try:
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="petabytedesigner/Algin"
                and os.environ.get("GITHUB_REF")==BRANCH and os.environ.get("GITHUB_RUN_ATTEMPT")=="1"
                and os.environ.get("METADATA_PRIVATE_DESTINATION_VERIFIED")=="true","METADATA_RUN_NOT_AUTHORIZED")
        expected=Path(os.environ["RUNNER_TEMP"]).resolve()/"algin-data-metadata"/META_PATH
        require(a.out.resolve()==expected and not any(x.is_symlink() for x in (a.out,*a.out.parents))
                and not a.out.exists(),"INVALID_METADATA_PATH")
        raw=get_catalog(os.environ.get("OANDA_API_TOKEN",""),os.environ.get("OANDA_ACCOUNT_ID",""))
        r=receipt(raw,os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"],datetime.now(timezone.utc).isoformat())
        a.out.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        with a.out.open("xb") as f:
            f.write(canonical_json(r))
        print("METADATA_SUMMARY_JSON "+json.dumps(sanitized_summary(r,hash_path(a.out)),sort_keys=True,separators=(",",":")))
        return 0
    except IngestError as e:
        print("BLOCKED:",str(e)); return 3
    except Exception:
        print("BLOCKED: UNEXPECTED_METADATA_ERROR"); return 3
if __name__=="__main__":
    sys.exit(main())
