"""Reconcile a previously generated E->Ë synthetic fixture; not general adapter."""
from pathlib import Path
from tempfile import TemporaryDirectory
from model import Journal,D,digest,encode
import json
def bridge(path):
 x=json.loads(Path(path).read_text());c,quotes=x['EE_inputs'];r=x['EE_result'];p=x['E_result']['plan'];pol=r['policy']
 assert r['research_only'] and not r['broker_verified'] and r['halt'] is None and len(r['events'])==3
 assert [e['event'] for e in r['events']]==['WAIT_ENTRY','ENTRY_MODELED','RESOLVED_MODELED']
 start,entry,exit=r['events'];units=D(c['units']);fee=D(pol['commission_per_side'])+units*D(pol['variable_cost_per_unit_side'])
 a=dict(attempt='synthetic-attempt',intent=c['id'],request_hash=digest(p))
 trace=[];events=[]
 with TemporaryDirectory() as td:
  j=Journal(td+'/ledger.sqlite')
  def add(kind,time,**data):
   e=dict(id=str(len(events)+1),kind=kind,time=time,**data);events.append(e);s=j.append(e);trace.append({k:s[k] for k in ('time','balance','nav','margin_used','reserved_risk','reserved_margin','daily_loss','trade_net','blocked')});return s
  def tx(kind,time,**data):return add(kind,time,tx='tx'+str(len(events)+1),evidence='SYNTHETIC_TRANSACTION',**data)
  t=c['decision'];initial=x['E_request']['account']['balance'];add('START',t,balance=initial);add('OBSERVE',t,candle=x['E_request']['signal']['confirmation_close']);add('RESERVE',t,candle=x['E_request']['signal']['confirmation_close'],risk=p['reserved_risk_home'],margin=p['estimated_margin_home'],units=str(units),direction=c['direction'],**a)
  add('IN_FLIGHT',entry['time'],**a);tx('OPEN',entry['time'],trade='synthetic-trade',units=str(units),price=entry['entry'],fee=str(fee),margin_rate=pol['margin_rate'],**a)
  q=quotes[0];assert (q['time'],q['ordinal'])==(entry['time'],entry['ordinal']);add('MARK',q['time'],bid=q['bid'],ask=q['ask'],ordinal=q['ordinal'])
  q=quotes[1];assert (q['time'],q['ordinal'])==(exit['time'],exit['ordinal']);add('MARK',q['time'],bid=q['bid'],ask=q['ask'],ordinal=q['ordinal'])
  # Compute trade gross independently from price and units, compare source.
  gross=(D(exit['exit_price'])-D(entry['entry']))*units
  assert gross==D(exit['gross']) and fee*2==D(exit['fees']) and D(exit['financing'])==0
  s=tx('REDUCE',exit['time'],trade='synthetic-trade',units=str(units),price=exit['exit_price'],gross=str(gross),fee=str(fee),**a)
  assert s['balance']==D(r['known_balance']) and s['trade_net']==D(exit['net']) and s['reserved_risk']==0
  j.close();j=Journal(td+'/ledger.sqlite');assert s==j.snapshot();j.close()
 return dict(input_sha=digest(x),events=events,trace=trace,final=s,source_balance=r['known_balance'],source_net=exit['net'],match=True,scope='synthetic full-fill fixture only')
if __name__=='__main__':
 result=bridge(Path(__file__).parent.parent/'ee_work/E_to_EE_trace.json');Path(__file__).with_name('E_EE_F_trace.json').write_text(json.dumps(json.loads(encode(result)),indent=2));print('E -> EE -> F parity:',result['source_balance'],result['source_net'])
