"""GJ.0 read-only observer of the frozen Scanner. No changed rules or fill simulation."""
import argparse
import hashlib
import json
import tempfile
from collections import Counter, defaultdict
from fractions import Fraction as F
from pathlib import Path
from unittest.mock import patch

from research.algin_v2.g_work import inputs, signals
from research.algin_v2.dh_work import model as dh
from strategy.ema_engine import EMAEngine
from strategy.trend_engine import TrendEngine
from strategy.candle_rules import CandleRules
from strategy.pattern_filters import PatternFilters
from .audit_trace import (ARCHIVE, MONTHS, SCANNER, canonical, depth, depth_class,
                          lines, open_verified, read_json, require, sha)

# Every observer returns the exact original result. Neither snapshots, grades,
# state transitions nor candidate eligibility are modified.
ORIGINAL_GATE = signals.confirmation_gate
ORIGINAL_RETEST = dh.retest

def gate_details(history, direction):
    bars=[{k:float(F(b[k])) for k in ('open','high','low','close')} for b in history]
    closes=[b['close'] for b in bars]
    e=EMAEngine(); a=dh.atr(history)
    if a<=0:
        return {'ATR_UNAVAILABLE'}
    t=TrendEngine().evaluate(closes[-1],e.ema(closes,20),e.ema(closes,50),float(a))
    wanted='UP' if direction=='LONG' else 'DOWN'
    failures=set()
    if t.direction!=wanted:failures.add('EMA_DIRECTION')
    if t.is_overextended:failures.add('OVEREXTENDED')
    if t.in_reset_zone:failures.add('RESET')
    if CandleRules().evaluate(bars[-1]).is_doji:failures.add('DOJI')
    p=PatternFilters().check(bars,float(a),wanted)
    if not p.is_valid:failures.add('PATTERN:'+p.reason)
    return failures

def retest_details(s,b):
    snapshot={'low':s.low,'high':s.high,'direction':s.direction}
    d=depth(snapshot,b)
    o,h,l,c=[F(b[k]) for k in ('open','high','low','close')]
    body=abs(c-o)
    direction_close=(c>o and c>F(s.high)) if s.direction=='LONG' else (c<o and c<F(s.low))
    invalid=c<F(s.low) if s.direction=='LONG' else c>F(s.high)
    doji=not body or h<=l or body/(h-l)<F(1,5)
    wick=max(h-max(o,c),min(o,c)-l)>3*body
    return depth_class(d), direction_close, doji, wick, invalid

def scan(archive, aggregator, output, input_dir=None):
    manifest=inputs.load_manifest()
    dataset_sha=inputs.sha(inputs.MANIFEST)
    scanner=signals.Scanner(dataset_sha)
    gate_flags=Counter(); first_flags=defaultdict(Counter); joint_flags=Counter()
    gate_status=Counter(); retest_attempt=Counter(); coverage=Counter()
    depth_seen=defaultdict(set); shape_seen=defaultdict(set)
    terminal=defaultdict(Counter); yearly=defaultdict(Counter); terminal_depth=Counter()
    seen=set(); verified=[]; gate_events=[]; attempt_ids=defaultdict(set)
    current_month=None
    def observed_gate(history,direction):
        original=ORIGINAL_GATE(history,direction)
        status=original['status']; flags=gate_details(history,direction)
        gate_status[status]+=1
        gate_flags.update(flags); first_flags[status].update(flags)
        joint_flags['+'.join(sorted(flags)) or 'NONE']+=1
        yearly[current_month[:4]]['gate:'+status]+=1
        gate_events.append({'month':current_month,'bar_time':history[-1]['time'],
                            'direction':direction,'status':status,'observed_flags':sorted(flags)})
        return original
    def observed_retest(s,b):
        original=ORIGINAL_RETEST(s,b)
        key=(s.setup_id,b['time'])
        if key not in seen:
            seen.add(key); attempt_ids[s.setup_id].add(b['time'])
            dc, direction_close, doji, wick, invalid = retest_details(s,b)
            depth_seen[s.setup_id].add(dc)
            if not invalid and direction_close and not doji and not wick:
                shape_seen[s.setup_id].add(dc)
            retest_attempt['first_reason:'+original[1]]+=1
            retest_attempt['depth:'+dc]+=1
            retest_attempt['all_attempts']+=1
            if invalid:retest_attempt['structural_cross']+=1
        return original
    with open_verified(archive,ARCHIVE) as z, patch.object(signals,'confirmation_gate',observed_gate), patch.object(dh,'retest',observed_retest):
        receipt=read_json(z,'run.json')
        require(receipt['input_manifest_sha256']==dataset_sha,'input identity mismatch')
        for row in manifest['months']:
            current_month=row['month']
            expected=lines(z,current_month+'/decisions.jsonl')
            expected_trace=[x for x in expected if x['kind'] in SCANNER]
            expected_candidates=[x['candidate'] for x in expected if x['kind']=='CANDIDATE']
            expected_counts=read_json(z,current_month+'/summary.json')['scanner_counts']
            actual=[]; candidates=[]; counts=Counter()
            def note(x):
                k=x['kind'];counts[k]+=1
                if k in SCANNER:
                    actual.append(x)
                    if k in ('EXPIRED','INVALIDATED','SUPERSEDED','UNKNOWN','CONSUMED'):
                        sid=x['setup_id'];terminal[k]['setups']+=1
                        terminal[k].update('ever_depth:'+v for v in depth_seen[sid])
                        terminal[k].update('ever_shape_plus_depth:'+v for v in shape_seen[sid])
                        if k=='EXPIRED':
                            terminal_depth['attempt_count:'+str(len(attempt_ids[sid]))]+=1
            with tempfile.TemporaryDirectory(prefix='algin-gj-') as tmp:
                _, bars=inputs.prepare_month(row,Path(tmp),aggregator,input_dir)
                for b in bars:
                    raw, o, h, l, c, n, zero, first, last, gap=b
                    t=inputs.utc_ms(raw)//1000
                    if scanner.history and t!=dh.ts(scanner.history[-1]['time'])+dh.Q:
                        delta=t-dh.ts(scanner.history[-1]['time'])
                        coverage['discontinuity_resets']+=1
                        coverage['gap_le_60min' if delta<=3600 else 'gap_gt_60min']+=1
                    if n<=1 or zero==n:
                        coverage['unusable_bars']+=1
                        if n<=1:coverage['single_or_no_tick']+=1
                        if zero==n:coverage['zero_only']+=1
                    candidate=scanner.feed(b,note)
                    if candidate:candidates.append(candidate)
            require(actual==expected_trace,'scanner trace divergence: '+current_month)
            require(candidates==expected_candidates,'candidate payload divergence: '+current_month)
            require(counts['WARMUP']==expected_counts.get('WARMUP',0),'warmup divergence')
            verified.append(dict(month=current_month,trace_events=len(actual),
               trace_sha256=hashlib.sha256(b''.join(canonical(x)+b'\n' for x in actual)).hexdigest(),
               candidates=len(candidates),bars=len(bars)))
            print(current_month,'exact trace + candidate parity',len(actual),len(candidates),flush=True)
    require([v['month'] for v in verified]==MONTHS,'incomplete diagnostics')
    require(sum(gate_status.values())==sum(v['setups'] for k,v in terminal.items() if k=='CONSUMED'),'gate observation parity')
    report=dict(schema=1,status='DIAGNOSTIC_PARITY_ONLY',archive_sha256=ARCHIVE,
                source_manifest_sha256=dataset_sha,months=verified,
                retest_attempts=dict(retest_attempt),terminal_setup_depths={k:dict(v) for k,v in terminal.items()},
                expired_attempt_counts=dict(terminal_depth),coverage=dict(coverage),
                gate_status=dict(gate_status),gate_flags=dict(gate_flags),
                gate_flags_by_first_status={k:dict(v) for k,v in first_flags.items()},
                gate_joint_flags=dict(joint_flags),gate_events=gate_events,
                yearly={k:dict(v) for k,v in yearly.items()},
                limits=['overlapping flags are not additive counts','shape plus depth is an observed bar, not a counterfactual setup or fill',
                        'baseline state transitions determine which bars were observed','no changed rule, no broker certification'])
    output.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
    print(json.dumps({k:report[k] for k in ['gate_status','gate_flags_by_first_status','coverage','retst_attempts'] if k in report},sort_keys=True))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path,required=True);p.add_argument('--aggregator',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--input-dir',type=Path)
    a=p.parse_args();scan(a.archive,a.aggregator.resolve(),a.output,a.input_dir)
if __name__=='__main__':main()
