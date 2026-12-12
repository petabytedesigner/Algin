import json,sys
from collections import Counter,defaultdict
from decimal import Decimal as D
from pathlib import Path
p=Path(sys.argv[1]);summary=json.loads((p/'summary.json').read_text());checkpoints=json.loads((p/'checkpoints.json').read_text())
records=[json.loads(x) for x in (p/'candidates.jsonl').read_text().splitlines()]
decisions=[json.loads(x) for x in (p/'decisions.jsonl').read_text().splitlines()]
base={x['candidate']['setup_id']:x['candidate'] for x in records if x['scenario']=='S0'}
ids=summary['independent_episodes'];cs=defaultdict(dict)
for x in records:cs[x['scenario']][x['candidate']['setup_id']]=x['candidate']
for id in ('S14','C1','C2','C3','M10','M30'):cs[id]=base
for key,id in ids.items():cs[id]={key:base[key]}
def period(t):return '2023–24' if t[:4]<'2025' else '2025–26'
def metrics(arr):
 nets=[D(x['net']) for x in arr];pos=sum((x for x in nets if x>0),D(0));neg=-sum((x for x in nets if x<0),D(0))
 return dict(n=len(arr),wins=sum(x>0 for x in nets),losses=sum(x<0 for x in nets),net=str(sum(nets,D(0))),net_R=str(sum((D(x['net_R']) for x in arr),D(0))),pf=str(pos/neg) if neg else None)
out={}
for id,s in summary['scenarios'].items():
 cand=cs[id]
 assert len(cand)==s['candidates'],(id,len(cand),s['candidates'])
 groups=defaultdict(list);cross=[];year=defaultdict(list);classify=defaultdict(list);graded=defaultdict(list);directions=defaultdict(list)
 for k,t in s['trades'].items():
  assert k in cand
  if 'net' not in t:continue
  if period(t['open'])==period(t['close']):groups[period(t['open'])].append(t)
  else:cross.append(t)
  if t['open'][:4]==t['close'][:4]:year[t['open'][:4]].append(t)
  else:year['CROSS_YEAR'].append(t)
  classify[cand[k]['snapshot']['classification']].append(t);graded[cand[k]['grade']].append(t);directions[cand[k]['direction']].append(t)
 out[id]=dict(candidate_year=dict(Counter(x['decision_time'][:4] for x in cand.values())),
  candidate_class=dict(Counter(x['snapshot']['classification'] for x in cand.values())),
  candidate_grade=dict(Counter(x['grade'] for x in cand.values())),
  candidate_direction=dict(Counter(x['direction'] for x in cand.values())),
  matched_baseline=len(set(cand)&set(base)),new_ids=len(set(cand)-set(base)),lost_baseline=len(set(base)-set(cand)),
  split={k:metrics(v) for k,v in groups.items()},cross=metrics(cross),year={k:metrics(v) for k,v in year.items()},
  classification={k:metrics(v) for k,v in classify.items()},grade={k:metrics(v) for k,v in graded.items()},
  direction={k:metrics(v) for k,v in directions.items()})
 assert sum(x['n'] for x in out[id]['year'].values())==s['closed']
 assert D(s['known_cash'])==D('10000')+sum((D(t.get('gross','0'))-D(t['fees'])+D(t['financing']) for t in s['trades'].values()),D(0))
assert len(checkpoints)==46 and all(x['baseline_parity'] for x in checkpoints)
(p/'analysis.json').write_text(json.dumps(out,sort_keys=True,ensure_ascii=False,indent=2)+'\n')
for id,s in summary['scenarios'].items():
 print(id,s['candidates'],s['entries'],s['closed'],s['wins'],s['losses'],s['net_closed'],s['final_nav'],s['observed_drawdown_pct'],s['halt'],out[id]['split'])
