"""Offline calendar snapshot parser. No network, no JavaScript execution."""
import argparse
import csv
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
from zoneinfo import ZoneInfo
import zipfile

STATE = re.compile(r"window\.calendarComponentStates\[\d+\]\s*=\s*\{\s*days\s*:\s*")
ZONE = re.compile(r"'User Timezone'\s*:\s*'([A-Za-z0-9_+./-]+)'")
LIMIT = 8_000_000
UTC = timezone.utc


def parse_page(blob):
    text = blob.decode('utf-8-sig')
    states = [json.JSONDecoder().raw_decode(text[m.end():])[0] for m in STATE.finditer(text)]
    if not states:
        raise ValueError('calendar state missing')
    if any(s != states[0] for s in states[1:]):
        raise ValueError('conflicting calendar states in page')
    zones = set(ZONE.findall(text))
    if len(zones) != 1:
        raise ValueError('page timezone missing or ambiguous')
    zone = ZoneInfo(zones.pop())
    days = states[0]
    if not isinstance(days, list):
        raise ValueError('unexpected calendar schema')
    out, coverage = [], set()
    for day in days:
        if type(day['dateline']) is not int:
            raise ValueError('invalid day timestamp')
        day_date = datetime.fromtimestamp(day['dateline'], UTC).astimezone(zone).date()
        coverage.add(day_date.isoformat())
        for e in day['events']:
            if type(e['id']) is not int or type(e['ebaseId']) is not int or type(e['dateline']) is not int or type(e['timeMasked']) is not bool:
                raise ValueError('invalid event schema')
            local_date = datetime.strptime(e['date'], '%b %d, %Y').date()
            if local_date != day_date:
                raise ValueError('event date differs from calendar day')
            at = datetime.fromtimestamp(e['dateline'], UTC)
            status = 'MASKED' if e['timeMasked'] else 'REPORTED_CLOCK'
            if not e['timeMasked']:
                local = at.astimezone(zone)
                try:
                    shown = datetime.strptime(e['timeLabel'].strip().upper(), '%I:%M%p').time()
                except ValueError:
                    try:
                        shown = datetime.strptime(e['timeLabel'].strip(), '%H:%M').time()
                    except ValueError:
                        shown = None
                if shown is None or local.date() != local_date or (local.hour, local.minute) != (shown.hour, shown.minute):
                    status = 'CLOCK_CONFLICT'
            out.append(dict(event_id=e['id'], family_id=e['ebaseId'], event_name=e['name'], currency=e['currency'], country=e['country'], impact=e['impactName'], local_date=local_date.isoformat(), displayed_time=e['timeLabel'], reported_epoch=e['dateline'], time_status=status, utc_time=at.isoformat().replace('+00:00','Z') if status == 'REPORTED_CLOCK' else ''))
    return out, coverage, str(zone), len(states)


def pages(path):
    if path.suffix.lower() == '.html':
        if path.stat().st_size > LIMIT: raise ValueError('HTML exceeds limit')
        yield path.name, path.read_bytes()
        return
    with zipfile.ZipFile(path) as z:
        seen = set(); total = 0
        for info in z.infolist():
            parts = PurePosixPath(info.filename).parts
            if info.is_dir() or not info.filename.lower().endswith('.html') or 'external' in parts or 'calendar' not in parts:
                continue
            if info.filename in seen: raise ValueError('duplicate ZIP member name')
            seen.add(info.filename)
            total += info.file_size
            if info.file_size > LIMIT or total > 150_000_000 or len(seen) > 1000:
                raise ValueError('ZIP safety limit')
            with z.open(info) as f: data = f.read(LIMIT+1)
            if len(data) > LIMIT: raise ValueError('expanded HTML exceeds limit')
            yield info.filename, data


def scan(paths, start, end):
    records, conflicts, coverage, inventory = {}, set(), set(), []
    observations = states = 0
    for path in paths:
        for name, blob in pages(path):
            rows, days, zone, state_count = parse_page(blob)
            states += state_count; observations += len(rows); coverage.update(days)
            inventory.append(dict(input=path.name, page=name, sha256=sha256(blob).hexdigest(), timezone=zone, days=len(days), rows=len(rows), repeated_states=state_count))
            for row in rows:
                key = row['event_id']
                if key in records and records[key] != row: conflicts.add(key)
                else: records[key] = row
    if not inventory: raise ValueError('no calendar HTML found')
    valid = [r for k,r in sorted(records.items()) if k not in conflicts]
    selected = [r for r in valid if ((start <= datetime.fromisoformat(r['utc_time'].replace('Z','+00:00')).date() < end) if r['utc_time'] else (start <= date.fromisoformat(r['local_date']) < end))]
    requested = {(start+timedelta(days=i)).isoformat() for i in range((end-start).days)}
    covered = requested & coverage
    report = dict(pages=len(inventory), embedded_states=states, observations=observations, unique_ids=len(records), duplicate_observations=observations-len(records), conflicting_ids=len(conflicts), unique_nonconflicting=len(valid), all_status_counts=dict(Counter(r['time_status'] for r in valid)), all_impact_counts=dict(Counter(r['impact'] for r in valid)), local_day_first=min(coverage) if coverage else None, local_day_last=max(coverage) if coverage else None, requested_start=str(start), requested_end_exclusive=str(end), requested_days=len(requested), observed_requested_local_days=len(covered), missing_requested_local_days=sorted(requested-covered), selected_events=len(selected), selected_status_counts=dict(Counter(r['time_status'] for r in selected)), research_only=True, completeness_certified=False, historical_news_filter_permitted=False, notes='Local-day inventory is not proof of complete event coverage. Masked and conflicting clocks are not UTC references.')
    return selected, report, inventory


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('inputs', nargs='+', type=Path)
    p.add_argument('--start',type=date.fromisoformat,default=date(2023,1,1))
    p.add_argument('--end',type=date.fromisoformat,default=date(2026,11,1),help='exclusive UTC end date')
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--export',action='store_true',help='write private local CSV only when authorized')
    a=p.parse_args()
    if not 0 < (a.end-a.start).days <= 3660: p.error('invalid interval')
    rows,report,inventory=scan(a.inputs,a.start,a.end)
    a.out.mkdir(parents=True,exist_ok=False)
    for name,obj in [('report.json',report),('page_manifest.json',inventory)]:
        (a.out/name).write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    if a.export:
        fields=['event_id','family_id','event_name','currency','country','impact','local_date','displayed_time','reported_epoch','time_status','utc_time']
        with (a.out/'calendar_utc.csv').open('x',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)
    print(json.dumps({k:v for k,v in report.items() if k!='missing_requested_local_days'},indent=2))

if __name__=='__main__': main()
