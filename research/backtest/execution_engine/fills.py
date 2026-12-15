"""Causal next-opening entry and two-phase SL/TP execution rules."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime,timedelta
from decimal import ROUND_CEILING,ROUND_FLOOR
from .models import BAR,D,Bar,Intent,EntryPolicy,Costs,grid,spec,positive,gap_between
from ..data_pipeline.fx_conversion import Quote,number,ZERO,ONE
from ..data_pipeline.cost_model import market_fill,widen_quote
from ..data_pipeline.oanda_mba import IngestError
from data.market_sessions import MarketSessions

def round_tick(price,tick,direction):
    return (number(price)/tick).to_integral_value(rounding=direction)*tick

def executable_quote(q,costs):
    if not isinstance(q,Quote):
        raise IngestError("EXECUTION_QUOTE_REQUIRED")
    if costs.spread_multiple==ONE:
        return q
    b,a=widen_quote(q.bid,q.ask,costs.spread_multiple)
    tick=spec(q.instrument).tick
    return Quote(q.instrument,q.event_time,q.phase,round_tick(b,tick,ROUND_FLOOR),
                 round_tick(a,tick,ROUND_CEILING))

@dataclass(frozen=True)
class Plan:
    intent:Intent
    entry_at:datetime
    entry_reference:D
    entry_fill:D
    stop:D
    target:D
    planned_risk_per_unit:D
    entry_spread_pips:D
    entry_slippage_pips:D
    cost_scenario:Costs
    # Observed opening quote (pre stress) binds the plan to financial quotes.
    native_open:Quote
    session_name:str|None
    session_gate_required:bool
    broker_tradeability_verified:bool=False

@dataclass(frozen=True)
class EntryDecision:
    status:str
    reason:str
    plan:Plan|None=None

def rejected(reason):
    return EntryDecision("REJECTED",reason)

def prepare_entry(intent,event_time,quote,policy,costs):
    """Only the event's opening quote is accepted; no bar/high/low input."""
    if not isinstance(intent,Intent) or not isinstance(policy,EntryPolicy) or not isinstance(costs,Costs):
        raise IngestError("EXECUTION_ENTRY_CONTRACT")
    grid(event_time)
    due=intent.decision_time+costs.delay_bars*BAR
    if event_time<due:
        return EntryDecision("NOT_DUE","ENTRY_NOT_DUE")
    # No late fill; exact scheduled opening after signal close only.
    if event_time>due or quote is None:
        return rejected("ENTRY_GAP_CANCELLED")
    if event_time-intent.decision_time>timedelta(minutes=policy.signal_max_age_minutes):
        return rejected("ENTRY_SIGNAL_EXPIRED")
    if (not isinstance(quote,Quote) or quote.instrument!=intent.pair
        or quote.event_time!=event_time or quote.phase!="OPEN"):
        return rejected("ENTRY_QUOTE_NOT_EXACT")
    session=MarketSessions()
    if not session.market_week_open(event_time):
        return rejected("ENTRY_NOMINAL_WEEK_CLOSED")
    if policy.sessions_enabled and not session.can_trade(event_time):
        return rejected("ENTRY_SESSION_CLOSED")
    s=spec(intent.pair);q=executable_quote(quote,costs)
    spread=(q.ask-q.bid)/s.pip
    if spread>policy.max_spread_pips:
        return rejected("ENTRY_SPREAD_LIMIT")
    long=intent.direction=="LONG"
    reference=q.ask if long else q.bid
    slip=market_fill("BUY" if long else "SELL",q.bid,q.ask,s.pip,costs.entry_slip,s.tick)
    slip_pips=abs(slip-reference)/s.pip
    if slip_pips>policy.price_bound_pips:
        return rejected("ENTRY_PRICE_BOUND")
    distance=max(intent.atr*policy.atr_multiple,policy.minimum_stop_pips*s.pip)
    if long:
        stop=round_tick(reference-distance,s.tick,ROUND_FLOOR)
        risk=reference-stop
        target=round_tick(reference+risk*policy.reward_risk,s.tick,ROUND_CEILING)
        if q.bid<=stop or slip>=target:
            return rejected("ENTRY_INVALID_PROTECTION")
    else:
        stop=round_tick(reference+distance,s.tick,ROUND_CEILING)
        risk=stop-reference
        target=round_tick(reference-risk*policy.reward_risk,s.tick,ROUND_FLOOR)
        if q.ask>=stop or slip<=target:
            return rejected("ENTRY_INVALID_PROTECTION")
    if min(stop,target,risk)<=ZERO or risk<policy.minimum_stop_pips*s.pip:
        return rejected("ENTRY_INVALID_PROTECTION")
    if abs(target-reference)/risk<policy.reward_risk:
        return rejected("ENTRY_INVALID_REWARD_RISK")
    return EntryDecision("READY","ENTRY_PLAN_READY",
                         Plan(intent,event_time,reference,slip,stop,target,risk,spread,slip_pips,costs,quote,
                              session.active_session(event_time),policy.sessions_enabled))

class SetupJournal:
    """Claim immediately before simulated fill; no retry on ambiguous outcome."""
    def __init__(self):
        self.states={}
    def claim(self,intent):
        if not isinstance(intent,Intent):
            raise IngestError("EXECUTION_INVALID_SETUP_CLAIM")
        key=(intent.pair,intent.setup_id)
        if key in self.states:
            return False
        self.states[key]="RESERVED"
        return True
    def filled(self,intent):
        self._transition(intent,"FILLED")
    def outcome_unknown(self,intent):
        self._transition(intent,"OUTCOME_UNKNOWN")
    def _transition(self,intent,state):
        key=(intent.pair,intent.setup_id)
        if self.states.get(key)!="RESERVED":
            raise IngestError("EXECUTION_SETUP_STATE")
        self.states[key]=state

@dataclass(frozen=True)
class ExitEvent:
    reason:str
    phase:str
    bar_open:datetime
    recognized_at:datetime
    trigger_reference:D
    fill:D
    exit_slippage_pips:D
    both_levels_touched:bool=False
    path_assumption:str="OBSERVED_BAR_MODEL"
    stress_stop_certainty:str|None=None

def stop_fill(plan,reference):
    s=spec(plan.intent.pair);long=plan.intent.direction=="LONG"
    r=positive(reference)
    v=r-plan.cost_scenario.exit_slip*s.pip if long else r+plan.cost_scenario.exit_slip*s.pip
    fill=round_tick(v,s.tick,ROUND_FLOOR if long else ROUND_CEILING)
    if fill<=ZERO:
        raise IngestError("EXECUTION_NONPOSITIVE_STOP_FILL")
    return fill,abs(fill-r)/s.pip

def stop_event(plan,reference,time,phase,reason,both=False,assumption="OBSERVED_BAR_MODEL",certainty=None):
    fill,slip=stop_fill(plan,reference)
    return ExitEvent(reason,phase,time,time if phase=="OPEN" else time+BAR,
                     reference,fill,slip,both,assumption,certainty)

def target_event(plan,time,phase,reason,assumption="OBSERVED_BAR_MODEL"):
    # No market slippage or favorable gap improvement on a modeled limit.
    return ExitEvent(reason,phase,time,time if phase=="OPEN" else time+BAR,
                     plan.target,plan.target,ZERO,False,assumption)

def open_exit(plan,quote,*,after_gap=False):
    """Known opening events resolve before any new portfolio entries."""
    if (not isinstance(quote,Quote) or quote.phase!="OPEN" or quote.instrument!=plan.intent.pair
        or quote.event_time<plan.entry_at or type(after_gap) is not bool):
        raise IngestError("EXECUTION_OPEN_EXIT_EVENT")
    grid(quote.event_time)
    q=executable_quote(quote,plan.cost_scenario);long=plan.intent.direction=="LONG"
    price=q.bid if long else q.ask
    suffix="_GAP_OPEN" if after_gap else "_OPEN"
    assumption="STRESSED_SIMULTANEOUS_OPEN_MODEL" if plan.cost_scenario.spread_multiple>ONE else "OBSERVED_BAR_MODEL"
    if (long and price<=plan.stop) or (not long and price>=plan.stop):
        return stop_event(plan,price,q.event_time,"OPEN","STOP"+suffix,assumption=assumption)
    if (long and price>=plan.target) or (not long and price<=plan.target):
        return target_event(plan,q.event_time,"OPEN","TARGET"+suffix,assumption)
    return None

def intrabar_exit(plan,bar):
    """Called only after OPEN has been processed. No intrabar timestamps invented."""
    if not isinstance(bar,Bar) or bar.pair!=plan.intent.pair or bar.time<plan.entry_at:
        raise IngestError("EXECUTION_INTRABAR_EVENT")
    # Protect callers outside lifecycle: do not replace an open crossing with
    # a better intrabar level. Open exits belong to the earlier event phase.
    if open_exit(plan,bar.opening()) is not None:
        raise IngestError("EXECUTION_OPEN_EXIT_MUST_RESOLVE_FIRST")
    long=plan.intent.direction=="LONG";mult=plan.cost_scenario.spread_multiple
    side=bar.bid if long else bar.ask
    certainty=None
    if mult==ONE:
        stop_hit=side.low<=plan.stop if long else side.high>=plan.stop
        target_hit=side.high>=plan.target if long else side.low<=plan.target
        assumption="OBSERVED_BAR_MODEL"
    else:
        # Bounds use separate extrema, not an invented simultaneous pair.
        # At bid_high, ask can be at most ask_high; at ask_low, bid can
        # be at least bid_low. These tighten guaranteed target bounds.
        if bar.ask.high<bar.bid.high or bar.ask.low<bar.bid.low:
            raise IngestError("EXECUTION_INVALID_STRESS_EXTREMA_ORDER")
        k=(mult-ONE)/2;tick=spec(bar.pair).tick
        upper=k*(bar.ask.high-bar.bid.low)+tick
        high_spread=bar.ask.high-bar.bid.high
        low_spread=bar.ask.low-bar.bid.low
        stop_hit=side.low-upper<=plan.stop if long else side.high+upper>=plan.stop
        guaranteed_stop=(side.low-k*low_spread<=plan.stop if long else
                         side.high+k*high_spread>=plan.stop)
        target_hit=(side.high-k*high_spread-tick>=plan.target if long else
                    side.low+k*low_spread+tick<=plan.target)
        if stop_hit:
            certainty="GUARANTEED_BOUND" if guaranteed_stop else "POSSIBLE_ONLY"
        assumption="CONSERVATIVE_SPREAD_ENVELOPE_NOT_OBSERVED"
    if stop_hit:
        return stop_event(plan,plan.stop,bar.time,"INTRABAR",
                          "STOP_AND_TARGET_STOP_FIRST" if target_hit else "STOP_INTRABAR",
                          target_hit,assumption,certainty)
    if target_hit:
        return target_event(plan,bar.time,"INTRABAR","TARGET_INTRABAR",assumption)
    return None
