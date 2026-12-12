"""GJ.0: analyze previously verified immutable G artifacts, never execute trades."""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime
from fractions import Fraction as F
from pathlib import Path
from zipfile import ZipFile

BASE = 'bd05344db1436098b5ef09652d26468d2e82e71e'
RUN = 48918343745
ARCHIVE = 'd3221893b2fb6ab4bfc64cabd1dbcfb93d1aa968bdba0cc564322bcb368852a0'
VERIFY = '080a2ff87e0f43b702b6f4c67b7648b63d953bb50fc816c372888e8a1bdc0bd0'
MONTHS = [f'{y}-{m:02d}' for y in range(2023, 2027) for m in range(1, 13)
          if (y, m) <= (2026, 10)]
TERMINAL = ('CONSUMED', 'INVALIDATED', 'EXPIRED', 'SUPERSEDED', 'UNKNOWN')
SCANNER = ('BREAKOUT', *TERMINAL, 'QUALIFIED', 'ARBITRATION_REJECTED')

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def open_verified(path, digest):
    require(sha(Path(path).read_bytes()) == digest, 'archive SHA256 mismatch')
    return ZipFile(path)

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()

def read_json(z, name):
    return json.loads(z.read(name))

def lines(z, name):
    return [json.loads(line) for line in z.read(name).splitlines()]

def grade(score):
    return 'A' if score >= 80 else 'B' if score >= 60 else 'C' if score >= 40 else 'D'

def depth(snapshot, bar):
    lo, hi = F(snapshot['low']), F(snapshot['high'])
    return ((hi - F(bar['low'])) if snapshot['direction']=='LONG'
            else (F(bar['high']) - lo)) / (hi-lo)

def depth_class(d):
    if d < 0: return 'NO_TOUCH'
    if d <= F(3,10): return 'EDGE_0_30'
    if d <= F(1,2): return 'DEEP_30_50'
    if d <= 1: return 'DEEP_50_100'
    return 'BEYOND_ZONE'

def analyze(archive, verification):
    with open_verified(archive, ARCHIVE) as z, open_verified(verification, VERIFY) as vz:
        result = read_json(z,'result.json')
        receipt = read_json(z,'run.json')
        ver = read_json(vz,'algin-g-event-verification.json')
        require(result['completed_months']==MONTHS and not result['missing_months'], 'month inventory')
        require(result['execution_model']=='EVENT_DRIVEN_MT5_V1' and receipt['profile']=='RESEARCH_OFF'
                and result['research_only'] and not result['performance_certified']
                and not ver['broker_verified'], 'context')
        require(ver['result_sha256']==sha(z.read('result.json')) and
                ver['receipt_sha256']==sha(z.read('run.json')), 'verification binding')
        snap, done, candidates, qualified = {}, {}, {}, {}
        kinds, reasons, expiry, expiry_depth, invalid, transitions = (Counter() for _ in range(6))
        classification=defaultdict(Counter); grades=Counter(); penalties=Counter(); migration=Counter()
        score_rows=[]; monthly={}; yearly=defaultdict(Counter); decisions=defaultdict(list)
        per_setup=[]; q_quality=Counter(); parent=result['identity']; manifest=[]
        for month in MONTHS:
            root=month+'/'
            cp=read_json(z,root+'checkpoint.json')
            require(cp['parent']==parent and cp['identity']==result['identity'] and cp['month']==month,'checkpoint chain')
            require(set(cp['files'])=={'summary.json','state.json','events.jsonl','decisions.jsonl'},'file inventory')
            for name, digest in cp['files'].items():
                require(sha(z.read(root+name))==digest,'checkpoint content hash')
            parent=sha(z.read(root+'checkpoint.json'))
            summary=read_json(z,root+'summary.json')
            m=Counter(summary['scanner_counts']); m.update({k:summary[k] for k in ['bars','ticks','zero_ticks']})
            yearly[month[:4]].update(m); monthly[month]=dict(m)
            actual=Counter(); trace_hash=hashlib.sha256()
            for event in lines(z,root+'decisions.jsonl'):
                k=event['kind']; sid=event['candidate']['setup_id'] if k=='CANDIDATE' else event['setup_id']; kinds[k]+=1; actual[k]+=1
                if k in SCANNER:
                    trace_hash.update(canonical(event)+b'\n')
                if k=='BREAKOUT':
                    require(sid not in snap,'duplicate breakout')
                    s=event['snapshot'];snap[sid]=s;classification['BREAKOUT'][s['classification']]+=1
                elif k in TERMINAL:
                    require(sid in snap and sid not in done,'terminal ownership')
                    done[sid]=event; s=snap[sid];classification[k][s['classification']]+=1
                    if k=='EXPIRED':
                        reason=event['reason']; expiry[reason]+=1
                        if reason=='NO_TOUCH_OR_DEPTH':
                            d=depth(s,event['dh_event']['bar']); label=depth_class(d)
                            require(label!='EDGE_0_30','depth replay mismatch')
                            expiry_depth[label]+=1
                    elif k=='INVALIDATED':
                        invalid[event['reason']]+=1
                    elif k=='UNKNOWN':
                        reasons['UNKNOWN:'+event['reason']]+=1
                    elif k=='CONSUMED':
                        denial=event['denial'] or 'ACCEPT'; reasons[denial]+=1
                        g=event['dh_event']['gate']
                        if g and g['status']=='PASS':
                            metrics={name:F(val) for name,val in g['metrics'].items()}
                            metrics.update(structure_quality=F(s['structure_quality']),
                                           retest_quality=F(event['dh_event']['retest_quality']))
                            p=F(g['pattern_quality']); raw=sum(metrics.values())*100/6; score=raw*p
                            gr=grade(score); grades[gr]+=1; migration[gr+'->'+grade(raw)]+=1
                            penalties[gr+':'+str(p)]+=1
                            score_rows.append((gr,metrics,score))
                            require(denial==('ACCEPT' if gr in 'AB' else 'GRADE_'+gr),'score parity')
                elif k=='QUALIFIED':
                    require(sid not in qualified and sid in done,'qualified ownership')
                    qualified[sid]=event; classification[k][snap[sid]['classification']]+=1
                elif k=='CANDIDATE':
                    require(sid in qualified and sid not in candidates,'candidate ownership')
                    candidates[sid]=event['candidate']
                    per_setup.append(dict(setup_id=sid,month=month,direction=event['candidate']['direction'],
                        classification=snap[sid]['classification'],score=event['candidate']['score'],
                        news_mask=event['retrospective_news_mask']))
                elif k=='DECISION':
                    require(sid in candidates,'decision ownership')
                    decisions[sid].append({"time":event['time'],"status":event['status']})
                elif k=='QUOTE_QUALITY':
                    q_quality[event['reason']]+=1
                    if event['reason']=='ZERO_SPREAD_OBSERVED':
                        q_quality['ZERO_SL_TOUCH']+=int(event['stop_touched'])
                        q_quality['ZERO_TP_TOUCH']+=int(event['target_touched'])
                else:
                    require(k=='ARBITRATION_REJECTED','unrecognized trace event')
            for k,v in summary['scanner_counts'].items():
                if k!='WARMUP': require(actual[k]==v, 'monthly scanner count '+k)
            manifest.append(dict(month=month,scanner_sha256=trace_hash.hexdigest(),
                                  scanner_events=sum(actual[k] for k in SCANNER)))
        require(parent==result['checkpoint_sha256']==ver['checkpoint_sha256'],'tail mismatch')
        final=read_json(z,MONTHS[-1]+'/state.json')
        pending=set(snap)-set(done)
        require(pending=={s['setup_id'] for s in final['scanner']['active'].values()},'unaccounted breakout')
        require(len(candidates)==ver['candidate_payloads_verified']==result['totals']['candidates'],'candidate counts')
        terminal_decisions=Counter()
        for row in per_setup:
            sid=row['setup_id']; timeline=decisions[sid]; row['timeline']=timeline
            end=timeline[-1]['status']; row['terminal']=end; terminal_decisions[end]+=1
        totals=Counter()
        for m in yearly.values():totals.update(m)
        require(totals['bars']==result['totals']['bars'] and totals['ticks']==result['totals']['ticks'],'totals')
        require(terminal_decisions['RESOLVED_MODELED']==ver['closed'],'closed count')
        means={}
        for label,rows in [('ALL',score_rows),('AB',[r for r in score_rows if r[0] in 'AB']),
                           ('CD',[r for r in score_rows if r[0] in 'CD'])]:
            means[label]={'n':len(rows),'score_range':[float(min(r[2] for r in rows)),float(max(r[2] for r in rows))],
                          'mean_metrics':{k:round(float(sum(r[1][k] for r in rows)/len(rows)),6) for k in rows[0][1]}}
        return dict(schema=1,status='DESCRIPTIVE_RESEARCH_ONLY',baseline_commit=BASE,run_id=RUN,
             source_commit=receipt['commit'],archive_sha256=ARCHIVE,verification_sha256=VERIFY,
             checkpoint_sha256=parent,profile=receipt['profile'],months=MONTHS,totals=dict(totals),
             monthly=monthly,yearly={k:dict(v) for k,v in yearly.items()},trace_kinds=dict(kinds),
             terminal_breakouts=dict(Counter(v['kind'] for v in done.values())),active_at_end=len(pending),
             classifications={k:dict(v) for k,v in classification.items()},
             expiry_final_reason=dict(expiry),expiry_final_depth=dict(expiry_depth),
             invalidation=dict(invalid),consumed_and_unknown=dict(reasons),
             scores=dict(grades),score_means=means,penalty_grade_counts=dict(penalties),
             score_arithmetic_only_no_pattern=dict(migration),candidate_terminal=dict(terminal_decisions),
             candidate_news_mask_count=sum(r['news_mask'] for r in per_setup),candidate_timeline=per_setup,
             verification_financial={k:ver[k] for k in ['opening_cash','known_cash','final_nav','modeled_net','wins','losses',
                              'opened','closed','fees','financing','observed_sample_drawdown_pct',
                              'unknown_nav_event_count','outstanding_risk','drawdown_certified','performance_certified']},
             quote_quality=dict(q_quality),trades=ver['trades'],scanner_manifest=manifest,
             limits=['terminal bars only, not all retest attempts','first reasons are not independent causal effects',
                  'arithmetic score diagnostic is not a counterfactual fill','no unseen holdout or broker certification'])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path,required=True);p.add_argument('--verification',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    report=analyze(a.archive,a.verification)
    a.output.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(json.dumps({k:report[k] for k in ('totals','expiry_final_depth','scores','candidate_terminal','candidate_news_mask_count')},sort_keys=True))
if __name__=='__main__': main()
