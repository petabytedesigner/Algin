"""Verify the pinned sanitized pilot receipt; no broker access or raw prices."""
import hashlib
import json
import re
import sys
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

EXPECTED_ARCHIVE = "585b4a31724ed33192776483b7bc0f7265540782787358b3190fe1dc34c32298"
EXPECTED_COMMIT = "452bb7a1c0806289d71fb99aabd8d5e26baeb83a"
EXPECTED_RUN = "49150668445"
START = "2019-01-01T00:00:00Z"
END = "2020-01-01T00:00:00Z"


def require(ok, code):
    if not ok:
        raise SystemExit("VERIFICATION_FAILED: " + code)


def stamp(x):
    return datetime.fromisoformat(x.replace("Z","+00:00"))


def sha(s):
    return isinstance(s,str) and re.fullmatch(r"[0-9a-f]{64}",s) is not None


archive=Path(sys.argv[1]).read_bytes()
require(len(archive)==1781 and hashlib.sha256(archive).hexdigest()==EXPECTED_ARCHIVE, "ARCHIVE_DIGEST")
with zipfile.ZipFile(sys.argv[1]) as z:
    require(z.namelist()==["pilot.json"],"ZIP_MEMBERS")
    require(z.getinfo("pilot.json").file_size < 65536,"RECEIPT_BOUNDED")
    raw=z.read("pilot.json")
r=json.loads(raw)
require(r["code_sha"]==EXPECTED_COMMIT and r["workflow_run_id"]==EXPECTED_RUN,"RUN_IDENTITY")
require(r["instrument"]=="EUR_USD" and r["source"]=="OANDA_PRACTICE_V20_GET"
        and r["price"]=="MBA" and r["granularity"]=="M15"
        and (r["from"],r["to_exclusive"])==(START,END),"SCOPE")
require(r["status"]=="ACQUIRED_UNCERTIFIED" and all(r[k] is False for k in
        ("broker_writes","news_used","data_certified","backtest_permitted","broker_tradeability_verified")),
        "AUTHORITY")
pages=r["pages"]
require(len(pages)==9 and r["pages_fetched"]==9 and r["pages_reused"]==0, "PAGE_COUNTS")
cursor=stamp(START)
page_rows=0
for p in pages:
    a,b=stamp(p["from"]),stamp(p["to_exclusive"])
    require(a==cursor and a<b and b-a<=timedelta(minutes=4000*15),"PAGINATION")
    require(p["instrument"]=="EUR_USD" and p["granularity"]=="M15" and p["price"]=="MBA"
            and p["smooth"] is False and p["include_first"] is True and p["units"]==1,"PAGE_POLICY")
    require(sha(p["sha256"]) and 0<p["bytes"]<=20*1024*1024
            and 0<=p["rows"]<=int((b-a)/timedelta(minutes=15))
            and 1<=p["attempts"]<=3,"PAGE_RECEIPT")
    page_rows+=p["rows"]
    cursor=b
require(cursor==stamp(END),"HORIZON")
p=r["parquet"]
require(p["rows"]==page_rows==24838 and sha(p["sha256"]) and sha(p["logical_sha256"])
        and p["bytes"]>0 and len(p["columns"])==17 and p["price_type"]=="decimal128(20, 10)","PARQUET RECEIPT")
c=r["coverage"]
t=c["total"]
require(t["requested_slots"]==35040 and t["received"]==page_rows and
        t["missing"]==t["requested_slots"]-t["received"] and
        t["missing"]==t["missing_nominal_week_closed"]+t["missing_nominal_week_open"],
        "COVERAGE_TOTAL")
require(sorted(c["months"])==[f"2019-{m:02d}" for m in range(1,13)]
        and list(c["years"])==["2019"],"COVERAGE_PERIODS")
for key in t:
    require(sum(m[key] for m in c["months"].values())==t[key]==c["years"]["2019"][key],
            "COVERAGE_RECONCILIATION")
require(c["holiday_verification"]=="NOT_PERFORMED" and
        c["week_open_missing_not_auto_repaired"] is True,"GAP_SCOPE")
print("RECEIPT_VERIFIED_ONLY raw and Parquet bytes not retained")
print("RECEIPT_SHA256",hashlib.sha256(raw).hexdigest())
print("AGGREGATE_RECEIPT",json.dumps(r,sort_keys=True,separators=(",",":")))
