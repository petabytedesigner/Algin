"""G.1–G.4: restartable, historical-research-only CLI."""
import argparse
from collections import Counter
import csv
import fcntl
from dataclasses import asdict
import importlib.metadata
import json
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
from research.algin_v2.e_work import policy as e
from research.algin_v2.f_work import model as f
from . import inputs
from .replay import Ledger, Replay, POLICY, RULES, COSTS, amount
from .signals import Scanner, dh
from .event_replay import EventReplay, MODEL, STRICT, CONTRACT

SCHEMA = 1


def write_json(path, data):
    path.write_text(f.encode(data)+'\n', encoding='utf-8')


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def lines(path):
    with path.open(encoding='utf-8') as source:
        for row in source:
            yield json.loads(row)


def sink(file):
    def put(row):
        file.write(f.encode(row)+'\n')
    return put


def code_receipt(manifest, profile, balance):
    root = inputs.HERE.parents[2]
    commit = subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
    # The runner checks out immutable Git history and records exact installed versions.
    versions = dict(sorted((d.metadata['Name'].lower(),d.version) for d in importlib.metadata.distributions()
                           if d.metadata['Name']))
    return dict(schema=SCHEMA, commit=commit, input_manifest_sha256=inputs.sha(inputs.MANIFEST),
                python=platform.python_version(), dependencies=versions, profile=profile,
                opening_balance=amount(balance), candidate_clock=manifest['clock'],
                clock_certified=False, broker_verified=False, research_only=True,
                tradeability='ASSUMED_POSITIVE_SPREAD_RESEARCH', e_policy=e.POLICY,
                execution_policy=asdict(POLICY), rules=RULES, cost_assumptions=COSTS,
                warmup_min=50, window_max=200, warmup_policy='CONTIGUOUS_POSITIVE_PRESENT_MULTI_TICK',
                rollover='NY 17:00 weekdays modeled debit', management='full fill; SL/TP only',
                news='C3c retrospective masks, C4 strict unknown',
                strategy=dh.POLICY)


def load_windows():
    source = inputs.DESIGN/'C'/'C3c_published_plan_windows.csv'
    with source.open() as f:
        return [(r['start_inclusive_utc'],r['end_exclusive_utc']) for r in csv.DictReader(f)]


def restore(output, identity, months, expected_tail):
    """Verify the complete prefix and replay F events once; reject holes or changed bytes."""
    ledger = Ledger(lambda row: None)
    engine_state = scanner_state = None
    parent = identity
    summaries = []
    complete = [p.name for p in output.iterdir() if p.is_dir() and not p.name.startswith('.')]
    prefix = months[:len(complete)]
    if sorted(complete) != prefix:
        raise ValueError('checkpoint inventory is not a complete ordered prefix')
    if prefix and expected_tail is None:
        raise ValueError('existing checkpoints require independent --resume-sha256')
    for month in prefix:
        folder = output/month
        cp = read_json(folder/'checkpoint.json')
        if cp['identity'] != identity or cp['parent'] != parent or cp['month'] != month:
            raise ValueError('checkpoint identity/link mismatch')
        if set(cp['files']) != {'events.jsonl','decisions.jsonl','state.json','summary.json'}:
            raise ValueError('checkpoint file inventory')
        for name, digest in cp['files'].items():
            inputs.checked(folder/name,digest)
        for record in lines(folder/'events.jsonl'):
            event = record['event']
            if record['seq'] != ledger.seq+1 or event['id'] != str(record['seq']):
                raise ValueError('ledger sequence')
            f.apply(ledger.state,event)
            ledger.seq += 1
            ledger.digest = f.digest([ledger.digest,ledger.seq,event])
            if ledger.digest != record['hash']:
                raise ValueError('ledger chain')
        if cp['ledger_sha256'] != ledger.digest or cp['ledger_seq'] != ledger.seq:
            raise ValueError('ledger checkpoint mismatch')
        state = read_json(folder/'state.json')
        engine_state, scanner_state = state['engine'],state['scanner']
        if engine_state['clock'] != inputs.month_boundary(inputs.following(month)):
            raise ValueError('checkpoint cutoff mismatch')
        summaries.append(read_json(folder/'summary.json'))
        parent = inputs.sha(folder/'checkpoint.json')
    if expected_tail is not None and (not prefix or parent != expected_tail):
        raise ValueError('checkpoint tail SHA256 mismatch')
    return ledger,engine_state,scanner_state,parent,summaries


def process_month(row, raw, bars, scanner, engine, trace, is_final):
    """Signals are derived only from closed bars; each event consumes quotes in source order."""
    month = row['month']
    start,end = inputs.month_boundary(month),inputs.month_boundary(inputs.following(month))
    candidates = []
    counts = Counter()
    def note(item):
        counts[item['kind']] += 1
        if item['kind'] != 'WARMUP':
            trace(item)
    for b in bars:
        candidate = scanner.feed(b,note)
        if candidate:
            t = inputs.millis(e.utc(candidate['decision_time']))
            if not start < t <= end:
                raise ValueError('candidate month boundary')
            candidates.append((t,candidate))
    candidate_iter = iter(candidates)
    next_candidate = next(candidate_iter,None)
    previous = None
    ticks = 0
    def sync_previous():
        if previous is not None and (engine.last_quote is None or
                                    tuple(previous[:2]) > tuple(engine.last_quote[:2])):
            engine.quote(previous)
    for quote in inputs.ticks(raw):
        ticks += 1
        # CSV and zero count already validated by the independent bar reconstruction.
        if not start <= quote[0] < end:
            raise ValueError('quote outside raw month candidate window')
        while next_candidate is not None and next_candidate[0] <= quote[0]:
            sync_previous()
            engine.signal(*next_candidate)
            counts['CANDIDATE'] += 1
            next_candidate = next(candidate_iter,None)
        if engine.active and not engine.halted:
            engine.quote(quote)
        previous = quote
    sync_previous()
    while next_candidate is not None:
        engine.signal(*next_candidate)
        counts['CANDIDATE'] += 1
        next_candidate = next(candidate_iter,None)
    if ticks != row['rows']:
        raise ValueError('stream row count mismatch')
    if is_final:
        engine.end(end)
    else:
        engine.advance(end)
    return dict(month=month,ticks=ticks,bars=len(bars),zero_ticks=row['zero_ticks'],
                status='COMPLETE' if ticks else 'EMPTY', scanner_counts=dict(counts),
                candidate_clock_start=inputs.instant(start).isoformat(),
                candidate_clock_end=inputs.instant(end).isoformat(),
                halt=engine.halted, raw_sha256=row['raw_sha256'])


def main(args=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--aggregator',type=Path,required=True)
    p.add_argument('--input-dir',type=Path)
    p.add_argument('--profile',choices=['RESEARCH_OFF','RESEARCH_STRICT_10','RESEARCH_MASK_10'],default='RESEARCH_OFF')
    p.add_argument('--balance',default='10000')
    p.add_argument('--execution-model',choices=[STRICT, MODEL],default=STRICT)
    p.add_argument('--resume-sha256')
    p.add_argument('--stop-after',choices=inputs.MONTHS,help='Checkpoint and stop early without closing the modeled horizon')
    p.add_argument('--through',choices=inputs.MONTHS,default=inputs.MONTHS[-1],
                   help='Bounded validation through this raw month; default all 46 months')
    a=p.parse_args(args)
    if a.execution_model==MODEL and a.profile!="RESEARCH_OFF":
        p.error("EVENT_DRIVEN_MT5_V1 is frozen for RESEARCH_OFF only")
    a.output.mkdir(parents=True,exist_ok=True)
    with (a.output/'.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        execute(a)


def execute(a):
    if f.money(a.balance)<=0:
        raise ValueError('positive opening balance required')
    manifest=inputs.load_manifest()
    rows=manifest['months'][:inputs.MONTHS.index(a.through)+1]
    months=[r['month'] for r in rows]
    receipt=code_receipt(manifest,a.profile,a.balance)
    receipt['through']=a.through
    if a.execution_model==MODEL:
        receipt['execution_model']=MODEL
        receipt['execution_contract']=CONTRACT
    receipt=json.loads(f.encode(receipt))
    if a.stop_after and a.stop_after not in months:
        raise ValueError('stop-after outside horizon')
    identity=f.digest(receipt)
    output=a.output
    output.mkdir(parents=True,exist_ok=True)
    if (output/'run.json').exists() and read_json(output/'run.json')!=receipt:
        raise ValueError('run identity mismatch')
    write_json(output/'run.json',receipt)
    ledger,estate,sstate,parent,summaries=restore(output,identity,months,a.resume_sha256)
    scanner=Scanner(receipt['input_manifest_sha256'],sstate)
    windows=load_windows()
    engine_type=EventReplay if a.execution_model==MODEL else Replay
    engine=engine_type(ledger,lambda x:None,windows,a.profile,estate)
    # Every month is atomic: directory appears only after all bytes and state
    # have been written and reconciled. A failed attempt can repeat the month.
    def progress():
        completed=[r['month'] for r in summaries]
        write_json(output/'progress.json',dict(expected_months=months,completed_months=completed,
            missing_months=[m for m in months if m not in completed],
            empty_months=[r['month'] for r in summaries if r['status']=='EMPTY'],
            checkpoint_sha256=parent))
    progress()
    for row in rows[len(summaries):]:
        month=row['month']
        stage=output/('.'+month+'.partial')
        if stage.exists():
            shutil.rmtree(stage)
        stage.mkdir()
        counters=Counter()
        with tempfile.TemporaryDirectory(prefix='algin-g-') as tmp, \
             (stage/'events.jsonl').open('w',encoding='utf-8') as events, \
             (stage/'decisions.jsonl').open('w',encoding='utf-8') as decisions:
            raw,bars=inputs.prepare_month(row,Path(tmp),a.aggregator.resolve(),a.input_dir)
            ledger.sink=sink(events)
            def trace(item):
                if item['kind']=='DECISION':
                    counters[item['status']]+=1
                sink(decisions)(item)
            engine.trace=trace
            if engine.clock is None:
                engine.start(inputs.month_boundary(month),a.balance)
            summary=process_month(row,raw,bars,scanner,engine,trace,month==months[-1])
        summary['decisions']=dict(counters)
        summary['ledger_seq']=ledger.seq
        summary['cash_known']=amount(ledger.state['balance'])
        write_json(stage/'summary.json',summary)
        write_json(stage/'state.json',dict(scanner=scanner.state(),engine=engine.state()))
        artifacts={k:inputs.sha(stage/k) for k in ('events.jsonl','decisions.jsonl','state.json','summary.json')}
        write_json(stage/'checkpoint.json',dict(schema=SCHEMA,month=month,identity=identity,parent=parent,
                                                ledger_sha256=ledger.digest,ledger_seq=ledger.seq,files=artifacts))
        stage.rename(output/month)
        parent=inputs.sha(output/month/'checkpoint.json')
        summaries.append(summary)
        progress()
        print(f'{month} COMPLETE ticks={summary["ticks"]} bars={summary["bars"]} candidates={summary["scanner_counts"].get("CANDIDATE",0)} checkpoint={parent}',flush=True)
        if a.stop_after==month and month!=months[-1]:
            return
    if len(summaries)!=len(rows):
        raise ValueError('incomplete month prefix')
    totals=Counter()
    for summary in summaries:
        totals.update(summary['decisions'])
    unresolved=bool(engine.halted)
    result=dict(status='RESEARCH_HALTED_UNKNOWN' if unresolved else 'RESEARCH_COMPLETE_MODEL_ONLY',
        expected_months=months, completed_months=[r['month'] for r in summaries],
        missing_months=[m for m in months if m not in {r['month'] for r in summaries}],
        empty_months=[r['month'] for r in summaries if r['status']=='EMPTY'],
        totals=dict(ticks=sum(r['ticks'] for r in summaries),bars=sum(r['bars'] for r in summaries),
                    candidates=sum(r['scanner_counts'].get('CANDIDATE',0) for r in summaries)),
        decisions=dict(totals), halt=engine.halted, known_cash=amount(ledger.state['balance']),
        final_nav=None if unresolved else amount(f.value(ledger.state,inputs.instant(engine.clock))[0]),
        performance_certified=False, broker_verified=False, research_only=True,
        checkpoint_sha256=parent, ledger_sha256=ledger.digest, identity=identity)
    if a.execution_model==MODEL:
        result['execution_model']=MODEL
        result['conditional_on_observed_events']=True
    write_json(output/'result.json',result)
    print(f.encode(result),flush=True)


if __name__=='__main__':
    main()
