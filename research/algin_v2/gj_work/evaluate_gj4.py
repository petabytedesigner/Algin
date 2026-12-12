"""GJ.4: deterministic evidence-only reconciliation; no replay or broker access."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, time
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile
from zoneinfo import ZoneInfo

SOURCES = (
    ('48996589229', '16625997445', '38f5a730f7082c249dfffa64f42dc9fa9ebbb0183a6c012f7faf8d178524803f'),
    ('49002391957', '16629295838', '2415ef839e565a4907f2d56108925e30c1e324a08af316b41c95d3adad3cbf84'),
)
FIXED = ('C1', 'C2', 'C3', 'M10', 'M30', 'S14')
YEARS = ('2023', '2024', '2025', '2026')
PERIODS = ('2023-24', '2025-26')
HORIZON = datetime.fromisoformat('2026-10-31T22:00:00+00:00')


def load(path, source):
    digest = sha256(path.read_bytes()).hexdigest()
    assert digest == source[2], 'unexpected artifact hash'
    with ZipFile(path) as z:
        files = {name: z.read(name) for name in z.namelist()}
    return dict(summary=json.loads(files['summary.json']), months=json.loads(files['checkpoints.json']),
                candidates=[json.loads(x) for x in files['candidates.jsonl'].splitlines()],
                decisions=[json.loads(x) for x in files['decisions.jsonl'].splitlines()],
                shadow=json.loads(files.get('shadow_c.json', b'[]')),
                provenance=dict(run=source[0], artifact=source[1], zip_sha256=digest,
                                members={k: sha256(v).hexdigest() for k,v in files.items()}))


def total(rows, field):
    return sum((D(x[field]) for x in rows), D(0))


def stats(rows):
    n = len(rows)
    nets = [D(t['net']) for t in rows]
    gains, losses = sum((x for x in nets if x > 0), D(0)), -sum((x for x in nets if x < 0), D(0))
    net = sum(nets, D(0))
    return dict(n=n, wins=sum(x > 0 for x in nets), losses=sum(x < 0 for x in nets),
                net=str(net), net_R=str(total(rows,'net_R')), gross=str(total(rows,'gross')),
                fees=str(total(rows,'fees')), financing=str(total(rows,'financing')),
                profit_factor=str(gains/losses) if losses else None,
                expectancy=str(net/n) if n else None,
                mean_net_R=str(total(rows,'net_R')/n) if n else None,
                mean_MFE=str(total(rows,'mfe')/n) if n else None,
                mean_MAE=str(total(rows,'mae')/n) if n else None,
                units_turnover=str(sum((2*abs(D(t['units'])) for t in rows), D(0))))


def period(t):
    return PERIODS[0] if t[:4] < '2025' else PERIODS[1]


def session(when):
    t = datetime.fromisoformat(when.replace('Z','+00:00'))
    ny = t.astimezone(ZoneInfo('America/New_York'))
    if ny.weekday() == 5 or (ny.weekday() == 6 and ny.time() < time(17)) or (ny.weekday() == 4 and ny.time() >= time(17)):
        return 'WEEKLY_CLOSED_MODEL'
    for label, zone, a, b in [('London','Europe/London',8,17),('New York','America/New_York',8,17),('Asia','Asia/Tokyo',9,18)]:
        if time(a) <= t.astimezone(ZoneInfo(zone)).time() < time(b):
            return label
    return 'OUTSIDE_SESSION_MODEL'


def analyze(data):
    s = data['summary']
    candidates, events = defaultdict(dict), defaultdict(lambda: defaultdict(list))
    for x in data['candidates']:
        c = x['candidate']; k = c['setup_id']; i = x['scenario']
        assert k not in candidates[i] and c['research_only'] and not c['authorization']
        candidates[i][k] = c
    base = candidates['S0']
    for i in FIXED:
        if i in s['scenarios']: candidates[i] = base
    for k,i in s.get('independent_episodes',{}).items(): candidates[i] = {k:base[k]}
    for x in data['decisions']: events[x['scenario']][x['setup_id']].append(x)
    out = {}
    for i,r in s['scenarios'].items():
        cs, ev = candidates[i], events[i]
        assert len(cs) == r['candidates'] and set(cs) == set(ev)
        trades = r['trades']; ts = list(trades.values())
        assert set(trades) <= set(cs) and len(ts) == r['entries'] == r['closed'] and r['halt'] is None
        assert Counter(x['status'] for seq in ev.values() for x in seq) == r['decisions'], i
        for k,t in trades.items():
            assert D(t['gross'])-D(t['fees'])+D(t['financing']) == D(t['net'])
            assert t['direction'] == cs[k]['direction'] and datetime.fromisoformat(t['open']) <= datetime.fromisoformat(t['close'])
        m = stats(ts)
        assert D(m['net']) == D(r['net_closed']) and D(r['known_cash']) == D('10000')+D(m['net'])
        assert (m['wins'],m['losses']) == (r['wins'],r['losses'])
        if ts: assert D(m['expectancy']) == D(r['expectancy'])
        if m['profit_factor'] is not None: assert D(m['profit_factor']) == D(r['profit_factor'])
        # Independent S11 episodes never form a portfolio; every other run keeps its streak.
        streak=0; lock=None
        for t in sorted(ts, key=lambda t:t['close']):
            streak = streak+1 if D(t['net'])<0 else 0
            if streak == 3 and lock is None: lock=datetime.fromisoformat(t['close'])
        post = [k for k,c in cs.items() if lock and datetime.fromisoformat(c['decision_time'].replace('Z','+00:00')) > lock]
        if not i.startswith('S11_'):
            assert lock and all(datetime.fromisoformat(t['open']) <= lock for t in ts)
        group = defaultdict(list); candgroup = defaultdict(Counter)
        for k,c in cs.items():
            dimensions = dict(year=c['decision_time'][:4], period=period(c['decision_time']),
                              structure=c['snapshot']['classification'], direction=c['direction'], grade=c['grade'],
                              signal_session=session(c['decision_time']))
            for d,v in dimensions.items(): candgroup[d][v]+=1
            if k not in trades: continue
            t=trades[k]
            dimensions['year']=t['open'][:4] if t['open'][:4]==t['close'][:4] else 'CROSS_YEAR'
            dimensions['period']=period(t['open']) if period(t['open'])==period(t['close']) else 'CROSS_PERIOD'
            for d,v in dimensions.items(): group[d,v].append(t)
        # Compact ordered group records with unconditional zero years/periods, cross-period separately.
        strata = {}
        for d in candgroup:
            labels = set(candgroup[d]) | {v for key,v in group if key==d}
            if d=='year': labels.update((*YEARS,'CROSS_YEAR'))
            if d=='period': labels.update((*PERIODS,'CROSS_PERIOD'))
            strata[d]={v:dict(candidates=candgroup[d][v], trades={k:val for k,val in stats(group[d,v]).items() if k in ('n','wins','losses','net','net_R','profit_factor')}) for v in sorted(labels)}
            assert sum(v['trades']['n'] for v in strata[d].values())==r['closed']
        out[i]=dict(candidates=len(cs), entries=r['entries'], metrics=m, strata=strata,
                    matched_baseline=len(set(cs)&set(base)), new_ids=len(set(cs)-set(base)), lost_ids=len(set(base)-set(cs)),
                    first_reason=dict(Counter(v[0]['status'] for v in ev.values())), terminal=dict(Counter(v[-1]['status'] for v in ev.values())),
                    observed_dd_pct=r['observed_drawdown_pct'], unknown_nav_events=r['unknown_nav_events'], known_cash=r['known_cash'],
                    reported_final_nav=r['final_nav'], quote_quality=r['quote_quality'],
                    lock_at=lock.isoformat() if lock else None, post_lock_count=len(post),
                    post_lock_first=dict(Counter(ev[k][0]['status'] for k in post)),
                    independent_episode=i.startswith('S11_'), inference='INSUFFICIENT_LT_30',
                    entry_year=dict(Counter(t['open'][:4] for t in ts)))
        assert len(ts)<30
    return out,candidates


def evaluate(a,b):
    x,y=a['summary'],b['summary']
    for s in (x,y):
        assert s['research_only'] and not s['holdout'] and not s['performance_certified'] and s['baseline_parity']
    for k in ('archive_sha','manifest_sha','bars','ticks','months'): assert x[k]==y[k]
    assert len(a['months'])==len(b['months'])==x['months']==46
    for m,n in zip(a['months'],b['months']):
        assert all(m[k]==n[k] for k in ('month','bars','ticks')) and m['baseline_parity'] and n['baseline_parity']
        assert m['ledgers']['S0']==n['ledgers']['S0']
    assert sum(m['ticks'] for m in a['months'])==x['ticks'] and sum(m['bars'] for m in a['months'])==x['bars']
    assert x['scenarios']['S0']==y['scenarios']['S0']
    p,c=analyze(a); q,d=analyze(b)
    assert c['S0']==d['S0']==d['S3']==d['S12']
    assert p['S0']==q['S0'] and p['S0']==q['S3']
    del q['S0']; all_scenarios=p|q
    portfolios={i:v for i,v in all_scenarios.items() if not v['independent_episode']}
    assert all(not any(v['entry_year'].get(k,0) for k in ('2025','2026')) for v in portfolios.values())
    shadows=[v for v in all_scenarios.values() if v['independent_episode']]
    assert len(shadows)==5 and sum(v['entries'] for v in shadows)==4
    assert len(a['shadow'])==80 and all(c['grade']=='C' and not c['authorization'] for c in a['shadow'])
    return dict(schema='algin-v2-gj4-evidence-v1', outcome='INSUFFICIENT_EVIDENCE_NO_GO',
                sources=[a['provenance']|{'source_commit':x['commit']},b['provenance']|{'source_commit':y['commit']}],
                archive_sha=x['archive_sha'], manifest_sha=x['manifest_sha'], baseline_parity_months=46,
                ticks=x['ticks'], bars=x['bars'], horizon=HORIZON.isoformat(), holdout=False,
                months=[{k:m[k] for k in ('month','ticks','bars')} for m in a['months']],
                portfolios=len(portfolios), portfolios_with_2025_26_entries=0, independent_episodes=5,
                s8_shadow=dict(n=80, grade='C', authorized=False), s3_gradual_counts=y['gradual_counts'],
                deferred={k:x['not_run'][k] for k in ('S10','S13','S15')}, scenarios=all_scenarios)


def main():
    p=argparse.ArgumentParser(); p.add_argument('first',type=Path); p.add_argument('followup',type=Path); p.add_argument('--output',type=Path,required=True)
    a=p.parse_args(); result=evaluate(load(a.first,SOURCES[0]),load(a.followup,SOURCES[1]))
    # Canonical line per scenario keeps the committed evidence compact and diffable.
    scenarios=result.pop('scenarios')
    lines=['{']+[json.dumps(k)+': '+json.dumps(v,sort_keys=True,separators=(',',':'))+',' for k,v in sorted(result.items())]
    lines+=['"scenarios": {']+[json.dumps(k)+': '+json.dumps(v,sort_keys=True,separators=(',',':'))+(',' if i<len(scenarios)-1 else '') for i,(k,v) in enumerate(sorted(scenarios.items()))]+['}', '}']
    a.output.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(f"GJ.4 {result['outcome']}: {result['portfolios']} portfolios; 0 entered in retrospective stability period; 46 monthly ledgers match")


if __name__=='__main__': main()
