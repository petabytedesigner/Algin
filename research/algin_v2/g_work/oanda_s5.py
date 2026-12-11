"""G.6 fixed-window OANDA Practice S5 reference. No orders or strategy changes."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re

SOURCE = Path(__file__).with_name("G6_OANDA_evidence.json")
SOURCE_SHA = "4c42437196a036c7fe28f62b3359534f9eae74e850974123aa938209ec4861c7"
SIDES = ("bid", "ask", "mid")
OHLC = ("o", "h", "l", "c")
S5 = timedelta(seconds=5)
M15 = timedelta(minutes=15)
MAX_BYTES = 2_000_000

def iso(t):
    return t.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

def parse(t):
    if not isinstance(t, str):
        raise ValueError("timestamp")
    value = datetime.fromisoformat(t.replace("Z", "+00:00"))
    if value.utcoffset() != timedelta(0):
        raise ValueError("UTC expected")
    return value

def price(value):
    if (not isinstance(value, str)
        or re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,12})?", value) is None
        or Decimal(value) <= 0):
        raise ValueError("invalid price")
    return Decimal(value)

def load_cases():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA:
        raise ValueError("prior evidence hash mismatch")
    report = json.loads(raw)
    cases = [x for x in report["cases"] if x["reason"] in ("QUOTE_GAP", "UNUSABLE_QUOTE")]
    if len(cases) != 8 or len({c["anchor"] for c in cases}) != 8:
        raise ValueError("case inventory")
    for x in cases:
        a = parse(x["anchor"])
        lo = parse(x["prev"]["time"])
        hi = parse(x["next_positive"]["time"])
        start = a.replace(minute=a.minute//15*15, second=0, microsecond=0)
        if not start <= lo <= a <= hi < start + M15:
            raise ValueError("bracket outside reference")
        if parse(x["reference"][1]["time"]) != start:
            raise ValueError("M15 reference mismatch")
        if x["direction"] not in ("LONG", "SHORT"):
            raise ValueError("direction")
        stop, target = price(x["stop"]), price(x["target"])
        if not (target > stop if x["direction"] == "LONG" else stop > target):
            raise ValueError("invalid protection")
    return cases

def params_for(case):
    t = parse(case["reference"][1]["time"])
    return {"from":iso(t),"to":iso(t+M15),"granularity":"S5","price":"MBA",
            "smooth":"false","includeFirst":"true","units":"1"}

def validate(body, params):
    if (not isinstance(body, dict) or body.get("instrument") != "EUR_USD"
        or body.get("granularity") != "S5" or not isinstance(body.get("candles"), list)
        or len(body["candles"]) > 180):
        raise ValueError("invalid response schema")
    start, end = parse(params["from"]), parse(params["to"])
    candles=[]
    prev=None
    for q in body["candles"]:
        if not isinstance(q, dict) or q.get("complete") is not True:
            raise ValueError("incomplete candle")
        # Returned S5 opens must be aligned on whole 5-second boundaries.
        stamp=q["time"]
        if not isinstance(stamp,str) or re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.0{1,9})?Z",stamp) is None:
            raise ValueError("invalid candle time")
        t=parse(stamp)
        if not start<=t<end or t.second%5 or (prev is not None and t<=prev):
            raise ValueError("unordered/out-of-window candle")
        count=q.get("volume")
        if type(count) is not int or not 0<=count<=10_000_000:
            raise ValueError("invalid volume")
        item={"time":iso(t),"complete":True,"volume":count}
        for side in SIDES:
            vals=q[side]
            if not isinstance(vals,dict) or set(vals)!=set(OHLC):
                raise ValueError("invalid OHLC schema")
            p={key:price(vals[key]) for key in OHLC}
            if not p["l"]<=min(p["o"],p["c"])<=max(p["o"],p["c"])<=p["h"]:
                raise ValueError("invalid OHLC bounds")
            item[side]={key:vals[key] for key in OHLC}
        for key in ("o","c"):
            if price(item["ask"][key])<price(item["bid"][key]):
                raise ValueError("crossed bid/ask open/close")
        candles.append(item);prev=t
    return candles

def classify(case, candles, params):
    start=parse(params["from"])
    lo=parse(case["prev"]["time"])
    hi=parse(case["next_positive"]["time"])
    stop,target=price(case["stop"]),price(case["target"])
    short=case["direction"]=="SHORT"; side="ask" if short else "bid"
    grid=[start+i*S5 for i in range(180)]
    by_time={parse(q["time"]):q for q in candles}
    # Half-open S5 candles overlap the closed pair of observed endpoint times.
    overlaps=[t for t in grid if t<=hi and t+S5>lo]
    missing=[iso(t) for t in grid if t not in by_time]
    missing_overlap=[iso(t) for t in overlaps if t not in by_time]
    touches=[];overlap_touches=[]
    for q in candles:
        t=parse(q["time"])
        high,low=price(q[side]["h"]),price(q[side]["l"])
        hits=[]
        if (high>=stop if short else low<=stop):hits.append("SL")
        if (low<=target if short else high>=target):hits.append("TP")
        if hits:
            hit={"time":iso(t),"boundaries":hits,"fully_within_bracket":lo<=t and t+S5<=hi}
            touches.append(hit)
            if t in overlaps:overlap_touches.append(hit)
    if missing_overlap:
        status="REFERENCE_INCOMPLETE_OVERLAP"
    elif not overlap_touches:
        status="REFERENCE_NO_BOUNDARY_IN_OVERLAPPING_S5"
    elif any(x["fully_within_bracket"] for x in overlap_touches):
        status="REFERENCE_BOUNDARY_IN_CONTAINED_S5"
    else:
        status="REFERENCE_BOUNDARY_IN_OVERLAPPING_S5_UNLOCALIZED"
    agg=None;differences=[]
    if candles:
        agg={"volume":sum(q["volume"] for q in candles)}
        for side_ in SIDES:
            points=[q[side_] for q in candles]
            agg[side_]={"o":points[0]["o"],"c":points[-1]["c"],
                        "h":str(max(price(p["h"]) for p in points)),
                        "l":str(min(price(p["l"]) for p in points))}
        ref=case["reference"][1]
        for side_ in SIDES:
            for field in OHLC:
                if price(agg[side_][field])!=price(ref[side_][field]):
                    differences.append(side_+"."+field)
        if agg["volume"]!=ref["volume"]:differences.append("volume")
    return {"status":status,"side":side,"stop":case["stop"],"target":case["target"],
            "bracket_start":iso(lo),"bracket_end":iso(hi),
            "overlap_slots":len(overlaps),"missing_overlap":missing_overlap,
            "missing_slots":missing,"all_touch_slots":touches,"overlap_touch_slots":overlap_touches,
            "aggregate_observed":agg,"aggregate_m15_differences":differences,
            "m15_comparison_exact_full_grid":bool(candles and not missing and not differences),
            "zero_open_close":sum(price(q["bid"][f])==price(q["ask"][f]) for q in candles for f in ("o","c"))}

def collect(fetch, cases):
    result=[]
    for c in cases:
        params=params_for(c)
        item={"anchor":c["anchor"],"reason":c["reason"],"request":params}
        try:
            status,raw=fetch(params)
        except Exception:
            item["status"]="TRANSPORT_UNVERIFIED";result.append(item);break
        item["http_status"]=status
        if status!=200:
            item["status"]="HTTP_UNAVAILABLE";result.append(item)
            # No blind retries; stop on authentication, rate limit, redirect or server error.
            if status not in (400,404):break
            continue
        try:
            if len(raw)>MAX_BYTES:raise ValueError("oversize")
            candles=validate(json.loads(raw),params)
            item["response_sha256"]=hashlib.sha256(raw).hexdigest()
            item["candles"]=candles
            item["analysis"]=classify(c,candles,params)
            item["status"]="VALIDATED_S5" if candles else "EMPTY_S5"
        except (ValueError,TypeError,KeyError,ArithmeticError):
            # No HTTP payload or exception is printed or persisted on failure.
            item["status"]="INVALID_HTTP_200";result.append(item);break
        result.append(item)
    return result

def action_gate(env):
    return (env.get("GITHUB_ACTIONS")=="true" and env.get("GITHUB_EVENT_NAME")=="workflow_dispatch"
            and env.get("GITHUB_REF")=="refs/heads/main"
            and env.get("ALGIN_PRACTICE_PROBE_MODE")=="G6_S5")

def run_action(credentials):
    """Called only from explicit manual category12 mode with validated Practice credentials."""
    from operations.forward_supervisor import verify_readonly, EXPECTED_ACCOUNT
    from broker.practice_transport import PRACTICE_API
    import requests
    try:
        if not action_gate(os.environ):raise ValueError("manual main only")
        verify_readonly()
        token=credentials.get("OANDA_API_TOKEN")
        account=credentials.get("OANDA_ACCOUNT_ID")
        if account!=EXPECTED_ACCOUNT or not token:raise ValueError("Practice credentials")
        root=Path(os.environ["RUNNER_TEMP"])
        dest=root/"g6-oanda-s5.json"
        if dest.exists():raise ValueError("output already exists")
        cases=load_cases()
        # Only the historical candle endpoint is constructed, never order/trade paths.
        url=PRACTICE_API+"/accounts/"+account+"/instruments/EUR_USD/candles"
        with requests.Session() as session:
            session.trust_env=False
            session.mount("https://",requests.adapters.HTTPAdapter(max_retries=0))
            def fetch(params):
                with session.get(url,params=params,
                     headers={"Authorization":"Bearer "+token,"Accept":"application/json","Accept-Datetime-Format":"RFC3339"},
                     allow_redirects=False,timeout=(10,25),stream=True) as response:
                    if response.status_code!=200:return response.status_code,b""
                    payload=bytearray()
                    for chunk in response.iter_content(65536):
                        payload.extend(chunk)
                        if len(payload)>MAX_BYTES:raise ValueError("oversize")
                    return response.status_code,bytes(payload)
            rows=collect(fetch,cases)
        valid=sum(q["status"]=="VALIDATED_S5" for q in rows)
        complete_overlap=sum(q["status"]=="VALIDATED_S5" and not q["analysis"]["missing_overlap"] for q in rows)
        result={"schema":1,"source":"OANDA_PRACTICE_V20_S5_MBA_READ_ONLY","source_evidence_sha256":SOURCE_SHA,
                "commit":os.environ.get("GITHUB_SHA"),"run_id":os.environ.get("GITHUB_RUN_ID"),
                "queried_at":iso(datetime.now(timezone.utc)),"expected_cases":8,"attempted_cases":len(rows),
                "validated_cases":valid,"complete_overlap_cases":complete_overlap,"broker_mutations":0,"mt5_tradeability_verified":False,
                "execution_policy_changed":False,"cases":rows}
        encoded=(json.dumps(result,sort_keys=True,indent=2,allow_nan=False)+"\n").encode()
        with dest.open("xb") as f:f.write(encoded)
        print(json.dumps({"status":"G6_S5_ALL_RESPONSES_VALIDATED" if valid==8 else "G6_S5_INCOMPLETE",
                          "attempted":len(rows),"validated":valid,"complete_overlap":complete_overlap,"sha256":hashlib.sha256(encoded).hexdigest(),
                          "broker_mutations":0},sort_keys=True))
        return 0 if valid==8 else 3
    except Exception:
        print(json.dumps({"status":"G6_S5_UNVERIFIED","broker_mutations":0},sort_keys=True))
        return 3
