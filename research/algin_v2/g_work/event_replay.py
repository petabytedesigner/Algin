"""G.6 approved conditional event-driven research replay; never a broker adapter.

Same entry, sizing, exit, fee and F ledger as strict. Event stream completeness
and positive-spread-only execution are assumptions, not proven broker facts.
"""
from datetime import datetime, timedelta
from decimal import Decimal as D
from .inputs import instant, millis
from .replay import Replay, POLICY, stamp

MODEL = 'EVENT_DRIVEN_MT5_V1'
STRICT = 'STRICT_B4'
CONTRACT = {
    'source': 'unchanged immutable MT5 COPY_TICKS_INFO',
    'coverage': 'conditional complete observed event stream; gap is not heartbeat',
    'entry': 'unchanged strict freshness, pending expiry and quote validity',
    'position': 'positive spread only modeled marks, SL/TP; zero indications logged',
    'zero_touch': 'record uncertainty; conditional no execution on zero; no risk release until modeled positive quote exit',
    'gap': 'log threshold crossing, no synthetic price or gap fill',
    'financing': 'same scheduled debit and horizon; F stale marks remain unknown',
    'unresolved': 'halt on genuine integrity, margin, financing horizon or open horizon failure',
    'certification': False,
}


class EventReplay(Replay):
    def __init__(self, ledger, trace, windows, profile='RESEARCH_OFF', state=None):
        super().__init__(ledger, trace, windows, profile, state)
        self.gap_anchor = None if state is None else state['gap_anchor']
        if state is not None and state['execution_model'] != MODEL:
            raise ValueError('event model checkpoint identity mismatch')

    def state(self):
        return dict(super().state(), execution_model=MODEL, gap_anchor=self.gap_anchor)

    def quality(self, t, reason, **evidence):
        self.trace(dict(kind='QUOTE_QUALITY', time=stamp(t), reason=reason,
                        setup_id=self.position['candidate']['setup_id'], **evidence))

    def advance(self, t):
        if t < self.clock:
            raise ValueError('replay time regression')
        if self.halted:
            self.clock = t
            return
        # Same strict order for pending, UTC day and financing. Gap is diagnostic
        # only for an open position and emitted once per prior raw quote.
        while True:
            day = millis(datetime.fromisoformat(self.ledger.state['day']).replace(
                tzinfo=instant(0).tzinfo) + timedelta(days=1))
            events = [(day, 1, 'DAY')]
            if self.pending:
                p = self.pending
                stale = p['ready'] + POLICY.max_quote_gap_seconds*1000 + 1
                deadline = min(p['expires'], stale)
                events.append((deadline, 0, 'NO_ENTRY_EXPIRED' if deadline == p['expires']
                               else 'NO_ENTRY_STALE_QUOTE'))
            if self.position:
                events.append((self.next_rollover(), 2, 'ROLLOVER'))
                if self.gap_anchor != self.last_quote[:2]:
                    events.append((self.last_quote[0]+POLICY.max_quote_gap_seconds*1000+1,
                                   3, 'QUOTE_GAP'))
            when, _, kind = min(events)
            if when > t:
                break
            if when < self.clock:
                raise ValueError('overdue event')
            self.clock = when
            if kind == 'DAY':
                self.ledger.event('DAY', when)
            elif kind == 'ROLLOVER':
                p = self.position
                if p['rollovers'] >= POLICY.max_rollovers:
                    self.halt(when, 'FINANCING_HORIZON_EXCEEDED')
                else:
                    self.ledger.transaction('FINANCING', when, trade=p['trade'],
                                            amount=str(-D(POLICY.rollover_debit)), **p['identity'])
                    p['rollovers'] += 1
            elif kind == 'QUOTE_GAP':
                self.gap_anchor = self.last_quote[:2]
                self.quality(when, 'RAW_GAP_OVER_20S', last_quote=list(self.last_quote))
            else:
                self.reject(when, kind)
            if self.ledger.state['halt'] and not self.halted:
                self.halt(when, self.ledger.state['halt'], already_halted=True)
            if self.halted:
                break
        self.clock = t

    def quote(self, q):
        t, ordinal, b, a, flags = q
        bid, ask = D(b), D(a)
        if not bid.is_finite() or not ask.is_finite() or not 0 < bid <= ask:
            raise ValueError('malformed/crossed source quote')
        # Advance first: no lookahead, no resurrection after true halt/expiry.
        self.advance(t)
        if self.last_quote is not None and (t, ordinal) <= tuple(self.last_quote[:2]):
            raise ValueError('quote order/ordinal')
        if self.position and not self.halted:
            if self.gap_anchor == self.last_quote[:2]:
                self.quality(t, 'RAW_GAP_ENDED', gap_ms=t-self.last_quote[0],
                             prior_quote=list(self.last_quote), next_quote=list(q))
            if bid == ask:
                p = self.position
                long = p['candidate']['direction'] == 'LONG'
                stop, target = D(p['plan']['stop']), D(p['plan']['target_gross'])
                sl = bid <= stop if long else ask >= stop
                tp = bid >= target if long else ask <= target
                self.quality(t, 'ZERO_SPREAD_OBSERVED', quote=list(q), stop_touched=sl,
                             target_touched=tp, conditional_execution=False)
                self.last_quote = list(q)
                return
        # Reuse unchanged strict entry/exit math. Super advance(t) is idempotent.
        super().quote(q)
