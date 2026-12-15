"""Chronological multi-instrument portfolio, synthetic research only."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime,timedelta,time
from collections import Counter
from collections.abc import Mapping
from zoneinfo import ZoneInfo
from .rules import Profile,Limits,Candidate,Reservation,Book,sized_units
from .ledger import Ledger
from ..execution_engine.models import BAR,D,Bar,Costs,grid,positive
from ..execution_engine.fills import prepare_entry,SetupJournal
from ..execution_engine.lifecycle import Trade,stressed_quotes,optional_value,converted,fee,cost_in_home
from ..data_pipeline.fx_conversion import Quote,ZERO,ONE,liability_value
from ..data_pipeline.oanda_mba import INSTRUMENTS,IngestError
from risk.trade_plan import advance_loss_streak

NY=ZoneInfo("America/New_York")
def day_key(t,boundary):
    if boundary=="UTC_MIDNIGHT":return t.date().isoformat()
    if boundary=="NY_1700_EXPERIMENT":
        local=t.astimezone(NY)
        return (local.date()-timedelta(days=local.time()<time(17))).isoformat()
    raise IngestError("PORTFOLIO_UNKNOWN_DAY_BOUNDARY")

@dataclass(frozen=True)
class Snapshot:
    time:datetime
    phase:str
    observed_cash_subtotal:D
    balance:D|None
    nav:D|None
    margin_used:D|None
    margin_available:D|None
    peak_nav:D
    drawdown_pct:D|None
    day:str
    day_start_nav:D|None
    daily_realized_downside:D|None
    loss_streak:int
    hard_drawdown_lock:bool
    reserved_slots:int
    grade_a:int
    grade_b:int
    reserved_risk_pct:D
    reserved_margin_home:D
    actual_initial_risk_pct:D|None
    gross_currency_risk_pct:dict
    signed_currency_risk_pct:dict
    uncertainties:tuple
    valuation_issue:str|None

@dataclass(frozen=True)
class Outcome:
    status:str
    horizon:datetime
    snapshot:Snapshot
    closed:int
    unresolved:int
    unknown_reservations:int
    open_horizons:tuple
    ledger_sha256:str
    ledger_events:int
    funnel:dict
    sizing_limiters:dict
    max_observed_drawdown_pct:D
    historical_performance_authorized:bool=False

class Portfolio:
    def __init__(self,profile,costs,limits,initial_capital,home,start,*,ledger=None,retain_results=True):
        if not isinstance(profile,Profile) or not isinstance(costs,Costs) or home not in ("USD","EUR"):
            raise IngestError("PORTFOLIO_CONTRACT")
        grid(start)
        if not isinstance(limits,Mapping) or set(limits)!=set(INSTRUMENTS) or any(
            not isinstance(x,Limits) or x.pair!=p for p,x in limits.items()):
            raise IngestError("PORTFOLIO_LIMITS_SCOPE")
        if len({x.provenance for x in limits.values()})!=1:
            raise IngestError("PORTFOLIO_MIXED_LIMITS_PROVENANCE")
        self.profile=profile;self.costs=costs;self.limits=dict(limits);self.home=home
        self.cash=positive(initial_capital);self.start=start;self.next_time=start
        self.peak=self.cash;self.max_dd=ZERO;self.hard_lock=False
        self.day=day_key(start,profile.day_boundary);self.day_start=self.cash
        self.daily_downside=ZERO;self.daily_complete=True;self.streak=0;self.cooldowns={}
        self.uncertainties=set();self.book=Book();self.setups=SetupJournal();self.active={}
        self.posted_rollovers={};self.previous_open={};self.queue={}
        self.ledger=ledger if ledger is not None else Ledger();self.retain_results=retain_results
        self.results=[];self.closed=0;self.funnel=Counter();self.limiters=Counter()
        self.last_snapshot=None;self.final=None;self.faulted=False
        self.ledger.append(start,"INIT","PORTFOLIO_INITIALIZED",{"profile":profile.name,
            "home":home,"initial_capital":self.cash,"cost_scenario":costs.id,
            "limit_provenance":next(iter(limits.values())).provenance,
            "streak_mode":profile.streak_mode,"drawdown_style":profile.drawdown_style,
            "day_boundary":profile.day_boundary})

    def _event(self,t,phase,kind,**data):
        self.ledger.append(t,phase,kind,data)

    def _unknown(self,t,phase,reason,key=None):
        self.uncertainties.add(reason)
        self._event(t,phase,"UNCERTAINTY",reason=reason,key=key)

    def _cash(self,t,phase,kind,delta,key):
        # Record each modeled transaction once; positive cash events never
        # erase an earlier downside in the same UTC risk day.
        if delta is None:
            self.daily_complete=False
            self._unknown(t,phase,"UNKNOWN_CASH_TRANSACTION",key)
        else:
            self.cash+=delta
            self.daily_downside+=max(ZERO,-delta)
        self._event(t,phase,kind,key=key,cash_delta=delta,
                    observed_cash_subtotal=self.cash,attributed_day=self.day)

    def _validate_quotes(self,t,phase,qs):
        if not isinstance(qs,Mapping) or any(k not in self.limits or not isinstance(q,Quote)
            or k!=q.instrument or q.event_time!=t or q.phase!=phase for k,q in qs.items()):
            raise IngestError("PORTFOLIO_EVENT_QUOTE_NOT_EXACT")

    def _close_quotes(self,t,bars):
        if not isinstance(bars,Mapping) or set(bars)!=set(self.previous_open):
            raise IngestError("PORTFOLIO_CLOSE_OPEN_SET_MISMATCH")
        for k,b in bars.items():
            if (not isinstance(b,Bar) or b.pair!=k or b.time+BAR!=t
                or b.opening()!=self.previous_open[k]):
                raise IngestError("PORTFOLIO_PRIOR_BAR_MISMATCH")
        return {k:b.closing() for k,b in bars.items()}

    def _snapshot(self,t,phase,raw,*,record=True):
        self._validate_quotes(t,phase,raw)
        q=stressed_quotes(raw,self.costs);unrealized=ZERO;margin=ZERO
        issue="STICKY_UNKNOWN_STATE" if self.uncertainties else None
        for k,tr in sorted(self.active.items()):
            pair=tr.plan.intent.pair;price=q.get(pair)
            if price is None:
                issue=issue or "MISSING_OWN_MARK_QUOTE";continue
            gross=((price.bid if tr.sign>ZERO else price.ask)-tr.plan.entry_fill)*tr.sign*tr.quantity
            val=optional_value(converted,gross,tr.quote_currency,self.home,t,phase,q)
            notional=optional_value(liability_value,tr.quantity,tr.base,self.home,t,phase,q)
            if val is None or notional is None:
                issue=issue or "MISSING_MARK_CONVERSION";continue
            unrealized+=val;margin+=notional*self.limits[pair].margin_rate
        for k,r in self.book.items.items():
            if k not in self.active:
                # Pending/unknown cannot disappear from the margin reserve.
                margin+=r.margin_home
                if r.status=="OUTCOME_UNKNOWN":issue=issue or "OUTCOME_UNKNOWN"
        nav=None if issue else self.cash+unrealized
        balance=None if self.uncertainties else self.cash
        used=None if issue else margin
        avail=None if nav is None else max(ZERO,nav-margin)
        dd=None
        if nav is not None:
            self.peak=max(self.peak,nav)
            dd=max(ZERO,(self.peak-nav)/self.peak*100)
            self.max_dd=max(self.max_dd,dd)
            if dd>=self.profile.drawdown and self.profile.drawdown_style=="HARD_REVIEW":
                self.hard_lock=True
        capital=None if nav is None or balance is None else min(nav,balance)
        actual=None if capital is None or capital<=ZERO else sum((r.planned_risk_home for r in self.book.items.values()),ZERO)/capital*100
        counts=self.book.counts();gross,net=self.book.exposures()
        snap=Snapshot(t,phase,self.cash,balance,nav,used,avail,self.peak,dd,self.day,self.day_start,
            self.daily_downside if self.daily_complete else None,self.streak,self.hard_lock,len(self.book.items),
            counts["A"],counts["B"],sum((r.risk_pct for r in self.book.items.values()),ZERO),
            sum((r.margin_home for r in self.book.items.values()),ZERO),actual,gross,net,tuple(sorted(self.uncertainties)),issue)
        self.last_snapshot=snap
        if record:self._event(t,phase,"NAV",snapshot=snap)
        return snap

    def _fault_position(self,t,phase,key,reason):
        if key in self.active:del self.active[key]
        if self.book.items[key].status=="OPEN":self.book.transition(key,"OUTCOME_UNKNOWN")
        self._unknown(t,phase,reason,key)

    @staticmethod
    def _exit_order(item):
        k,r=item
        # Within a simultaneous recognition batch, true transaction order is
        # unknown. Wins first, then neutral, then losses (conservative streak).
        return (0 if r.net_home is not None and r.net_home>ZERO else
                1 if r.net_home==ZERO else 2 if r.net_home is not None else 3,k)

    def _settle(self,t,phase,batch):
        for key,r in sorted(batch,key=self._exit_order):
            tr=self.active.get(key)
            if tr is None or len(r.rollovers)!=self.posted_rollovers.get(key,0):
                raise IngestError("PORTFOLIO_FINANCING_POSTING_MISMATCH")
            # Entry commission and scheduled financing already debited at
            # their events; exit transaction is gross less exit commission.
            if r.gross_home is not None and r.exit_commission_home is not None:
                self._cash(t,phase,"EXIT_CASH",r.gross_home-r.exit_commission_home,key)
            else:
                if r.gross_home is not None:self._cash(t,phase,"KNOWN_EXIT_GROSS",r.gross_home,key)
                if r.exit_commission_home is not None:self._cash(t,phase,"KNOWN_EXIT_FEE",-r.exit_commission_home,key)
                self._cash(t,phase,"EXIT_CASH_UNKNOWN",None,key)
            if r.gap_path_unknown:self._unknown(t,phase,"UNKNOWN_NOMINAL_OPEN_GAP_PATH",key)
            if r.net_home is None:self._unknown(t,phase,"UNKNOWN_TRADE_NET",key)
            if r.net_home is not None and not r.gap_path_unknown:
                self.streak=advance_loss_streak(self.streak,r.net_home)
                if r.net_home<ZERO:
                    end=t+timedelta(minutes=self.profile.cooldown_minutes)
                    old=self.cooldowns.get(r.pair)
                    if old is None or end>old:self.cooldowns[r.pair]=end
            if r.keep_risk_reservation:
                self.book.transition(key,"OUTCOME_UNKNOWN")
            else:
                self.book.release_known(key)
            del self.active[key];del self.posted_rollovers[key]
            self.closed+=1
            if self.retain_results:self.results.append(r)
            self._event(t,phase,"TRADE_CLOSED_MODELED",key=key,result=r,reservation_retained=r.keep_risk_reservation)

    def _prior_close(self,t,bars,closing_quotes):
        exits=[]
        for key,tr in sorted(self.active.items()):
            pair=tr.plan.intent.pair
            if pair not in bars:continue
            if tr.pending is None:raise IngestError("PORTFOLIO_POSITION_WITHOUT_OPEN_PHASE")
            try:
                result=tr.on_close(bars[pair],self.previous_open)
            except IngestError:
                self._fault_position(t,"CLOSE",key,"CLOSE_TRANSITION_FAULT");continue
            if result is not None:exits.append((key,result))
        self._settle(t,"CLOSE",exits)
        return self._snapshot(t,"CLOSE",closing_quotes)

    def _reset_day(self,t,close_snap):
        new=day_key(t,self.profile.day_boundary)
        if new!=self.day:
            # Prior-bar cash at this timestamp belongs to preceding interval.
            # Anchor at observed close before new-day financing/open fills.
            self.day=new;self.day_start=close_snap.nav if close_snap.nav is not None and close_snap.nav>ZERO else None
            self.daily_downside=ZERO;self.daily_complete=True
            self._event(t,"BOUNDARY","DAY_RESET",day=new,day_start_nav=self.day_start)

    def _opening_management(self,t,qs):
        exits=[]
        for key,tr in sorted(self.active.items()):
            try:
                charges=tr.accrue_grid_open(t,qs)
            except IngestError:
                self._fault_position(t,"OPEN",key,"FINANCING_TRANSITION_FAULT");continue
            for f in charges:
                if f.cutoff!=t:raise IngestError("PORTFOLIO_LATE_FINANCING_POST")
                self._cash(t,"OPEN","FINANCING",None if f.home is None else -f.home,key)
                self.posted_rollovers[key]+=1
            if tr.plan.intent.pair not in qs:continue
            try:
                result=tr.on_open(qs[tr.plan.intent.pair],qs)
            except IngestError:
                self._fault_position(t,"OPEN",key,"OPEN_TRANSITION_FAULT");continue
            if len(tr.financing)!=self.posted_rollovers[key]:
                raise IngestError("PORTFOLIO_FINANCING_DUPLICATE_OR_LATE")
            if tr.path_unknown:self._unknown(t,"OPEN","UNKNOWN_NOMINAL_OPEN_GAP_PATH",key)
            if result is not None:exits.append((key,result))
        self._settle(t,"OPEN",exits)

    def _risk_gate(self,i,snap,pct):
        p=self.profile
        if snap.nav is None or snap.balance is None:return "PORTFOLIO_VALUATION_UNKNOWN"
        if min(snap.nav,snap.balance)<=ZERO:return "NONPOSITIVE_CAPITAL"
        if snap.margin_available<=ZERO:return "NO_MARGIN_AVAILABLE"
        if p.streak_mode=="LOCK" and self.streak>=p.streak_limit:return "LOSS_STREAK_LOCK"
        if self.day_start is None or not self.daily_complete:return "DAILY_ANCHOR_UNKNOWN"
        if self.daily_downside/self.day_start*100>=p.daily:return "DAILY_LOSS_LOCK"
        if self.hard_lock or snap.drawdown_pct>=p.drawdown:return "DRAWDOWN_LOCK"
        until=self.cooldowns.get(i.pair)
        if until is not None and snap.time<until:return "INSTRUMENT_COOLDOWN"
        return self.book.cap_reason(p,i,pct)

    def _decide(self,t,c,reason,**extra):
        self.funnel[reason]+=1
        self._event(t,"OPEN","CANDIDATE_DECISION",pair=c.intent.pair,grade=c.intent.grade,
                    setup_id=c.intent.setup_id,score=c.score,reason=reason,**extra)

    def _admit(self,t,c,qs,snap):
        i=c.intent;key=(i.pair,i.setup_id)
        plan=prepare_entry(i,t,qs.get(i.pair),self.profile.entry,self.costs)
        if plan.status!="READY":
            self._decide(t,c,plan.reason);return
        if key in self.setups.states:
            self._decide(t,c,"ENTRY_DUPLICATE_SETUP");return
        pct=self.profile.grade_risk(i.grade,self.streak)
        reason=self._risk_gate(i,snap,pct)
        if reason:
            self._decide(t,c,reason);return
        p=plan.plan;q=stressed_quotes(qs,self.costs);base,quote=i.pair.split("_")
        capital=min(snap.balance,snap.nav);budget=capital*pct/100
        limits=self.limits[i.pair]
        try:
            per_risk=liability_value(p.planned_risk_per_unit,quote,self.home,t,"OPEN",q)
            per_margin=liability_value(ONE,base,self.home,t,"OPEN",q)*limits.margin_rate
            qty,limiter=sized_units(budget,per_risk,snap.margin_available,per_margin,limits,self.profile.margin_fraction)
            if qty<limits.min_units:
                self._decide(t,c,"SIZE_BELOW_MINIMUM",limiter=limiter);return
            risk=liability_value(p.planned_risk_per_unit*qty,quote,self.home,t,"OPEN",q)
            margin=liability_value(qty,base,self.home,t,"OPEN",q)*limits.margin_rate
            if risk>budget or margin>snap.margin_available*self.profile.margin_fraction:
                # Decimal conversion order may round at the last digit.
                qty-=limits.unit_step
                if qty<limits.min_units:
                    self._decide(t,c,"POST_ROUNDING_SIZE_BELOW_MINIMUM");return
                risk=liability_value(p.planned_risk_per_unit*qty,quote,self.home,t,"OPEN",q)
                margin=liability_value(qty,base,self.home,t,"OPEN",q)*limits.margin_rate
            if risk>budget or margin>snap.margin_available*self.profile.margin_fraction:
                self._decide(t,c,"POST_ROUNDING_CAP");return
            if self.costs.annual_financing_debit>ZERO:
                liability_value(qty,base,"USD",t,"OPEN",q)
                liability_value(ONE,"USD",self.home,t,"OPEN",q)
            _,entry_fee=fee(self.costs,qty,base,self.home,t,"OPEN",q)
            if entry_fee is None:raise IngestError("MISSING_EXACT_CONVERSION_QUOTE")
            x=q[i.pair];mark=(x.bid-p.entry_fill if i.direction=="LONG" else p.entry_fill-x.ask)*qty
            initial_mark=converted(mark,quote,self.home,t,"OPEN",q)
            # Separate explicit solvency guard; no resizing after admission.
            after=snap.nav+initial_mark-entry_fee
            if snap.balance-entry_fee<=ZERO or after<=ZERO or snap.margin_used+margin>after:
                self._decide(t,c,"POST_FILL_SOLVENCY");return
        except IngestError as e:
            if str(e)=="MISSING_EXACT_CONVERSION_QUOTE":
                self._decide(t,c,"ENTRY_CONVERSION_UNAVAILABLE");return
            raise
        r=Reservation(i,pct,risk,margin,qty)
        self.book.reserve(r)
        self._event(t,"OPEN","RESERVATION_PENDING",reservation=r)
        try:
            tr=Trade(p,qty,self.home,qs,self.setups)
            if tr.risk_home!=risk or tr.entry_commission_home!=entry_fee:
                raise IngestError("PORTFOLIO_TRADE_PLAN_ACCOUNTING_MISMATCH")
        except Exception:
            # After the reservation/intent, never blindly retry an ambiguous
            # transition. Even in offline simulation keep exposure reserved.
            self.book.transition(key,"OUTCOME_UNKNOWN")
            if key in self.setups.states and self.setups.states[key]=="RESERVED":
                self.setups.outcome_unknown(i)
            self._unknown(t,"OPEN","ENTRY_TRANSITION_OUTCOME_UNKNOWN",key)
            self._decide(t,c,"ENTRY_OUTCOME_UNKNOWN")
            return
        self.book.transition(key,"OPEN");self.active[key]=tr;self.posted_rollovers[key]=0
        self._cash(t,"OPEN","ENTRY_COMMISSION",-tr.entry_commission_home,key)
        self.limiters[limiter]+=1
        self._decide(t,c,"ENTRY_MODELED",quantity=qty,reserved_risk_pct=pct,planned_risk_home=risk,
                     margin_home=margin,limiter=limiter,entry_plan=p)

    def _schedule(self,t,bars,candidates):
        uniq={}
        for c in candidates:
            if not isinstance(c,Candidate):raise IngestError("PORTFOLIO_CANDIDATE_REQUIRED")
            i=c.intent
            if i.decision_time!=t or i.pair not in bars or bars[i.pair].time!=i.candle_time:
                self._decide(t,c,"SIGNAL_NOT_FROM_OBSERVED_CLOSE");continue
            old=uniq.get(i.pair)
            if old is not None and old!=c:
                raise IngestError("PORTFOLIO_MULTIPLE_SELECTED_SIGNALS_PER_BAR")
            if old is not None:continue
            uniq[i.pair]=c
        due=t+self.costs.delay_bars*BAR
        self.queue.setdefault(due,[]).extend(sorted(uniq.values(),key=lambda c:c.key))

    def _assert_time(self,t):
        if self.final is not None or self.faulted:
            raise IngestError("PORTFOLIO_TERMINAL_OR_FAULTED")
        grid(t)
        if t!=self.next_time:raise IngestError("PORTFOLIO_GRID_SEQUENCE")

    def step(self,t,prior_bars,opening_quotes,candidates=()):
        self._assert_time(t)
        try:
            close_quotes=self._close_quotes(t,prior_bars)
            self._validate_quotes(t,"OPEN",opening_quotes)
            close=self._prior_close(t,prior_bars,close_quotes)
            self._reset_day(t,close)
            self._opening_management(t,opening_quotes)
            snap=self._snapshot(t,"OPEN",opening_quotes)
            self._schedule(t,prior_bars,candidates)
            due=self.queue.pop(t,[])
            for c in sorted(due,key=lambda c:c.key):
                self._admit(t,c,opening_quotes,snap)
                # Cash/spread/slippage and reservations immediately affect
                # available capital, margin and safety for next candidate.
                snap=self._snapshot(t,"OPEN",opening_quotes)
            self.previous_open=dict(opening_quotes);self.next_time=t+BAR
            return snap
        except Exception:
            self.faulted=True
            raise

    def finish(self,horizon,prior_bars):
        self._assert_time(horizon)
        try:
            close_quotes=self._close_quotes(horizon,prior_bars)
            snap=self._prior_close(horizon,prior_bars,close_quotes)
            terminal=[]
            for key,tr in sorted(self.active.items()):
                qs=close_quotes if tr.last_close==horizon else None
                try:
                    h=tr.finish(horizon,qs)
                except IngestError:
                    self._fault_position(horizon,"HORIZON",key,"HORIZON_TRANSITION_FAULT");continue
                if len(tr.financing)!=self.posted_rollovers[key]:
                    raise IngestError("PORTFOLIO_LATE_HORIZON_FINANCING")
                terminal.append((key,h))
                if any(g.nominal_open_slots>0 for g in h.gap_exposures):
                    self._unknown(horizon,"HORIZON","UNKNOWN_NOMINAL_OPEN_GAP_PATH",key)
                self._event(horizon,"HORIZON","OPEN_UNRESOLVED",key=key,horizon=h)
            for t,items in sorted(self.queue.items()):
                for c in sorted(items,key=lambda x:x.key):
                    self._decide(horizon,c,"ENTRY_AFTER_HORIZON")
            self.queue.clear()
            snap=self._snapshot(horizon,"CLOSE",close_quotes,record=False)
            self._event(horizon,"HORIZON","FINAL_SNAPSHOT",snapshot=snap)
            self._event(horizon,"HORIZON","PORTFOLIO_END",unresolved=len(terminal),
                        unknown_reservations=sum(r.status=="OUTCOME_UNKNOWN" for r in self.book.items.values()),
                        uncertainties=tuple(sorted(self.uncertainties)))
            status="MODEL_WITH_UNCERTAINTY" if snap.nav is None or self.uncertainties else ("MODEL_OPEN_UNRESOLVED" if terminal else "MODEL_CLOSED_KNOWN")
            result=Outcome(status,horizon,snap,self.closed,len(terminal),
                sum(r.status=="OUTCOME_UNKNOWN" for r in self.book.items.values()),tuple(terminal),
                self.ledger.head,self.ledger.count,dict(self.funnel),dict(self.limiters),self.max_dd)
            self.final=result
            return result
        except Exception:
            self.faulted=True
            raise
