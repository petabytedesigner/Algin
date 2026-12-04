"""Offline MT5/FF clock comparison. Research-only; no broker or trading access."""
import argparse, csv, io, json, re, unicodedata, zipfile
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path, PurePosixPath
from forexfactory_offline import parse_page

UTC=timezone.utc
START=date(2023,1,1); END=date(2026,11,1)
V3_SHA='cbe6bd13c44acd82eb049d47eb59bd1f560ab8ae001e2ff1dcdfa8ddf882800c'
RAW_SHA='a9b48206cad34e049822dcb7ebdb36b390d8332eb1f2a90c8c9defc90968e8e9'
PATCH_ZIP_SHA='6c3c73ea9eaba0b2a50a1263c1cd77dc91db7a74865bb5a6e94d67dbdb9833cd'
COUNTRIES={'840':'US','999':'EZ','276':'GE','250':'FR','380':'IT','724':'SP'}
# Exact MT5 family ID -> FF family IDs. Multi-ID families retain release stages
# separately on the FF side; ambiguous dates are never assigned.
MAP={
 '999010029':(832,), '840500001':(552,553), '840500002':(583,584),
 '840040001':(252,), '840040002':(255,), '840040003':(253,),
 '840220014':(519,), '840220015':(540,), '840020008':(231,),
 '840020010':(102,), '840020011':(112,), '840020013':(349,),
 '840190001':(75,), '840070001':(325,), '840510001':(189,),
 '840180002':(208,), '840120001':(232,), '840050022':(717,),
 '840200001':(10,), '276010008':(38,77), '840050021':(731,),
 '840030021':(578,), '840140001':(11,), '999010003':(7,),
 '840010007':(2,27,28), '840010001':(85,),
 '999010007':(12,), '999030013':(166,168), '840030001':(86,),
 '840030005':(78,), '840030006':(79,), '840030007':(884,),
 '840030015':(56,), '840030016':(66,), '840030018':(159,),
 '840050002':(4,), '840050014':(1,), '840050018':(512,),
}
# No generic CPI / core PCE y/y / GDP sales alias: those are different metrics.
OBSERVED_OFFSETS=(0,3600,7200)
NEAR_TOLERANCE_SECONDS=300  # research candidate, not timestamp correction
KNOWN_CONFLICTS={('840200001',date(2023,11,8)),('840200001',date(2025,12,24)),('840200001',date(2025,12,30))}

def digest(b): return sha256(b).hexdigest()
def norm(s): return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())
def clock(s): return datetime.strptime(s,'%Y.%m.%d %H:%M:%S').replace(tzinfo=UTC)
def utc(s):
    t=datetime.fromisoformat(s.replace('Z','+00:00'))
    if t.utcoffset()!=timedelta(0): raise ValueError('expected UTC')
    return t

def iso(t): return t.isoformat().replace('+00:00','Z')
def load_ff(paths):
    records={}; days=set(); manifest=[]
    expected_hashes={"Websites.zip":"59673d7643fb5cea3726f78fa3d1bece74b36412c69b9131fee1455062eb5bab","www.forexfactory.com.zip":"3684db85c872cd9d750f95fe6c5bb249211fa28d7c8d45f791ba6c3767fe30ed"}
    if {p.name:digest(p.read_bytes()) for p in paths}!=expected_hashes or len(paths)!=2: raise ValueError("FF source digest mismatch")
    for path in paths:
        with zipfile.ZipFile(path) as z:
            seen=set(); total=0
            for info in z.infolist():
                p=PurePosixPath(info.filename)
                if info.is_dir() or p.parent.name!='www.forexfactory.com' or not re.fullmatch(r'calendar[0-9a-f]*\.html',p.name): continue
                if info.filename in seen: raise ValueError('duplicate ZIP member')
                seen.add(info.filename); total+=info.file_size
                if info.file_size>8_000_000 or total>150_000_000 or len(seen)>100: raise ValueError('archive limit')
                with z.open(info) as f: b=f.read(8_000_001)
                if len(b)>8_000_000: raise ValueError('page limit')
                page_hash=digest(b)
                rows,cover,zone,states=parse_page(b)
                manifest.append({'archive':path.name,'page':info.filename,'sha256':page_hash,'days':len(cover),'rows':len(rows),'zone':zone,'states':states})
                days.update(cover)
                for r in rows:
                    k=r['event_id']; entry={**r,'page_sha256':page_hash}
                    if k in records:
                        if any(records[k][x]!=v for x,v in r.items()): raise ValueError('conflicting FF ID')
                    else: records[k]=entry
    expected={(START+timedelta(days=i)).isoformat() for i in range((END-START).days)}
    if days!=expected or len(manifest)!=46 or len(records)!=19093: raise ValueError('FF frozen inventory mismatch')
    return list(records.values()),manifest

def load_inputs(raw_path,v3_path,patch_path):
    raw=raw_path.read_bytes(); v3=v3_path.read_bytes(); patch=patch_path.read_bytes()
    if (digest(raw),digest(v3),digest(patch))!=(RAW_SHA,V3_SHA,PATCH_ZIP_SHA): raise ValueError('frozen input hash mismatch')
    rows=[json.loads(l) for l in v3.splitlines()]; orig=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
    by={r['value_id']:r for r in orig}
    if len(rows)!=26518 or len(orig)!=26518 or len(by)!=26518 or len({r['value_id'] for r in rows})!=26518: raise ValueError('MT5 inventory mismatch')
    for r in rows:
        if any(r.get(k)!=v for k,v in by[r['value_id']].items()): raise ValueError('original field changed')
        if r['historical_news_filter_permitted'] is not False or r['actual_release_and_as_known_then_certified'] is not False: raise ValueError('unexpected permission')
    with zipfile.ZipFile(io.BytesIO(patch)) as z: prior=[json.loads(l) for l in z.read('candidate-references.jsonl').splitlines()]
    pd={r['value_id']:r for r in prior}
    if len(prior)!=96 or len(pd)!=96: raise ValueError('prior patch inventory mismatch')
    for r in rows:
        if r['value_id'] in pd and (r['reference_utc'] or r['importance_code']!='3' or pd[r['value_id']]['historical_news_filter_permitted'] is not False): raise ValueError('unexpected prior patch')
    if not set(pd)<=set(by): raise ValueError('unknown prior value ID')
    return rows,pd

def family_map(rows,ff):
    left=defaultdict(set); right=defaultdict(set); identity={}; ff_identity={}
    for r in rows:
        k=(r['source_currency'],COUNTRIES.get(r['event_id'][:3]),norm(r['event_name']))
        left[k].add(r['event_id']); identity[r['event_id']]=k[:2]
    for r in ff:
        k=(r['currency'],r['country'],norm(r['event_name'])); right[k].add(r['family_id']); ff_identity.setdefault(r['family_id'],set()).add(k[:2])
    out={k:tuple(v) for k,v in MAP.items() if k in identity}
    for k,ids in out.items():
        if any(ff_identity.get(i)!={identity[k]} for i in ids): raise ValueError('country/currency mapping mismatch '+k)
    used={i for v in out.values() for i in v}
    # Unique exact label + country, only where both family IDs are unique and
    # the FF family is not already explicitly assigned elsewhere.
    proposals=defaultdict(set)
    for k,ids in left.items():
        if len(ids)==1 and len(right.get(k,()))==1:
            m=next(iter(ids)); f=next(iter(right[k]));
            if m not in out and f not in used: proposals[m].add(f)
    claim=Counter(f for s in proposals.values() for f in s)
    for m,s in proposals.items():
        if len(s)==1 and claim[next(iter(s))]==1: out[m]=tuple(s)
    return out

def timing_policy(row, final_status, chosen, ff_time, unique_clock):
    """Explicit retrospective model windows, not point-in-time evidence.

    Assumed offsets are sensitivity scenarios only. The outer interval includes
    all three modeled offsets and a unique competing FF clock if present.
    Nonexact events use the union of the modeled UTC calendar days.
    """
    if row['importance_code']!='3': return ('OUTSIDE_HIGH_IMPACT_FILTER_SCOPE',None,None,[])
    t=clock(row['server_time']); pad=timedelta(minutes=30)
    if row['time_mode_code']!='0':
        start=t.replace(hour=0,minute=0,second=0,microsecond=0)-timedelta(hours=2)
        end=t.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=1)
        return ('NONEXACT_MODELED_FULL_DAY',iso(start-pad),iso(end+pad),[])
    if chosen and 'CONFLICT' not in final_status and final_status!='NEW_FF_CLOCK_CANDIDATE_NEAR_OFFSET':
        at=utc(chosen)
        return ('REFERENCE_CLOCK_RETROSPECTIVE',iso(at-pad),iso(at+pad),[iso(at)])
    possibilities={t-timedelta(seconds=d) for d in OBSERVED_OFFSETS}
    if chosen: possibilities.add(utc(chosen))
    if unique_clock and ff_time: possibilities.add(utc(ff_time))
    return ('MODELED_OFFSET_UNCERTAINTY',iso(min(possibilities)-pad),iso(max(possibilities)+pad),[iso(x) for x in sorted(possibilities)])

def comparison(rows, ff, prior, fmap):
    index=defaultdict(list); groups=Counter(); proposed={}; claims=Counter()
    for f in ff: index[(f['family_id'],date.fromisoformat(f['local_date']))].append(f)
    for r in rows: groups[(r['event_id'],clock(r['server_time']).date())]+=1
    for r in rows:
        ident=r['value_id']; at=clock(r['server_time']); day=at.date(); ids=fmap.get(r['event_id']); status='NO_FAMILY_MAPPING'; f=None
        if r['time_mode_code']!='0': status='NONEXACT_MT5'
        elif (r['event_id'],day) in KNOWN_CONFLICTS: status='KNOWN_SOURCE_CONFLICT'
        elif ids:
            same=[x for i in ids for x in index.get((i,day),())]
            # Only accept an adjacent local day at a UTC boundary if the
            # observed delta is consistent with one of the observed offsets.
            adjacent=[x for i in ids for d in (-1,1) for x in index.get((i,day+timedelta(days=d)),()) if x['utc_time'] and min(abs((at-utc(x['utc_time'])).total_seconds()-off) for off in OBSERVED_OFFSETS)<=NEAR_TOLERANCE_SECONDS]
            matches=same+adjacent
            if groups[(r['event_id'],day)]!=1: status='AMBIGUOUS_MT5_DAY'
            elif len(matches)>1: status='AMBIGUOUS_FF_DAY'
            elif not matches: status='NO_FF_EVENT_ON_DATE'
            elif matches[0]['time_status']!='REPORTED_CLOCK': status='MASKED_FF_CLOCK'
            else:
                f=matches[0]; status='UNIQUE_IDENTITY_DATE'; claims[f['event_id']]+=1
        proposed[ident]=(status,f)
    counts=Counter(); high=Counter(); offsets=Counter(); anchor=Counter(); family=defaultdict(Counter); results=[]; disagreements=[]
    for r in rows:
        ident=r['value_id']; status,f=proposed[ident]; at=clock(r['server_time']); p=prior.get(ident); old=r['reference_utc']; old_kind=r['reference_kind']; new=None
        ff_time=f['utc_time'] if f else None
        delta=int((at-utc(ff_time)).total_seconds()) if ff_time else None
        if f and claims[f['event_id']]>1: status='SHARED_FF_ID_AMBIGUOUS'
        if status=='UNIQUE_IDENTITY_DATE' and delta not in OBSERVED_OFFSETS:
            status='UNIQUE_NEAR_OBSERVED_OFFSET' if min(abs(delta-o) for o in OBSERVED_OFFSETS)<=NEAR_TOLERANCE_SECONDS else 'CLOCK_OFFSET_OUTSIDE_OBSERVED_SET'
        if old and f and status not in ('SHARED_FF_ID_AMBIGUOUS',):
            agreement=utc(old)==utc(ff_time)
            if old_kind.startswith('DIRECT_') or old_kind=='DOL_EMBARGO_REFERENCE': anchor[(at.year,'AGREE' if agreement else 'DISAGREE')]+=1
            if not agreement: disagreements.append({'value_id':ident,'prior_utc':old,'ff_utc':ff_time,'prior_kind':old_kind,'event_code':r['event_code']})
        if old:
            final_status='PRIOR_REFERENCE_CONFLICT' if f and status!='SHARED_FF_ID_AMBIGUOUS' and utc(old)!=utc(ff_time) else 'PRIOR_REFERENCE_RETAINED'
            new=old
        elif p:
            new=p['reference_utc']; final_status='PRIOR_FF_CANDIDATE_RETAINED'
            if f and status!='SHARED_FF_ID_AMBIGUOUS':
                final_status='PRIOR_FF_CANDIDATE_AGREES' if utc(new)==utc(ff_time) else 'PRIOR_FF_CANDIDATE_CONFLICT'
        elif status in ('UNIQUE_IDENTITY_DATE','UNIQUE_NEAR_OBSERVED_OFFSET'):
            new=ff_time; final_status='NEW_FF_CLOCK_CANDIDATE' if status=='UNIQUE_IDENTITY_DATE' else 'NEW_FF_CLOCK_CANDIDATE_NEAR_OFFSET'; offsets[(r['importance_code'],delta)]+=1
        else: final_status=status
        # Existing reference and source metadata remain intact. No implicit permission.
        # Unresolved clock is not a fabricated timestamp; strict scenario is
        # intentionally blocked for unresolved HIGH events pending policy review.
        out={**r,'prior_ff_candidate':p,'ff_comparison_status':status,'ff_event_id':f['event_id'] if f else None,'ff_family_id':f['family_id'] if f else None,'ff_reported_utc':ff_time,'ff_page_sha256':f['page_sha256'] if f else None,'ff_observed_offset_seconds':delta,'normalized_utc_candidate':new,'normalization_status':final_status,'research_only':True,'historical_news_filter_permitted':False}
        policy, lo, hi, times=timing_policy(r,final_status,new,ff_time,f is not None and status!='SHARED_FF_ID_AMBIGUOUS')
        out.update(retrospective_timing_policy=policy,modeled_block_start_utc=lo,modeled_block_end_utc=hi,modeled_event_times_utc=times)
        if r['importance_code']=='3':
            high[final_status]+=1; family[r['event_code']][final_status]+=1
        counts[final_status]+=1; results.append(out)
    report={'rows':len(rows),'high_impact':sum(high.values()),'status_all':dict(counts),'status_high':dict(high),'high_by_family':{k:dict(v) for k,v in family.items()},'high_with_reference_or_candidate':sum(bool(r['normalized_utc_candidate']) for r in results if r['importance_code']=='3'),'high_without_reference':sum(not r['normalized_utc_candidate'] for r in results if r['importance_code']=='3'),'high_policy_counts':dict(Counter(r['retrospective_timing_policy'] for r in results if r['importance_code']=='3')),'all_with_reference_or_candidate':sum(bool(r['normalized_utc_candidate']) for r in results),'anchor_comparison':{str(y):{s:anchor[(y,s)] for s in ('AGREE','DISAGREE')} for y in range(2023,2027)},'near_tolerance_seconds':NEAR_TOLERANCE_SECONDS,'modeled_offsets_seconds':list(OBSERVED_OFFSETS),'new_offset_counts':{f'{impact}:{delta}':n for (impact,delta),n in offsets.items()},'prior_disagreement_count':len(disagreements),'research_only':True,'point_in_time_calendar_attested':False,'historical_news_filter_permitted':False,'backtest_permitted':False}
    return results,report,disagreements

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for x in ('raw','v3','patch','out'): p.add_argument('--'+x,type=Path,required=True)
    p.add_argument('--ff',type=Path,nargs='+',required=True); a=p.parse_args()
    rows,prior=load_inputs(a.raw,a.v3,a.patch); ff,manifest=load_ff(a.ff); fmap=family_map(rows,ff)
    results,report,disagreements=comparison(rows,ff,prior,fmap)
    if len(results)!=len(rows) or len(rows)!=26518 or not all(all(o[k]==v for k,v in r.items()) for r,o in zip(rows,results)): raise ValueError("original ledger changed")
    if not all(r['historical_news_filter_permitted'] is False for r in results): raise ValueError("unexpected permission")
    report.update(ff_pages=len(manifest),ff_events=len(ff),ff_clocks=dict(Counter(f['time_status'] for f in ff)),mapped_families=len(fmap),prior_v3_sha256=V3_SHA,raw_sha256=RAW_SHA,prior_patch_zip_sha256=PATCH_ZIP_SHA,ff_archives={p.name:digest(p.read_bytes()) for p in a.ff})
    a.out.mkdir(parents=True,exist_ok=False)
    (a.out/'normalized_mt5_research.jsonl').write_text(''.join(json.dumps(r,sort_keys=True)+'\n' for r in results),encoding='utf-8')
    report['normalized_sha256']=digest((a.out/'normalized_mt5_research.jsonl').read_bytes())
    for name,obj in [('summary.json',report),('page_manifest.json',manifest),('family_mapping.json',fmap),('prior_disagreements.json',disagreements)]: (a.out/name).write_text(json.dumps(obj,sort_keys=True,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='high_by_family'},indent=2))

if __name__=='__main__': main()
