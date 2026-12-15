"""Causal lifecycle/financial accounting for a single simulated full-SL/TP position."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime,timedelta
from functools import wraps
from collections.abc import Mapping
from .models import BAR,D,Bar,Costs,grid,spec,positive,gap_between
from .fills import Plan,ExitEvent,SetupJournal,executable_quote,open_exit,intrabar_exit
from ..data_pipeline.fx_conversion import Quote,number,ZERO,convert,liability_value
from ..data_pipeline.cost_model import commission_usd,financing_usd,modeled_rollovers
from ..data_pipeline.oanda_mba import IngestError

def stressed_quotes(raw,costs):
    if not isinstance(raw,Mapping):
        raise IngestError("EXECUTION_CONVERSION_MAP_REQUIRED")
    if any(not isinstance(q,Quote) or k!=q.instrument for k,q in raw.items()):
        raise IngestError("EXECUTION_INVALID_CONVERSION_MAP")
    return {k:executable_quote(q,costs) for k,q in raw.items()}

def optional_value(fn,*a):
    try:
        return fn(*a)
    except IngestError as e:
        if str(e)=="MISSING_EXACT_CONVERSION_QUOTE":
            return None
        raise

def converted(value,source,home,t,phase,quotes):
    return convert(value,source,home,t,phase,quotes).amount

def cost_in_home(usd,home,t,phase,quotes):
    if usd==ZERO:
        return ZERO
    return liability_value(usd,"USD",home,t,phase,quotes)

def fee(c,units,base,home,t,phase,quotes):
    if c.commission_per_100k_usd==ZERO:
        return ZERO,ZERO
    notional=optional_value(liability_value,units,base,"USD",t,phase,quotes)
    if notional is None:
        return None,None
    usd=commission_usd(notional,c.commission_per_100k_usd)
    return usd,optional_value(cost_in_home,usd,home,t,phase,quotes)

@dataclass(frozen=True)
class Financing:
    cutoff:datetime
    charged_days:int
    usd:D|None
    home:D|None

@dataclass(frozen=True)
class Result:
    setup_id:str
    pair:str
    direction:str
    grade:str
    entry_at:datetime
    exit:ExitEvent
    quantity:D
    home_currency:str
    planned_risk_quote:D
    planned_risk_home:D
    gross_quote:D
    gross_quote_r:D
    gross_home:D|None
    gross_r:D|None
    entry_commission_home:D
    exit_commission_home:D|None
    financing_home:D|None
    net_home:D|None
    net_r:D|None
    monetary_valuation_known:bool
    gap_path_unknown:bool
    keep_risk_reservation:bool
    gap_exposures:tuple
    rollovers:tuple
    cost_scenario:str
    mae_known_quote_per_unit:D
    mfe_known_quote_per_unit:D
    mae_possible_quote_per_unit:D|None
    mfe_possible_quote_per_unit:D|None
    # Intrabar exit's valuation uses same bar OPEN, not its future close.
    exit_conversion_time:datetime
    plan:Plan
    entry_commission_usd:D
    exit_commission_usd:D|None
    exit_conversion_phase:str="OPEN"

@dataclass(frozen=True)
class Mark:
    event_time:datetime
    phase:str
    gross_quote:D
    gross_home:D|None

@dataclass(frozen=True)
class Horizon:
    status:str
    horizon:datetime
    keep_risk_reservation:bool
    gap_exposures:tuple
    financing:tuple
    mark:Mark|None

def transition(fn):
    """An ambiguous/partly applied transition is never blindly retried."""
    @wraps(fn)
    def wrapped(self,*args,**kwargs):
        self._active()
        try:
            return fn(self,*args,**kwargs)
        except Exception:
            self.faulted=True
            raise
    return wrapped

class Trade:
    """Only OPEN -> optional intrabar -> CLOSE, with fail-closed lifecycle.

    Portfolio must resolve known opening exits globally before it admits
    any new entries. Intrabar exits become observable at bar close.
    """
    def __init__(self,plan,quantity,home,quotes,journal):
        if not isinstance(plan,Plan) or not isinstance(journal,SetupJournal) or home not in ("USD","EUR"):
            raise IngestError("EXECUTION_TRADE_CONTRACT")
        self.plan=plan;self.quantity=positive(quantity);self.home=home
        self.base,self.quote_currency=plan.intent.pair.split("_")
        self.sign=D(1) if plan.intent.direction=="LONG" else D(-1)
        t=plan.entry_at
        grid(t)
        if (t!=plan.intent.decision_time+plan.cost_scenario.delay_bars*BAR or
            plan.native_open.event_time!=t or plan.native_open.instrument!=plan.intent.pair
            or plan.native_open.phase!="OPEN" or
            self.sign*(plan.entry_reference-plan.stop)!=plan.planned_risk_per_unit or
            self.sign*(plan.target-plan.entry_fill)<=ZERO or
            self.sign*(plan.entry_fill-plan.entry_reference)<ZERO):
            raise IngestError("EXECUTION_INVALID_ENTRY_PLAN")
        if not isinstance(quotes,Mapping) or quotes.get(plan.intent.pair)!=plan.native_open:
            raise IngestError("EXECUTION_ENTRY_QUOTE_MAP_MISMATCH")
        q=stressed_quotes(quotes,plan.cost_scenario)
        self.risk_quote=positive(plan.planned_risk_per_unit)*self.quantity
        # Missing valuation blocks before claiming setup; no order attempted.
        self.risk_home=liability_value(self.risk_quote,self.quote_currency,home,t,"OPEN",q)
        self.entry_base_home=liability_value(self.quantity,self.base,home,t,"OPEN",q)
        if plan.cost_scenario.annual_financing_debit>ZERO:
            liability_value(self.quantity,self.base,"USD",t,"OPEN",q)
            liability_value(D(1),"USD",home,t,"OPEN",q)
        self.entry_commission_usd,self.entry_commission_home=fee(
            plan.cost_scenario,self.quantity,self.base,home,t,"OPEN",q)
        if self.entry_commission_home is None:
            raise IngestError("MISSING_EXACT_CONVERSION_QUOTE")
        if not journal.claim(plan.intent):
            raise IngestError("ENTRY_DUPLICATE_SETUP")
        journal.filled(plan.intent)
        self.result=None;self.terminal=None;self.faulted=False;self.pending=plan.native_open
        self.last_close=None;self.last_mark=None;self.financing_through=t
        self.financing=[];self.gaps=[];self.path_unknown=False
        self.mae=ZERO;self.mfe=ZERO;self.possible_mae=ZERO;self.possible_mfe=ZERO
        self._point(executable_quote(plan.native_open,plan.cost_scenario))
    
    @property
    def reservation_required(self):
        return self.result is None or self.result.keep_risk_reservation

    def _active(self):
        if self.faulted:
            raise IngestError("EXECUTION_TRANSITION_FAULT_KEEP_RESERVATION")
        if self.result is not None or self.terminal is not None:
            raise IngestError("EXECUTION_TRADE_ALREADY_TERMINAL")

    def _point(self,q):
        p=q.bid if self.sign>ZERO else q.ask
        self._excursion(p,True)

    def _excursion(self,p,known):
        x=(p-self.plan.entry_fill)*self.sign
        self.possible_mae=max(self.possible_mae,-x)
        self.possible_mfe=max(self.possible_mfe,x)
        if known:
            self.mae=max(self.mae,-x)
            self.mfe=max(self.mfe,x)

    def _accrue(self,through,exact_quotes=None,lookup=None):
        if through<self.financing_through:
            raise IngestError("EXECUTION_ROLLOVER_ORDER")
        c=self.plan.cost_scenario
        for cutoff,days in modeled_rollovers(self.financing_through,through):
            if c.annual_financing_debit==ZERO:
                self.financing.append(Financing(cutoff,days,ZERO,ZERO))
                continue
            raw=exact_quotes if cutoff==through and exact_quotes is not None else (
                lookup(cutoff) if lookup is not None else {})
            quotes=stressed_quotes(raw if raw is not None else {},c)
            n=optional_value(liability_value,self.quantity,self.base,"USD",cutoff,"OPEN",quotes)
            usd=None if n is None else financing_usd(n,c.annual_financing_debit,days)
            home=None if usd is None else optional_value(cost_in_home,usd,self.home,cutoff,"OPEN",quotes)
            self.financing.append(Financing(cutoff,days,usd,home))
        self.financing_through=through

    @transition
    def accrue_grid_open(self,event_time,opening_quotes):
        """Portfolio cash event at each grid open, including absent own bar.

        Prior observed bar must already be resolved. Only simultaneous OPEN
        quotes are accepted; no later lookup. on_open at the same timestamp
        finds no duplicate cutoff because financing_through has advanced.
        """
        self._active();grid(event_time)
        if self.pending is not None or self.last_close is None or event_time<self.last_close:
            raise IngestError("EXECUTION_PORTFOLIO_ROLLOVER_ORDER")
        if not isinstance(opening_quotes,Mapping) or any(
            not isinstance(q,Quote) or k!=q.instrument or q.event_time!=event_time or q.phase!="OPEN"
            for k,q in opening_quotes.items()):
            raise IngestError("EXECUTION_PORTFOLIO_ROLLOVER_QUOTE")
        before=len(self.financing)
        self._accrue(event_time,opening_quotes)
        return tuple(self.financing[before:])

    def _record_gap(self,start,end,source_confirmed):
        gap=gap_between(start,end,source_confirmed=source_confirmed)
        if gap is not None:
            self.gaps.append(gap)
            self.path_unknown=self.path_unknown or gap.nominal_open_slots>0
        return gap

    @transition
    def on_open(self,quote,quotes,*,source_confirmed_gap=False,rollover_lookup=None):
        """No intrabar fields accepted. Quotes are exact OPEN; earlier cutoff
        lookup (if available) is called only for elapsed cutoff timestamps."""
        self._active()
        if self.pending is not None or self.last_close is None:
            raise IngestError("EXECUTION_PREVIOUS_BAR_NOT_RESOLVED")
        if not isinstance(quote,Quote) or quote.phase!="OPEN" or quote.instrument!=self.plan.intent.pair:
            raise IngestError("EXECUTION_WRONG_OPEN")
        grid(quote.event_time)
        if not isinstance(quotes,Mapping) or quotes.get(quote.instrument)!=quote:
            raise IngestError("EXECUTION_OPEN_QUOTE_MAP_MISMATCH")
        if quote.event_time<self.last_close:
            raise IngestError("EXECUTION_OUT_OF_ORDER_OPEN")
        gap=self._record_gap(self.last_close,quote.event_time,source_confirmed_gap)
        # A position held before cutoff is charged before same-time exit.
        self._accrue(quote.event_time,quotes,rollover_lookup)
        self._point(executable_quote(quote,self.plan.cost_scenario))
        event=open_exit(self.plan,quote,after_gap=gap is not None)
        if event is not None:
            return self._close(event,quotes)
        self.pending=quote
        return None

    @transition
    def on_close(self,bar,opening_quotes):
        self._active()
        if not isinstance(bar,Bar) or self.pending is None or bar.opening()!=self.pending:
            raise IngestError("EXECUTION_CLOSE_WITHOUT_MATCHING_OPEN")
        if not isinstance(opening_quotes,Mapping) or opening_quotes.get(bar.pair)!=self.pending:
            raise IngestError("EXECUTION_INTRABAR_CONVERSION_NOT_OPEN")
        event=intrabar_exit(self.plan,bar)
        side=bar.bid if self.sign>ZERO else bar.ask
        if self.plan.cost_scenario.spread_multiple==D(1):
            # Entire extrema are realized while holding only on no-exit bars.
            self._excursion(side.low,event is None)
            self._excursion(side.high,event is None)
        if event is not None:
            # Trigger level known in observed model, even though actual
            # intrabar timestamp/order of other extrema is not known.
            self._excursion(event.trigger_reference,True)
            self.pending=None
            return self._close(event,opening_quotes)
        self.last_close=bar.time+BAR
        self.last_mark=bar.closing()
        self.pending=None
        return None

    def _close(self,event,raw):
        q=stressed_quotes(raw,self.plan.cost_scenario)
        t=event.bar_open
        gross=(event.fill-self.plan.entry_fill)*self.sign*self.quantity
        home=optional_value(converted,gross,self.quote_currency,self.home,t,"OPEN",q)
        exit_fee_usd,exit_fee=fee(self.plan.cost_scenario,self.quantity,self.base,self.home,t,"OPEN",q)
        fin=None if any(f.home is None for f in self.financing) else sum((f.home for f in self.financing),ZERO)
        net=None if home is None or exit_fee is None or fin is None else home-self.entry_commission_home-exit_fee-fin
        unknown_path=self.path_unknown
        # Unknown-path or stressed extrema cannot be assigned finite
        # possible bounds from native observed extremes alone.
        bound_known=not unknown_path and self.plan.cost_scenario.spread_multiple==D(1)
        result=Result(self.plan.intent.setup_id,self.plan.intent.pair,self.plan.intent.direction,
            self.plan.intent.grade,self.plan.entry_at,event,self.quantity,self.home,self.risk_quote,self.risk_home,
            gross,gross/self.risk_quote,home,None if home is None else home/self.risk_home,
            self.entry_commission_home,exit_fee,fin,net,None if net is None else net/self.risk_home,
            net is not None,unknown_path,net is None or unknown_path,tuple(self.gaps),tuple(self.financing),
            self.plan.cost_scenario.id,self.mae,self.mfe,self.possible_mae if bound_known else None,
            self.possible_mfe if bound_known else None,t,self.plan,self.entry_commission_usd,exit_fee_usd)
        self.result=result;self.pending=None
        return result

    def mark(self,quote,quotes):
        """Known executable-side quote, never a realized or synthetic terminal exit."""
        self._active()
        if quote not in (self.pending,self.last_mark) or not isinstance(quote,Quote):
            raise IngestError("EXECUTION_MARK_NOT_OBSERVED")
        if self.pending is not None and quote!=self.pending:
            raise IngestError("EXECUTION_MARK_STALE")
        if not isinstance(quotes,Mapping) or quotes.get(quote.instrument)!=quote:
            raise IngestError("EXECUTION_MARK_QUOTE_MISMATCH")
        q=stressed_quotes(quotes,self.plan.cost_scenario);p=q[quote.instrument]
        value=(p.bid if self.sign>ZERO else p.ask)-self.plan.entry_fill
        gross=value*self.sign*self.quantity
        return Mark(quote.event_time,quote.phase,gross,
                    optional_value(converted,gross,self.quote_currency,self.home,quote.event_time,quote.phase,q))

    @transition
    def finish(self,horizon,closing_quotes=None,rollover_lookup=None):
        """Horizon is exclusive. No imaginary terminal sale; report unresolved.
        Only schedule charges through cutoff on observed-only held-position model."""
        self._active();grid(horizon)
        if self.pending is not None or self.last_close is None or horizon<self.last_close:
            raise IngestError("EXECUTION_HORIZON_ORDER")
        self._record_gap(self.last_close,horizon,False)
        # Exclusive horizon: no access to an opening quote at/after it.
        self._accrue(horizon-timedelta(microseconds=1),lookup=rollover_lookup)
        mark=None
        if horizon==self.last_close and closing_quotes is not None:
            mark=self.mark(self.last_mark,closing_quotes)
        self.terminal=Horizon("OPEN_UNRESOLVED",horizon,True,tuple(self.gaps),tuple(self.financing),mark)
        return self.terminal
