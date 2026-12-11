"""G.6 read-only audit of OANDA MT5 quote semantics; no fills or policy changes."""
from collections import Counter
from decimal import Decimal as D
from datetime import timedelta
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile
from . import inputs

HERE = Path(__file__).resolve().parent
BASE = '2aef322ccb790833e001622d8217e347edf6cb2b'
REF_ID = 15022537585
REF_SHA = 'ae8131588a318e8e2191b8721aad2572a8cb93b31d7918e4018f370a44cc1612'
PAYLOAD_SHA = 'b48e0f98a2fe948d83afd1d384ae8b23e28b04c1275425c06b543cf75dce5466'
WINDOW = 300000


def fetch(ident, path):
    with path.open('wb') as dest:
        subprocess.run(['gh','api',f'repos/{inputs.REPO}/actions/artifacts/{ident}/zip'],
                       stdout=dest,check=True)


def quote(q):
    if q is None:
        return None
    t,ordinal,bid,ask,flags = q
    return dict(time=inputs.instant(t).isoformat(),ordinal=ordinal,bid=bid,ask=ask,
                raw_flags=flags,bid_bit=bool(flags&2),ask_bit=bool(flags&4),other_bits=flags&~6)


def core(q):
    return {k:q[k] for k in ('time','ordinal','bid','ask','raw_flags')} if q else None


def ms(t):
    from datetime import datetime
    return inputs.millis(datetime.fromisoformat(t.replace('Z','+00:00')))


def ref_candle(candle, stop, target, direction):
    if candle is None:
        return None
    side = 'ask' if direction == 'SHORT' else 'bid'
    obj = dict(candle)
    obj['open_spread_pips'] = str((D(candle['ask']['o'])-D(candle['bid']['o']))*10000)
    obj['close_spread_pips'] = str((D(candle['ask']['c'])-D(candle['bid']['c']))*10000)
    if stop is not None:
        lo,hi=D(candle[side]['l']),D(candle[side]['h'])
        obj['reference_side_bound'] = dict(side=side,stop_touched=hi>=stop if direction=='SHORT' else lo<=stop,
                              target_touched=lo<=target if direction=='SHORT' else hi>=target)
    return obj


def audit(output):
    previous = json.loads((HERE/'G_coverage_evidence.json').read_text())
    selected = [x for x in previous['episode_details'] if x['status'] in
                ('CENSORED_UNKNOWN','RESOLVED_MODELED') or x['final_decision']=='QUOTE_INVALID_SPREAD']
    assert len(selected)==14
    flags=Counter()
    for key,num in previous['coverage']['zero_flags'].items():
        flags[str(int(key)&6)] += num
    assert sum(flags.values())==36025386 and flags['0']==0
    manifest=inputs.load_manifest()
    rows={row['month']:row for row in manifest['months']}
    cases=[]
    monthly={}
    with tempfile.TemporaryDirectory(prefix='g6-oanda-') as temp:
        tmp=Path(temp)
        cover=tmp/'coverage.zip'
        fetch(previous['coverage_artifact_id'],cover)
        inputs.checked(cover,previous['verified']['coverage_artifact_sha256'] if 'coverage_artifact_sha256' in previous['verified'] else
                       'e49550903af7f22e5aad11e0228312fc18d6bea7adbd1a320647a70064b21964')
        ref=tmp/'ref.zip'
        fetch(REF_ID,ref)
        inputs.checked(ref,REF_SHA)
        with zipfile.ZipFile(ref) as z:
            member=f'EUR_USD_M15_MBA_RESEARCH_ATTESTED_{PAYLOAD_SHA}.json'
            payload=z.read(member)
            assert hashlib.sha256(payload).hexdigest()==PAYLOAD_SHA
            dataset=json.loads(payload)
            reference={ms(x['time']):x for x in dataset['candles']}
            assert dataset['instrument']=='EUR_USD' and dataset['granularity']=='M15'
            assert len(reference)==len(dataset['candles'])==95320
        with zipfile.ZipFile(cover) as z:
            for ep in selected:
                path=f"episodes/{ep['setup_id']}/trace.json"
                trace=z.read(path)
                assert hashlib.sha256(trace).hexdigest()==ep['files']['trace.json']
                trace=json.loads(trace)
                anchor=ms(ep['halt']['time'] if ep['halt'] else ep['decision_time'])
                month=inputs.instant(anchor).astimezone(inputs.ZONE).strftime('%Y-%m')
                assert inputs.month_boundary(month)<anchor-WINDOW and anchor+WINDOW<inputs.month_boundary(inputs.following(month))
                plan=next((x['plan'] for x in trace if x.get('status')=='RESERVED_MODELED'),None)
                stop=D(plan['stop']) if plan else None
                target=D(plan['target_gross']) if plan else None
                fill=next((x['time'] for x in trace if x.get('status')=='ENTRY_MODELED'),None)
                bar=anchor//900000*900000
                item=dict(episode=ep['setup_id'],anchor=inputs.instant(anchor).isoformat(),
                          status=ep['status'],reason=ep['halt']['reason'] if ep['halt'] else ep['final_decision'],
                          direction=ep['direction'],entry_time=fill,stop=str(stop) if stop is not None else None,
                          target=str(target) if target is not None else None,
                          window_ms=WINDOW,window_counts=Counter(),window_flags=Counter(),
                          prev=None,next=None,prev_positive=None,next_positive=None,at=[],
                          reference=[ref_candle(reference.get(t),stop,target,ep['direction']) for t in
                                     (bar-900000,bar,bar+900000)])
                cases.append(item)
                monthly.setdefault(month,[]).append((anchor,ep,item))
        receipts=[]
        for month,targets in sorted(monthly.items()):
            row=rows[month]
            archive=tmp/'month.zip'; raw=tmp/'ticks.csv'
            inputs.download(row,archive)
            inputs.checked(archive,row['archive_sha256'],row['archive_bytes'])
            with zipfile.ZipFile(archive) as z, z.open('algin_tick_month.csv') as inp,raw.open('wb') as dest:
                for block in iter(lambda:inp.read(1<<20),b''):
                    dest.write(block)
            inputs.checked(raw,row['raw_sha256'])
            n=zero=0
            for q in inputs.ticks(raw):
                t=q[0]; lock=q[2]==q[3]
                n+=1; zero+=lock
                for anchor,ep,item in targets:
                    if t < anchor:
                        item['prev']=q
                        if not lock:item['prev_positive']=q
                    else:
                        if item['next'] is None:item['next']=q
                        if not lock and item['next_positive'] is None:item['next_positive']=q
                        if t==anchor:item['at'].append(q)
                    if abs(t-anchor)<=WINDOW:
                        item['window_counts']['ticks']+=1
                        item['window_counts']['zero' if lock else 'positive']+=1
                        item['window_flags'][f"{'zero' if lock else 'positive'}:{q[4]}"]+=1
            assert (n,zero)==(row['rows'],row['zero_ticks'])
            for anchor,ep,item in targets:
                p,nxt=item['prev'],item['next']
                assert p and nxt
                item['raw_bracket_ms']=nxt[0]-p[0]
                item['age_at_anchor_ms']=anchor-p[0]
                if item['reason']=='QUOTE_GAP':
                    assert anchor-p[0]==20001 and nxt[0]>=anchor
                if item['reason']=='UNUSABLE_QUOTE':
                    assert any(core(quote(q))==ep['halt']['source_quote'] for q in item['at'])
                if item['reason']=='QUOTE_INVALID_SPREAD':
                    assert core(quote(p))==ep['prior_quote'] and p[2]==p[3]
                for k in ('prev','next','prev_positive','next_positive'):
                    item[k]=quote(item[k])
                item['at']=[quote(q) for q in item['at']]
            receipts.append(dict(month=month,archive_sha256=row['archive_sha256'],raw_sha256=row['raw_sha256'],
                                 ticks=n,zero=zero))
            raw.unlink();archive.unlink()
    result=dict(scope='READ_ONLY_OANDA_MT5_G6_NOT_EXECUTION',baseline=BASE,source_coverage_artifact=previous['coverage_artifact_id'],
                reference_artifact=REF_ID,reference_payload_sha256=PAYLOAD_SHA,reference_archive_sha256=REF_SHA,
                zero_flags_documented_mask=dict(flags),months=receipts,cases=cases,broker_tradeability_verified=False,
                reference_only='OANDA M15 MBA not order sequence; comparison UTC candidate only',policy_changed=False)
    output.write_text(json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+'\n')
    for item in cases:
        c=item['reference'][1]
        print('G6_CASE',item['anchor'],item['reason'],item['raw_bracket_ms'],dict(item['window_counts']),
              'ref_spreads', [c['open_spread_pips'],c['close_spread_pips']] if c else None,flush=True)
    print('G6_RESULT',len(cases),len(receipts),sum(x['ticks'] for x in receipts),inputs.sha(output),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    audit(parser.parse_args().output)
