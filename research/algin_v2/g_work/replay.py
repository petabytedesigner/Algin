"""Chronological E -> Ë -> F integration. No broker transport."""
from dataclasses import asdict, replace
from datetime import datetime, timedelta, time
from decimal import Decimal as D
from zoneinfo import ZoneInfo
from research.algin_v2.e_work import policy as e
from research.algin_v2.ee_work import model as ee
from research.algin_v2.f_work import model as f
from .inputs import instant, millis

POLICY = replace(ee.Policy(), variable_cost_per_unit_side='.00001')
NY = ZoneInfo('America/New_York')
RULES = dict(instrument='EUR_USD', kind='CURRENCY', pip_location=-4,
             display_precision=5, units_precision=0, minimum_trade_size='1',
             maximum_order_units='1000000', maximum_position_size='0',
             margin_rate=POLICY.margin_rate)
COSTS = dict(verified_for_scenario=True, includes_financing_and_partial_costs=True,
             entry_bound_pips='2', exit_slippage_pips=POLICY.exit_slip_pips,
             fixed_cost_home=str(2*D(POLICY.commission_per_side) + POLICY.max_rollovers*D(POLICY.rollover_debit)),
             variable_cost_per_unit_home=str(2*D(POLICY.variable_cost_per_unit_side)),
             loss_conversion_upper='1', margin_conversion_upper='2')


def stamp(ms):
    return instant(ms).isoformat()


def amount(v):
    return format(D(v).normalize(), 'f')


def quote_dict(q):
    return dict(time=stamp(q[0]), ordinal=q[1], bid=q[2], ask=q[3],
                tradeable=None, tradeability='ASSUMED_POSITIVE_SPREAD_RESEARCH',
                loss_conversion='1', margin_conversion=q[3])


class Ledger:
    """F reducer applied once per event, with independent reproducible chain."""
    def __init__(self, sink, state=None, seq=0, digest='0'*64):
        self.state = f.initial() if state is None else state
        self.seq = seq
        self.digest = digest
        self.sink = sink

    def event(self, kind, t, **data):
        self.seq += 1
        item = dict(id=str(self.seq), kind=kind, time=stamp(t), **data)
        f.apply(self.state, item)
        self.digest = f.digest([self.digest, self.seq, item])
        self.sink(dict(seq=self.seq, hash=self.digest, event=item))

    def transaction(self, kind, t, **data):
        self.event(kind, t, tx='sim-'+str(self.seq+1),
                   evidence='SYNTHETIC_TRANSACTION', **data)


class Replay:
    def __init__(self, ledger, trace, windows, profile='RESEARCH_OFF', state=None):
        self.ledger = ledger
        self.trace = trace
        self.windows = windows
        self.profile = profile
        self.clock = None
        self.last_quote = None
        self.pending = None
        self.position = None
        self.halted = None
        if state:
            for key in ('clock', 'last_quote', 'pending', 'position', 'halted'):
                setattr(self, key, state[key])

    @property
    def active(self):
        return self.pending is not None or self.position is not None

    def state(self):
        return {k: getattr(self, k) for k in ('clock','last_quote','pending','position','halted')}

    def start(self, t, balance):
        self.ledger.event('START', t, balance=amount(balance))
        self.clock = t

    def record(self, t, ident, status, **extra):
        self.trace(dict(kind='DECISION', time=stamp(t), setup_id=ident, status=status, **extra))

    def reject(self, t, reason):
        p = self.pending
        self.ledger.event('IN_FLIGHT', t, **p['identity'])
        self.ledger.transaction('CANCELLED', t, **p['identity'])
        self.record(t, p['candidate']['setup_id'], reason)
        self.pending = None

    def halt(self, t, reason, already_halted=False, **evidence):
        if self.halted:
            return
        if not already_halted:
            self.ledger.event('HALT', t, reason=reason)
        self.halted = dict(time=stamp(t), reason=reason, **evidence)
        if self.position:
            self.record(t, self.position['candidate']['setup_id'], 'UNRESOLVED_POSITION', reason=reason)
        if self.pending:
            self.record(t, self.pending['candidate']['setup_id'], 'UNRESOLVED_PENDING', reason=reason)
        self.trace(dict(kind='HALT', **self.halted))

    def next_rollover(self):
        local = instant(self.clock).astimezone(NY)
        day = local.date()
        while True:
            candidate = millis(datetime.combine(day, time(17), NY))
            if day.weekday() < 5 and candidate > self.clock:
                return candidate
            day += timedelta(days=1)

    def advance(self, t):
        if t < self.clock:
            raise ValueError('replay time regression')
        if self.halted:
            self.clock = t
            return
        # Precedence: exclusive expiry, day boundary, rollover, gap, then decision/quote.
        while True:
            day = millis(datetime.fromisoformat(self.ledger.state['day']).replace(tzinfo=instant(0).tzinfo) + timedelta(days=1))
            events = [(day, 1, 'DAY')]
            if self.pending:
                p = self.pending
                stale = p['ready'] + POLICY.max_quote_gap_seconds*1000 + 1
                deadline = min(p['expires'], stale)
                events.append((deadline, 0, 'NO_ENTRY_EXPIRED' if deadline == p['expires'] else 'NO_ENTRY_STALE_QUOTE'))
            if self.position:
                events.append((self.next_rollover(), 2, 'ROLLOVER'))
                events.append((self.last_quote[0]+POLICY.max_quote_gap_seconds*1000+1, 3, 'QUOTE_GAP'))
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
                if when-self.last_quote[0] > POLICY.max_quote_gap_seconds*1000:
                    self.halt(when, 'QUOTE_GAP_BEFORE_ROLLOVER')
                elif p['rollovers'] >= POLICY.max_rollovers:
                    self.halt(when, 'FINANCING_HORIZON_EXCEEDED')
                else:
                    self.ledger.transaction('FINANCING', when, trade=p['trade'],
                                            amount=amount(-D(POLICY.rollover_debit)), **p['identity'])
                    p['rollovers'] += 1
                    if self.ledger.state['halt']:
                        self.halt(when, self.ledger.state['halt'], already_halted=True)
            elif kind == 'QUOTE_GAP':
                self.halt(when, kind)
            else:
                self.reject(when, kind)
            if self.halted:
                break
        self.clock = t

    def request(self, candidate, t, q):
        state = self.ledger.state
        # Evaluated while flat, before reservation, or on the same pending
        # reservation at fill; there cannot be a second modeled exposure.
        nav, margin = f.value(state, instant(t))
        cursor = str(self.ledger.seq)
        account = dict(account_id='SYNTHETIC', currency='USD', time=stamp(t),
            read_started_at=stamp(t), verified=nav is not None and state['day_start_nav'] is not None,
            unresolved_accounted=True, generation_consistent=True, transaction_id=cursor,
            reconciled_cursor=cursor, balance=amount(state['balance']),
            nav=amount(nav) if nav is not None else None,
            margin_available=amount(nav-margin) if nav is not None else None,
            margin_used=amount(margin) if margin is not None else None,
            open_count=0, pending_count=0, peak_nav=amount(state['peak']),
            day_start_nav=amount(state['day_start_nav']) if state['day_start_nav'] is not None else None,
            daily_loss_home=amount(state['daily_loss']), loss_streak=state['streak'])
        s = candidate['snapshot']
        signal = dict(complete=True, data_verified=True, clock='MT5_UTC_CANDIDATE',
            clock_certified=False, confirmation_start=candidate['confirmation']['time'],
            confirmation_close=candidate['confirmation_closed_at'], decision_time=candidate['decision_time'],
            grade=candidate['grade'], direction=candidate['direction'], score=candidate['score'],
            setup_id=candidate['setup_id'], atr_confirmation=candidate['atr_confirmation'],
            zone_low=s['low'], zone_high=s['high'])
        return dict(mode='HISTORICAL_RESEARCH', profile=self.profile, instrument='EUR_USD',
            clock_assumption='MT5_UTC_CANDIDATE_EUROPE_HELSINKI', broker_verified=False,
            now=stamp(t), signal=signal, quote=quote_dict(q), account=account, reservations=[],
            news={'windows': self.windows, 'verified':False, 'point_in_time':False}, rules=RULES, costs=COSTS)

    def plan(self, candidate, t, q):
        return e.replay_adapter(self.request(candidate,t,q))

    def signal(self, t, candidate):
        self.advance(t)
        ident = candidate['setup_id']
        self.trace(dict(kind='CANDIDATE', time=stamp(t), candidate=candidate,
                        retrospective_news_mask=any(e.utc(a)<=instant(t)<e.utc(b) for a,b in self.windows)))
        if self.halted:
            self.record(t, ident, 'EXCLUDED_AFTER_HALT', reason=self.halted['reason'])
            return
        candle = candidate['confirmation_closed_at']
        self.ledger.event('OBSERVE', t, candle=candle)
        def deny(reason):
            self.ledger.event('DECIDE_NO_ORDER', t, candle=candle, reason=reason)
            self.record(t, ident, reason)
        if self.active:
            deny('NO_ENTRY_POSITION_OR_PENDING')
            return
        if self.last_quote is None:
            deny('NO_ENTRY_NO_CAUSAL_QUOTE')
            return
        result = self.plan(candidate,t,self.last_quote)
        if result['status'] != 'PREVIEW':
            deny(result['first_reason'])
            return
        plan = result['plan']
        identity = dict(attempt=ident, intent=ident, request_hash=result['request_sha'])
        self.ledger.event('RESERVE', t, candle=candle, risk=amount(plan['reserved_risk_home']),
            margin=amount(plan['estimated_margin_home']), units=amount(abs(D(plan['units']))),
            direction=candidate['direction'], **identity)
        self.pending = dict(candidate=candidate, plan=plan, identity=identity,
                            ready=t+POLICY.latency_ms, expires=millis(e.utc(candidate['confirmation_closed_at']))+e.POLICY['signal_ttl_seconds']*1000)
        self.record(t, ident, 'RESERVED_MODELED', plan=plan, request_sha=result['request_sha'],
                    policy_sha=result['policy_sha'], causal_quote=quote_dict(self.last_quote))

    def quote(self, q):
        t, ordinal, b, a, flags = q
        self.advance(t)
        if self.last_quote is not None and (t, ordinal) <= tuple(self.last_quote[:2]):
            raise ValueError('quote order/ordinal')
        self.last_quote = list(q)
        if self.halted or not self.active:
            return
        bid, ask = D(b), D(a)
        if not 0 < bid < ask:
            if self.position:
                self.halt(t, 'UNUSABLE_QUOTE', source_quote=dict(time=stamp(t), ordinal=ordinal, bid=b, ask=a, raw_flags=flags))
            else:
                self.reject(t, 'NO_ENTRY_UNUSABLE_QUOTE')
            return
        if self.position:
            p = self.position
            self.ledger.event('MARK', t, bid=b, ask=a, ordinal=ordinal)
            if self.ledger.state['halt']:
                self.halt(t, self.ledger.state['halt'], already_halted=True)
                return
            result = ee.modeled_exit(bid,ask,p['candidate']['direction'],D(p['plan']['stop']),D(p['plan']['target_gross']),POLICY)
            if result:
                kind, price = result
                if price <= 0:
                    self.halt(t, 'INVALID_EXIT')
                    return
                trade = self.ledger.state['trade']
                gross = (price-trade['entry'])*trade['units']*(1 if trade['direction']=='LONG' else -1)
                self.ledger.transaction('REDUCE', t, trade=p['trade'], units=amount(trade['units']),
                    price=amount(price), gross=amount(gross), fee=amount(ee.modeled_fee(trade['units'],POLICY)), **p['identity'])
                closed = self.ledger.state['closed'][-1]
                self.record(t,p['candidate']['setup_id'],'RESOLVED_MODELED', exit=kind,
                            net=amount(closed['net']), balance=amount(self.ledger.state['balance']))
                self.position = None
                if self.ledger.state['halt']:
                    self.halt(t,self.ledger.state['halt'],already_halted=True)
            return
        p = self.pending
        if t < p['ready']:
            return
        planned = p['plan']
        fresh = self.plan(p['candidate'], t, q)
        if fresh['status'] != 'PREVIEW':
            self.reject(t, 'FILL_'+fresh['first_reason'])
            return
        direction = p['candidate']['direction']
        long = direction == 'LONG'
        units = abs(D(planned['units']))
        stop, target, bound, budget = (D(planned[k]) for k in ('stop','target_gross','worst_entry','reserved_risk_home'))
        entry = ee.modeled_entry(bid,ask,direction,POLICY)
        if (entry > bound if long else entry < bound):
            self.reject(t,'NO_ENTRY_PRICE_BOUND')
            return
        if not (stop < entry < target and bid > stop if long else target < entry < stop and ask < stop):
            self.reject(t,'NO_ENTRY_PROTECTION')
            return
        fee = ee.modeled_fee(units,POLICY)
        nominal = (abs(entry-stop)+D(POLICY.exit_slip_pips)*ee.PIP)*units+2*fee+POLICY.max_rollovers*D(POLICY.rollover_debit)
        margin = units*D(POLICY.margin_rate)*ask
        unreal = (bid-entry)*units if long else (entry-ask)*units
        nav = self.ledger.state['balance']-fee+unreal
        if nominal > min(budget,D(fresh['plan']['reserved_risk_home'])) or margin > min(D(planned['estimated_margin_home']),D(fresh['plan']['margin_cap_home'])) or nav < margin:
            self.reject(t,'NO_ENTRY_FIXED_PLAN_RISK_OR_MARGIN')
            return
        self.ledger.event('IN_FLIGHT',t,**p['identity'])
        trade_id = p['candidate']['setup_id']
        self.ledger.transaction('OPEN',t,trade=trade_id,units=amount(units),price=amount(entry),
            fee=amount(fee),margin_rate=POLICY.margin_rate,**p['identity'])
        self.position = dict(**p,trade=trade_id,rollovers=0)
        self.pending = None
        self.ledger.event('MARK', t,bid=b,ask=a,ordinal=ordinal)
        self.record(t,trade_id,'ENTRY_MODELED',fill_request_sha=fresh['request_sha'],ordinal=ordinal,entry=amount(entry), causal_quote=quote_dict(q),
                    retrospective_news_mask=any(e.utc(a)<=instant(t)<e.utc(b) for a,b in self.windows))

    def end(self, t):
        self.advance(t)
        if self.halted:
            return
        if self.position:
            self.halt(t,'END_WITH_OPEN_POSITION')
        elif self.pending:
            self.reject(t,'NO_ENTRY_NO_QUOTE')
