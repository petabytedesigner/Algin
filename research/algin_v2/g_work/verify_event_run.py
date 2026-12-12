"""G.9 offline verification of full conditional portfolio and trace, not live claims."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal as D
import hashlib
from pathlib import Path
from research.algin_v2.f_work import model as f
from . import inputs, run
from .event_replay import MODEL, CONTRACT
from .replay import POLICY, amount
from research.algin_v2.ee_work import model as ee


def require(ok, why):
    if not ok:
        raise ValueError(why)


def verify(root):
    receipt = run.read_json(root/'run.json')
    result = run.read_json(root/'result.json')
    progress = run.read_json(root/'progress.json')
    require(receipt['execution_model']==MODEL and receipt['execution_contract']==CONTRACT and
            receipt['profile']=='RESEARCH_OFF' and receipt['through']==inputs.MONTHS[-1],
            'wrong frozen model/profile/horizon')
    require(receipt['input_manifest_sha256']==inputs.sha(inputs.MANIFEST), 'input receipt')
    require(result['execution_model']==MODEL and result['conditional_on_observed_events'] is True,
            'result model')
    identity=f.digest(receipt)
    require(result['identity']==identity, 'result identity')
    ledger, estate, _, tail, summaries=run.restore(root, identity, inputs.MONTHS,
                                                    result['checkpoint_sha256'])
    require(tail==progress['checkpoint_sha256'] and ledger.digest==result['ledger_sha256'],
            'tail/ledger receipt')
    require(progress['expected_months']==progress['completed_months']==inputs.MONTHS and
            not progress['missing_months'] and not progress['empty_months'] and
            result['completed_months']==inputs.MONTHS and not result['missing_months'],
            'month inventory')
    manifest=inputs.load_manifest()
    for s, row in zip(summaries,manifest['months']):
        require((s['month'],s['ticks'],s['bars'],s['zero_ticks'],s['raw_sha256'])==
                (row['month'],row['rows'],row['bars'],row['zero_ticks'],row['raw_sha256']),
                'monthly raw reconciliation')
    baseline=run.read_json(inputs.HERE/'G_coverage_evidence.json')
    expected={x['setup_id']:x['files']['candidate.json'] for x in baseline['episode_details']}
    candidates={}; directions={}; decisions=Counter(); quality=defaultdict(Counter); resolved={}; plans={}; entries={}
    for month in inputs.MONTHS:
        for x in run.lines(root/month/'decisions.jsonl'):
            kind=x['kind']
            if kind=='CANDIDATE':
                c=x['candidate']; k=c['setup_id']
                require(k not in candidates,'duplicate candidate')
                candidates[k]=hashlib.sha256((f.encode(c)+'\n').encode()).hexdigest()
                directions[k]=c['direction']
            elif kind=='DECISION':
                k=x['setup_id']; status=x['status']; decisions[status]+=1
                if status=='RESERVED_MODELED':
                    plans[k]=x['plan']
                elif status=='ENTRY_MODELED':
                    entries[k]=x
                elif status=='RESOLVED_MODELED':
                    resolved[k]=x
            elif kind=='QUOTE_QUALITY':
                k=x['setup_id']; reason=x['reason']; quality[k][reason]+=1
                if reason=='ZERO_SPREAD_OBSERVED':
                    q=x['quote']; require(D(q[2])==D(q[3])>0 and not x['conditional_execution'],'zero trace')
                    p=plans[k]; long=directions[k]=='LONG'; price=D(q[2])
                    require(x['stop_touched']==(price<=D(p['stop']) if long else price>=D(p['stop'])) and
                            x['target_touched']==(price>=D(p['target_gross']) if long else price<=D(p['target_gross'])),
                            'zero protection classification')
                    if x['stop_touched'] or x['target_touched']:
                        quality[k]['ZERO_PROTECTION_TOUCH']+=1
                elif reason=='RAW_GAP_ENDED':
                    require(x['gap_ms']==x['next_quote'][0]-x['prior_quote'][0] and
                            x['gap_ms']>20000,'gap timing')
                    quality[k]['MAX_RAW_GAP_MS']=max(quality[k]['MAX_RAW_GAP_MS'],x['gap_ms'])
                elif reason!='RAW_GAP_OVER_20S':
                    raise ValueError('unknown quality reason')
    require(candidates==expected,'candidate payload parity with strict G.7')
    require(dict(decisions)==result['decisions'],'decision counts')
    state=f.initial(); count=0; peak=D(receipt['opening_balance']); drawdown=D(0); dd_pct=D(0)
    cash=D(receipt['opening_balance']); open_count=0; exit_count=0; fees=D(0); financing=D(0)
    trades=[]; current=None; unknown_marks=0
    for month in inputs.MONTHS:
        for row in run.lines(root/month/'events.jsonl'):
            e=row['event']; kind=e['kind']; count+=1
            if kind=='OPEN':
                require(current is None and e['trade'] in entries,'opening trace')
                k=e['trade']; q=entries[k]['causal_quote']; b,a=D(q['bid']),D(q['ask'])
                require(0<b<a and q['time']==e['time'] and
                        D(e['price'])==ee.modeled_entry(b,a,state['attempts'][e['attempt']]['direction'],POLICY),
                        'entry modeled quote')
                require(D(e['fee'])==ee.modeled_fee(D(e['units']),POLICY),'entry fee')
                cash-=D(e['fee']); fees+=D(e['fee']); open_count+=1
                current=dict(setup_id=k,entry_time=e['time'],entry=e['price'],units=e['units'],
                             direction=state['attempts'][e['attempt']]['direction'],entry_fee=e['fee'],
                             financing='0',reserved_risk=amount(state['attempts'][e['attempt']]['risk']))
            elif kind=='MARK':
                require(0<D(e['bid'])<D(e['ask']),'non-executable mark')
            elif kind=='FINANCING':
                require(current is not None and D(e['amount'])==-D(POLICY.rollover_debit),'financing')
                cash+=D(e['amount']); financing+=D(e['amount'])
                current['financing']=amount(D(current['financing'])+D(e['amount']))
            elif kind=='REDUCE':
                require(current is not None and current['setup_id']==e['trade'] and
                        D(current['units'])==D(e['units']), 'full exit')
                k=e['trade']; m=state['mark']; p=plans[k]
                require(m is not None and m['time']==e['time'], 'exit must use current mark')
                modeled=ee.modeled_exit(m['bid'],m['ask'],current['direction'],D(p['stop']),D(p['target_gross']),POLICY)
                require(modeled is not None and D(e['price'])==modeled[1] and
                        k in resolved and resolved[k]['exit']==modeled[0], 'exit quote/SL/TP')
                gross=(D(e['price'])-D(current['entry']))*D(e['units'])*(1 if current['direction']=='LONG' else -1)
                require(gross==D(e['gross']) and D(e['fee'])==ee.modeled_fee(D(e['units']),POLICY),'exit math')
                net=gross-D(current['entry_fee'])-D(e['fee'])+D(current['financing'])
                require(net==D(resolved[k]['net']), 'net reconciliation')
                cash+=gross-D(e['fee']); fees+=D(e['fee']); exit_count+=1
                current.update(exit_time=e['time'],exit=e['price'],exit_kind=modeled[0],exit_fee=e['fee'],
                               gross=amount(gross),net=amount(net),quality=dict(quality[k]))
                trades.append(current); current=None
            f.apply(state,e)
            require(state['balance']==cash,'independent cash reconciliation')
            nav,_=f.value(state,f.utc(e['time']))
            if nav is None:
                unknown_marks+=1
            else:
                peak=max(peak,nav)
                drawdown=max(drawdown,peak-nav)
                dd_pct=max(dd_pct,(peak-nav)/peak*100)
    require(state==ledger.state and count==ledger.seq,'independent F projection')
    require(open_count==len(entries) and exit_count==len(resolved)==len(trades),'open/exit counts')
    require(cash==D(result['known_cash']),'result cash')
    complete=not estate['halted'] and current is None and not f.active(state)
    require(complete==(result['status']=='RESEARCH_COMPLETE_MODEL_ONLY'),'financial completion status')
    if complete:
        require(D(result['final_nav'])==cash and cash-D(receipt['opening_balance'])==
                sum(D(t['net']) for t in trades), 'final NAV/net')
    else:
        require(result['final_nav'] is None,'unknown NAV')
    return dict(model=MODEL, receipt_sha256=inputs.sha(root/'run.json'),
                result_sha256=inputs.sha(root/'result.json'),source_commit=receipt['commit'],
                checkpoint_sha256=tail,ledger_sha256=ledger.digest,ledger_events=count,
                months=len(summaries),checkpoint_files=4*len(summaries),
                candidate_payloads_verified=len(candidates),counts=result['totals'],
                decisions=dict(decisions),quality={k:dict(v) for k,v in quality.items()},
                complete=complete,halt=result['halt'],opening_cash=receipt['opening_balance'],
                known_cash=amount(cash),final_nav=result['final_nav'],opened=open_count,closed=exit_count,
                modeled_net=amount(cash-D(receipt['opening_balance'])) if complete else None,
                wins=sum(D(t['net'])>0 for t in trades),losses=sum(D(t['net'])<0 for t in trades),
                draws=sum(D(t['net'])==0 for t in trades),fees=amount(fees),financing=amount(financing),
                observed_sample_drawdown=amount(drawdown),observed_sample_drawdown_pct=amount(dd_pct),
                unknown_nav_event_count=unknown_marks,drawdown_certified=False,
                outstanding_risk=amount(f.snap(state)['reserved_risk']),
                broker_verified=False,cover_certified=False,performance_certified=False,
                trades=trades,open_trade=current)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    report=verify(a.input)
    run.write_json(a.output,report)
    print(f.encode({k:v for k,v in report.items() if k not in ('trades','quality')}))
