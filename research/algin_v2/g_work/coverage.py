"""G.5–G.9 diagnostic: verify quote coverage and replay each candidate independently.

Do not substitute independent episodes for a continuous capital/risk ledger. The
strict B.4 contract remains unchanged. No zero-spread fills, interpolation,
forward filling, lookahead, broker I/O, or release of unresolved reservations.
"""
import argparse
from collections import Counter
from decimal import Decimal as D
import json
from pathlib import Path
import tempfile
from research.algin_v2.f_work import model as f
from research.algin_v2.e_work import policy as e
from . import inputs, run
from .replay import Ledger, Replay, POLICY, amount, stamp
from .signals import Scanner

LIMIT = POLICY.max_quote_gap_seconds * 1000
BALANCE = '10000'
SCENARIO = 'INDEPENDENT_STRICT_B4_EPISODES_NOT_PORTFOLIO'


def zero_quote(q):
    b, a = q[2:4]
    # The audited aggregator has already checked decimal syntax and 0 < b <= a.
    if b == a:
        return True
    if len(b) == len(a) == 10 and b[1] == a[1] == '.':
        return False
    return D(b) == D(a)


def evidence(q):
    return dict(time=stamp(q[0]), ordinal=q[1], bid=q[2], ask=q[3],
                raw_flags=q[4]) if q is not None else None


class Coverage:
    """Whole-stream counts. Cross-month intervals are attributed to the next tick."""
    def __init__(self):
        self.previous = self.positive = None
        self.zero_run = 0
        self.zero_start = None
        self.all = Counter()
        self.flags = Counter()
        self.month = Counter()
        self.month_flags = Counter()

    def bump(self, key, n=1):
        self.all[key] += n
        self.month[key] += n

    def maximum(self, key, n):
        self.all[key] = max(self.all[key], n)
        self.month[key] = max(self.month[key], n)

    def observe(self, q, zero):
        t = q[0]
        self.bump('ticks')
        if self.previous is not None:
            dt = t - self.previous[0]
            if dt < 0 or tuple(q[:2]) <= tuple(self.previous[:2]):
                raise ValueError('non-monotonic tick/ordinal')
            self.maximum('max_raw_gap_ms', dt)
            if dt > LIMIT:
                self.bump('raw_gaps_over_20s')
            if dt == 0:
                self.bump('same_millisecond')
        if zero:
            self.bump('zero')
            self.flags[str(q[4])] += 1
            self.month_flags[str(q[4])] += 1
            if self.zero_run == 0:
                self.zero_start = t
                self.bump('zero_runs_started')
            self.zero_run += 1
            self.maximum('max_zero_run_ticks', self.zero_run)
            self.maximum('max_zero_run_span_ms', t - self.zero_start)
        else:
            self.bump('positive')
            if self.positive is not None:
                dt = t - self.positive[0]
                self.maximum('max_positive_gap_ms', dt)
                if dt > LIMIT:
                    self.bump('positive_gaps_over_20s')
                    self.bump('positive_gaps_with_zero_over_20s' if self.zero_run else
                              'positive_gaps_without_zero_over_20s')
                if self.zero_run:
                    self.bump('positive_pairs_with_intervening_zero')
                    self.maximum('max_zero_bracket_ms', dt)
            self.positive = q
            self.zero_run = 0
            self.zero_start = None
        self.previous = q

    def finish_month(self):
        report = dict(counts=dict(self.month), zero_flags=dict(self.month_flags))
        self.month.clear()
        self.month_flags.clear()
        return report


class Episode:
    """One candidate, independent flat synthetic account, same strict E/Ë/F."""
    def __init__(self, t, candidate, previous, windows, output):
        self.ident = candidate['setup_id']
        self.candidate = candidate
        self.trace = []
        self.events = []
        self.ledger = Ledger(self.events.append)
        self.engine = Replay(self.ledger, self.trace.append, windows, 'RESEARCH_OFF')
        self.output = output
        self.prior = evidence(previous)
        if previous is not None and previous[0] >= t:
            raise ValueError('lookahead at candidate')
        self.engine.start(previous[0] if previous else t, BALANCE)
        if previous is not None:
            self.engine.quote(previous)
        self.engine.signal(t, candidate)

    @property
    def done(self):
        return self.engine.halted is not None or not self.engine.active

    def finish(self):
        if not self.done:
            raise ValueError('active episode cannot be finalized')
        # Independent verification of the exact event chain and state.
        state = f.initial()
        digest = '0' * 64
        for n, entry in enumerate(self.events, 1):
            event = entry['event']
            if n != entry['seq'] or event['id'] != str(n):
                raise ValueError('episode sequence')
            f.apply(state, event)
            digest = f.digest([digest, n, event])
            if digest != entry['hash']:
                raise ValueError('episode event chain')
        if state != self.ledger.state or digest != self.ledger.digest:
            raise ValueError('episode reconciliation')
        snap = f.snap(state)
        entered = any(x['event']['kind'] == 'OPEN' for x in self.events)
        if self.engine.halted:
            status = 'CENSORED_UNKNOWN'
            if snap['nav'] is not None:
                raise ValueError('halt must not imply known NAV')
        elif entered:
            if len(snap['closed']) != 1 or snap['trade'] is not None or snap['reserved_risk']:
                raise ValueError('unreconciled terminal episode')
            status = 'RESOLVED_MODELED'
        else:
            if snap['reserved_risk'] or snap['trade'] is not None or snap['closed']:
                raise ValueError('unreconciled no-entry episode')
            status = 'NO_ENTRY'
        decisions = [x for x in self.trace if x['kind'] == 'DECISION']
        report = dict(setup_id=self.ident, decision_time=self.candidate['decision_time'],
                      grade=self.candidate['grade'], direction=self.candidate['direction'],
                      prior_quote=self.prior, status=status, entered=entered,
                      final_decision=decisions[-1]['status'], halt=self.engine.halted,
                      known_cash=amount(snap['balance']), nav=amount(snap['nav']) if snap['nav'] is not None else None,
                      net=amount(snap['closed'][0]['net']) if status == 'RESOLVED_MODELED' else None,
                      risk_reserved=amount(snap['reserved_risk']), ledger_events=len(self.events),
                      ledger_sha256=digest, scenario=SCENARIO)
        folder = self.output / self.ident
        folder.mkdir()
        write = run.write_json
        write(folder/'candidate.json', self.candidate)
        write(folder/'trace.json', self.trace)
        with (folder/'events.jsonl').open('w', encoding='utf-8') as out:
            for entry in self.events:
                out.write(f.encode(entry)+'\n')
        report['files'] = {k:inputs.sha(folder/k) for k in ('candidate.json','trace.json','events.jsonl')}
        write(folder/'result.json', report)
        return report


def run_audit(output, aggregator, input_dir=None):
    # New diagnostic runs only, so a failed run cannot silently re-use mixed state.
    output.mkdir(parents=True, exist_ok=False)
    episodes_dir = output/'episodes'
    episodes_dir.mkdir()
    manifest = inputs.load_manifest()
    receipt = run.code_receipt(manifest, 'RESEARCH_OFF', BALANCE)
    receipt.update(audit_scenario=SCENARIO, strict_b4=True, portfolio_performance=False)
    run.write_json(output/'run.json', receipt)
    scanner = Scanner(receipt['input_manifest_sha256'])
    windows = run.load_windows()
    audit = Coverage()
    episodes = []
    reports = []
    seen = set()
    months = []
    parent = inputs.sha(output/'run.json')
    previous = None

    def finish_done():
        for ep in episodes[:]:
            if ep.done:
                reports.append(ep.finish())
                episodes.remove(ep)

    def begin(t, candidate):
        ident = candidate['setup_id']
        if ident in seen:
            raise ValueError('duplicate candidate')
        seen.add(ident)
        episodes.append(Episode(t, candidate, previous, windows, episodes_dir))
        finish_done()

    for row in manifest['months']:
        month = row['month']
        start, end = inputs.month_boundary(month), inputs.month_boundary(inputs.following(month))
        with tempfile.TemporaryDirectory(prefix='algin-g-coverage-') as temp:
            raw, bars = inputs.prepare_month(row, Path(temp), aggregator, input_dir)
            scanner_counts = Counter()
            def trace(item):
                scanner_counts[item['kind']] += 1
            candidates = []
            for bar in bars:
                c = scanner.feed(bar, trace)
                if c:
                    t = inputs.millis(e.utc(c['decision_time']))
                    if not start < t <= end:
                        raise ValueError('candidate month boundary')
                    candidates.append((t,c))
            pending = iter(candidates)
            next_candidate = next(pending, None)
            first = audit.all['ticks']
            first_zero = audit.all['zero']
            for q in inputs.ticks(raw):
                if not start <= q[0] < end:
                    raise ValueError('quote outside raw month')
                while next_candidate is not None and next_candidate[0] <= q[0]:
                    begin(*next_candidate)
                    next_candidate = next(pending, None)
                audit.observe(q, zero_quote(q))
                for ep in episodes:
                    ep.engine.quote(q)
                if episodes:
                    finish_done()
                previous = q
            while next_candidate is not None:
                begin(*next_candidate)
                next_candidate = next(pending, None)
            for ep in episodes:
                if month == inputs.MONTHS[-1]:
                    ep.engine.end(end)
                else:
                    ep.engine.advance(end)
            finish_done()
            if (audit.all['ticks']-first,audit.all['zero']-first_zero) != (row['rows'],row['zero_ticks']):
                raise ValueError('independent tick counts do not match manifest')
            report = audit.finish_month()
            report.update(month=month, bars=len(bars), zero_only_bars=sum(b[5]==b[6] for b in bars),
                          mixed_bars=sum(0<b[6]<b[5] for b in bars),
                          positive_only_bars=sum(b[6]==0 for b in bars),
                          candidate_count=len(candidates), scanner_counts=dict(scanner_counts),
                          raw_sha256=row['raw_sha256'], previous_report_sha256=parent,
                          completed_episode_count=len(reports), active_episode_count=len(episodes))
            path = output/(month+'.json')
            run.write_json(path, report)
            parent = inputs.sha(path)
            months.append(dict(month=month, report_sha256=parent, **report['counts'],
                               bars=len(bars), candidates=len(candidates),
                               zero_only_bars=report['zero_only_bars'], mixed_bars=report['mixed_bars'],
                               positive_only_bars=report['positive_only_bars']))
            print('G_COVERAGE_MONTH', month, 'ticks', report['counts']['ticks'],
                  'zero', report['counts'].get('zero',0), 'candidates', len(candidates), flush=True)
    if episodes or len(seen) != len(reports) or len(months) != len(inputs.MONTHS):
        raise ValueError('incomplete coverage')
    outcomes = Counter(x['status'] for x in reports)
    reports.sort(key=lambda x:(x['decision_time'],x['setup_id']))
    result = dict(scenario=SCENARIO, continuous_performance=False, final_nav=None,
                  source_coverage_certified=False, broker_verified=False, source=dict(audit.all),
                  zero_flags=dict(audit.flags), completed_months=len(months),
                  bar_total=sum(x['bars'] for x in months),
                  zero_only_bars=sum(x['zero_only_bars'] for x in months),
                  mixed_bars=sum(x['mixed_bars'] for x in months),
                  positive_only_bars=sum(x['positive_only_bars'] for x in months),
                  candidates=len(seen), outcomes=dict(outcomes),
                  entered=sum(x['entered'] for x in reports), unresolved=sum(x['status']=='CENSORED_UNKNOWN' for x in reports),
                  terminal_reasons=dict(Counter(x['halt']['reason'] if x['halt'] else x['final_decision'] for x in reports)),
                  verified_event_count=sum(x['ledger_events'] for x in reports),
                  month_chain_sha256=parent,
                  episodes=[dict(**{k:v for k,v in x.items() if k not in ('files','prior_quote')},
                                 result_sha256=inputs.sha(episodes_dir/x['setup_id']/'result.json')) for x in reports],
                  months=months)
    run.write_json(output/'result.json',result)
    print('G_COVERAGE_RESULT', f.encode({k:v for k,v in result.items() if k not in ('months','episodes')}), flush=True)
    for ep in reports:
        print('G_EPISODE_RESULT', f.encode({k:ep[k] for k in (
              'setup_id','decision_time','status','entered','final_decision','halt','net','risk_reserved','ledger_events','ledger_sha256')}), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--aggregator', type=Path, required=True)
    p.add_argument('--input-dir', type=Path)
    a = p.parse_args()
    run_audit(a.output, a.aggregator.resolve(), a.input_dir)


if __name__ == '__main__':
    main()
