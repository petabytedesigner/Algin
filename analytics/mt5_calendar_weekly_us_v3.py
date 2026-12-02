"""Research-only EIA/DOL weekly-release UTC references; no trading permission."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import time as pacing
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler
from zoneinfo import ZoneInfo

from analytics.mt5_calendar_release_family_v2 import validate_frozen, clock

V2_SHA = "779afd1b7f6af1df78c4b44b19e170c30698cee98a25f86ff532f66826c124ab"
RAW_SHA = "a9b48206cad34e049822dcb7ebdb36b390d8332eb1f2a90c8c9defc90968e8e9"
START, END = date(2023, 1, 1), date(2026, 11, 1)
DOL = ("USD", "840140001", "initial-jobless-claims")
EIA = ("USD", "840200001", "eia-crude-oil-stocks-change")
EIA_ARCHIVE = "https://www.eia.gov/petroleum/supply/weekly/archive/"
EIA_SCHEDULE = "https://www.eia.gov/petroleum/supply/weekly/schedule.php"
EIA_DELAY = "https://www.eia.gov/pressroom/releases/press545.php"
ALFRED = "https://alfred.stlouisfed.org/release/downloaddates?ff=txt&rid=180"
NY = ZoneInfo("America/New_York")
LIMIT = 8_000_000

def digest(b):
    return sha256(b).hexdigest()

def key(r):
    return r["source_currency"], r["event_id"], r["event_code"]

def read_inputs(raw_path, v1_path, v2_path):
    raw, v1, v2 = (p.read_bytes() for p in (raw_path, v1_path, v2_path))
    original = validate_frozen(raw, v1)
    if digest(v2) != V2_SHA:
        raise ValueError("V2 hash mismatch")
    rows = [json.loads(x) for x in v2.splitlines()]
    if len(rows) != len(original):
        raise ValueError("V2 row count mismatch")
    for a,b in zip(original, rows):
        if a["value_id"] != b["value_id"] or (a["reference_utc"] is not None and a != b):
            raise ValueError("V1 reference changed")
        for k in ("schema_version","year","quarter","month","source_currency","value_id",
                  "event_id","server_time","importance_code","time_mode_code","event_code","event_name"):
            if a[k] != b[k]:
                raise ValueError("raw field changed")
        if b["historical_news_filter_permitted"] is not False or b["actual_release_and_as_known_then_certified"] is not False:
            raise ValueError("unexpected authorization")
    return rows

def targets(rows, family):
    return [r for r in rows if key(r)==family and r["importance_code"]=="3" and r["reference_utc"] is None]

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def fetch(url, path, expected):
    """Bounded single GET; preserve successes; never retry rate-limited sources."""
    try:
        with build_opener(NoRedirect()).open(Request(url, headers={
            "User-Agent":"ALGIN historical research audit; read-only",
            "Accept":"application/pdf" if expected=="pdf" else "text/html,text/plain"
        }), timeout=15) as res:
            data = res.read(LIMIT+1)
            if res.status!=200 or not 0<len(data)<=LIMIT:
                return "INVALID_SIZE_OR_STATUS"
            if expected=="pdf" and not data.startswith(b"%PDF-"):
                return "NOT_PDF"
            if expected=="html" and res.headers.get_content_type()!="text/html":
                return "NOT_HTML"
            if expected=="text" and res.headers.get_content_type()!="text/plain":
                return "NOT_TEXT"
            path.write_bytes(data)
            return "OK"
    except HTTPError as e:
        return "HTTP_"+str(e.code)
    except (URLError, TimeoutError, OSError):
        return "NETWORK_ERROR"

def dol_url(day):
    return f"https://oui.doleta.gov/press/{day.year}/{day:%m%d%y}.pdf"

def collect_dol(rows, year, out):
    out.mkdir(parents=True,exist_ok=False)
    days = sorted({clock(r["server_time"]).date() for r in targets(rows,DOL) if clock(r["server_time"]).year==year})
    results = {}
    stopped=False
    for day in days:
        status = "SOURCE_RATE_LIMITED" if stopped else fetch(dol_url(day),out/(day.isoformat()+".pdf"),"pdf")
        results[day.isoformat()] = status
        if status=="HTTP_429":
            stopped=True
        if not stopped:
            pacing.sleep(1)
    (out/"collection.json").write_text(json.dumps(results,sort_keys=True,indent=2)+"\n")
    print(year,dict(Counter(results.values())))

def collect_eia(out):
    out.mkdir(parents=True,exist_ok=False)
    results={}
    for name,url,kind in [("archive.html",EIA_ARCHIVE,"html"),("schedule.html",EIA_SCHEDULE,"html"),
                          ("delay.html",EIA_DELAY,"html"),("alfred.txt",ALFRED,"text")]:
        results[name]=fetch(url,out/name,kind)
        pacing.sleep(1)
    (out/"collection.json").write_text(json.dumps(results,sort_keys=True,indent=2)+"\n")
    print(results)

class HTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[]; self.text=[]; self.rows=[]; self.row=None; self.cell=None
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            self.links.append(dict(attrs).get("href",""))
        elif tag=="tr":
            self.row=[]
        elif tag in ("td","th") and self.row is not None:
            self.cell=[]
    def handle_data(self,d):
        self.text.append(d)
        if self.cell is not None:
            self.cell.append(d)
    def handle_endtag(self,tag):
        if tag in ("td","th") and self.cell is not None:
            self.row.append(" ".join(" ".join(self.cell).split()))
            self.cell=None
        elif tag=="tr" and self.row is not None:
            self.rows.append(self.row); self.row=None

def html(data):
    p=HTML(); p.feed(data.decode("utf-8",errors="strict")); return p

def eia_dates(data):
    p=html(data)
    if "Weekly Petroleum Status Report Archives" not in " ".join(p.text):
        raise ValueError("EIA archive identity missing")
    dates=set()
    for href in p.links:
        m=re.search(r"(?:^|/)(20\d\d)/(20\d\d_\d\d_\d\d)/wpsr_(20\d\d_\d\d_\d\d)\.php(?:$|[?#])",href)
        if m and m[2]==m[3] and m[1]==m[2][:4]:
            day=date.fromisoformat(m[2].replace("_","-"))
            if START<=day<END:
                dates.add(day)
    if len(dates)<150:
        raise ValueError("EIA archive inventory incomplete or format changed")
    return dates

def eia_schedule(data):
    p=html(data)
    text=" ".join(" ".join(p.text).split()).lower()
    if "10:30 a.m. eastern time on wednesday" not in text or "all times are eastern" not in text:
        raise ValueError("EIA standard schedule changed")
    exceptions={}
    for row in p.rows:
        if len(row)!=5:
            continue
        try:
            day=datetime.strptime(row[1],"%B %d, %Y").date()
        except ValueError:
            continue
        if not START<=day<END:
            continue
        if row[2].lower()!=day.strftime("%A").lower():
            raise ValueError("EIA exception weekday mismatch")
        t=datetime.strptime(row[3].upper().replace(".",""),"%I:%M %p").time()
        if day in exceptions:
            raise ValueError("EIA duplicate exception")
        exceptions[day]=t
    return exceptions

def dol_clock(text, day):
    text=" ".join(text.split())
    if "UNEMPLOYMENT INSURANCE WEEKLY CLAIMS" not in text.upper():
        raise ValueError("DOL report identity missing")
    m=re.search(r"EMBARGOED\s+UNTIL\s+(\d{1,2}:\d{2})\s*A\.?\s*M\.?\s*\(Eastern\)\s*([A-Za-z]+),?\s+([A-Za-z]+\s+\d{1,2},\s+\d{4})",text,re.I)
    if not m:
        raise ValueError("DOL embargo header unavailable")
    d=datetime.strptime(m[3],"%B %d, %Y").date()
    if d!=day or m[2].lower()!=day.strftime("%A").lower():
        raise ValueError("DOL embargo date mismatch")
    return datetime.strptime(m[1]+" AM","%I:%M %p").time()

def utc_at(day,t):
    return datetime.combine(day,t,NY).astimezone(timezone.utc)

def reference(r, at, kind, url, sha, **extra):
    delta=int((clock(r["server_time"])-at.replace(tzinfo=None)).total_seconds())
    if r["time_mode_code"]!="0" or delta not in (0,3600,7200):
        return None
    return dict(reference_utc=at.isoformat().replace("+00:00","Z"),reference_kind=kind,
                source=url,source_sha256=sha,observed_offset_seconds=delta,
                actual_release_and_as_known_then_certified=False,historical_news_filter_permitted=False,**extra)

def release_reference(r, dates, exceptions, archive, schedule, delayed):
    day=clock(r["server_time"]).date()
    if day in delayed:
        return None,"OFFICIAL_RELEASE_POSTPONED"
    if day not in dates:
        return None,"DATE_NOT_IN_EIA_ARCHIVE"
    if day in exceptions:
        t=exceptions[day]
    elif day.weekday()==2:
        t=time(10,30)
    else:
        return None,"HISTORICAL_EXCEPTION_CLOCK_UNPROVEN"
    result=reference(r,utc_at(day,t),"EIA_ARCHIVE_SCHEDULE_CANDIDATE",EIA_ARCHIVE,digest(archive),
                     schedule_source=EIA_SCHEDULE,schedule_source_sha256=digest(schedule),
                     timing_basis="ARCHIVE_DATE_PLUS_STANDARD_OR_EXPLICIT_EXCEPTION_SCHEDULE")
    return result,"MATCH" if result else "CLOCK_DISAGREEMENT"

def audit(rows, source, out):
    out.mkdir(parents=True,exist_ok=False)
    eia_dir=source/"eia"
    eia_status=json.loads((eia_dir/"collection.json").read_text())
    archive=(eia_dir/"archive.html").read_bytes() if eia_status["archive.html"]=="OK" else None
    schedule=(eia_dir/"schedule.html").read_bytes() if eia_status["schedule.html"]=="OK" else None
    dates=eia_dates(archive) if archive else set()
    exceptions=eia_schedule(schedule) if schedule else {}
    delayed=set()
    if eia_status["delay.html"]=="OK":
        text=" ".join(" ".join(html((eia_dir/"delay.html").read_bytes()).text).split()).lower()
        if "november 8" in text and "november 15" in text and "delay" in text:
            delayed.add(date(2023,11,8))
    # Even absent the separately fetched press release, never infer a date
    # missing in the archive. ALFRED is only a supplementary revision inventory.
    alfred=set()
    if eia_status["alfred.txt"]=="OK":
        data=(eia_dir/"alfred.txt").read_text()
        if "Unemployment Insurance Weekly Claims Report" in data and "Release Dates:" in data:
            alfred={date.fromisoformat(s) for s in re.findall(r"(?m)^(\d{4}-\d{2}-\d{2})\s*$",data)
                    if START<=date.fromisoformat(s)<END}
    groups=Counter((key(r),clock(r["server_time"]).date()) for r in rows)
    dol_status={}
    for year in range(2023,2027):
        folder=source/f"dol-{year}"
        dol_status.update(json.loads((folder/"collection.json").read_text()))
    result=[]; observations=[]; additions=Counter()
    for original in rows:
        r=dict(original)
        if key(r) in (DOL,EIA) and r["importance_code"]=="3" and r["reference_utc"] is None:
            day=clock(r["server_time"]).date()
            new=None; detail="DUPLICATE_IDENTITY_DAY"
            if groups[(key(r),day)]==1:
                if key(r)==EIA:
                    if archive is None or schedule is None:
                        detail="EIA_SOURCE_UNAVAILABLE"
                    else:
                        new,detail=release_reference(r,dates,exceptions,archive,schedule,delayed)
                else:
                    detail=dol_status.get(day.isoformat(),"NOT_COLLECTED")
                    if detail=="OK":
                        pdf=source/f"dol-{day.year}"/(day.isoformat()+".pdf")
                        blob=pdf.read_bytes()
                        try:
                            text=subprocess.run(["pdftotext","-f","1","-l","1","-layout",str(pdf),"-"],
                                                capture_output=True,check=True,timeout=10).stdout.decode("utf-8")
                            t=dol_clock(text,day)
                            new=reference(r,utc_at(day,t),"DOL_EMBARGO_REFERENCE",dol_url(day),digest(blob),
                                          timing_basis="DATE_SPECIFIC_OFFICIAL_EMBARGO_NOT_ACTUAL")
                            detail="MATCH" if new else "CLOCK_DISAGREEMENT"
                        except (ValueError,UnicodeError,subprocess.SubprocessError):
                            detail="DOL_HEADER_UNVERIFIED"
            if new:
                r.update(new); additions[new["reference_kind"]]+=1
            observations.append(dict(value_id=r["value_id"],family=r["event_code"],day=day.isoformat(),
                                     server_time=r["server_time"],status=detail,reference_utc=r["reference_utc"]))
        result.append(r)
    p=out/"mt5-utc-reference-ledger-v3.jsonl"
    with p.open("x",encoding="utf-8") as f:
        for row in result:
            f.write(json.dumps(row,sort_keys=True,ensure_ascii=True)+"\n")
    for old,new in zip(rows,result):
        if old["reference_utc"] is not None and old!=new:
            raise ValueError("prior reference altered")
        if any(new[k]!=old[k] for k in ("value_id","event_id","event_code","server_time","time_mode_code","importance_code","source_currency")):
            raise ValueError("raw identity altered")
    eia_mt5={clock(r["server_time"]).date() for r in rows if key(r)==EIA}
    dol_mt5={clock(r["server_time"]).date() for r in rows if key(r)==DOL}
    summary=dict(schema="ALGIN_MT5_UTC_REFERENCE_LEDGER_V3",research_only=True,
                 raw_sha256=RAW_SHA,prior_ledger_sha256=V2_SHA,ledger_sha256=digest(p.read_bytes()),
                 original_rows=len(result),additions=dict(additions),
                 target_counts=dict(Counter(o["family"] for o in observations)),
                 outcomes_by_family={f:dict(Counter(o["status"] for o in observations if o["family"]==f))
                                     for f in (DOL[2],EIA[2])},
                 eia_archive_dates=len(dates),eia_archive_dates_absent_from_mt5=sorted(map(str,dates-eia_mt5)),
                 eia_mt5_dates_not_in_archive=sorted(map(str,eia_mt5-dates)) if archive else None,
                 alfred_revision_dates_without_mt5=sorted(map(str,alfred-dol_mt5)) if alfred else None,
                 alfred_is_not_primary_release_proof=True,
                 high_impact_without_reference=sum(r["importance_code"]=="3" and r["reference_utc"] is None for r in result),
                 high_impact_reference_kind_counts=dict(Counter(r["reference_kind"] for r in result if r["importance_code"]=="3")),
                 source_collection_status=eia_status,point_in_time_calendar_attested=False,
                 historical_news_filter_permitted=False,backtest_permitted=False)
    (out/"summary.json").write_text(json.dumps(summary,indent=2,sort_keys=True)+"\n")
    (out/"weekly-observations.json").write_text(json.dumps(observations,indent=2,sort_keys=True)+"\n")
    print(json.dumps(summary,sort_keys=True))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("dol","eia","audit"))
    p.add_argument("--raw",type=Path); p.add_argument("--v1",type=Path);p.add_argument("--v2",type=Path)
    p.add_argument("--year",type=int,choices=range(2023,2027))
    p.add_argument("--source",type=Path);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    if a.mode=="eia":
        collect_eia(a.out);return
    rows=read_inputs(a.raw,a.v1,a.v2)
    if a.mode=="dol":
        collect_dol(rows,a.year,a.out)
    else:
        audit(rows,a.source,a.out)

if __name__=="__main__":
    main()
