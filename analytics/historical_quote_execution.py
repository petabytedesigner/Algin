"""Offline EUR/USD quote-event execution model; no broker client or live writes.

Synthetic/recorded quote events only. No intrabar interpolation or fill claims.
All amounts in quote currency USD, explicit units and explicit cost assumptions.
"""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal
from analytics.conservative_backtest import dec
from analytics.historical_calendar import utc

from risk.trade_lifecycle import TradeRecord
from risk.trade_plan import InstrumentRules

@dataclass(frozen=True)
class ManagementPolicy:
    rules: InstrumentRules
    grade: str
    risk_pct: Decimal
    break_even: bool
    partial_close: bool
    trigger_r: Decimal = Decimal("1")
    fraction: Decimal = Decimal("0.5")

PIP = Decimal("0.0001")


@dataclass(frozen=True)
class Quote:
    time: datetime
    bid: Decimal
    ask: Decimal


@dataclass(frozen=True)
class ExecutionPolicy:
    spread_cap_pips: Decimal
    slippage_pips: Decimal
    latency: timedelta
    max_quote_gap: timedelta
    commission_usd_per_side: Decimal
    # Explicit modeled debit per rollover; no assumed broker rate or schedule.
    rollover_debit_usd: Decimal


def replay(quotes, *, decision_time, direction, units, stop, target,
           risk_budget_usd, policy, entry_gate, rollover_times, management=None, on_mark=None):
    """One independently simulated position. Optional modeled management; no portfolio."""
    if direction not in ("LONG", "SHORT") or not isinstance(policy, ExecutionPolicy):
        raise ValueError("Invalid direction/policy")
    decision = utc(decision_time)
    units, stop, target, budget = [dec(v, n) for v,n in zip(
        (units,stop,target,risk_budget_usd),("units","stop","target","risk budget"))]
    cap, slip, commission, financing = [dec(v,n) for v,n in zip(
        (policy.spread_cap_pips,policy.slippage_pips,policy.commission_usd_per_side,
         policy.rollover_debit_usd),("spread cap","slippage","commission","financing"))]
    if (min(units,stop,target,budget,cap)<=0 or units != units.to_integral_value()
        or min(slip,commission,financing)<0 or policy.latency<timedelta(0)
        or policy.max_quote_gap<=timedelta(0)):
        raise ValueError("Invalid execution assumptions")
    if (direction=="LONG" and stop>=target) or (direction=="SHORT" and stop<=target):
        raise ValueError("Invalid protection order")
    rollovers = tuple(utc(t) for t in rollover_times)
    if tuple(sorted(set(rollovers))) != rollovers:
        raise ValueError("Rollover times must be unique and chronological")
    if management is not None:
        if (not isinstance(management, ManagementPolicy)
            or management.rules.instrument != "EUR_USD"
            or management.rules.units_precision != 0
            or type(management.break_even) is not bool
            or type(management.partial_close) is not bool
            or not 0 < dec(management.fraction,"fraction") < 1
            or dec(management.trigger_r,"trigger") <= 0):
            raise ValueError("Invalid management policy")
    record = None
    remaining = units
    realized = Decimal("0")
    fees = commission
    prev = None
    entry = None
    entry_time = None
    trace = []
    ready = decision + policy.latency
    adverse = slip * PIP
    def result(status, **extra):
        return dict(status=status, research_only=True, broker_verified=False,
                    trace=trace, **extra)
    for q in quotes:
        t = utc(q.time)
        bid,ask = dec(q.bid,"bid"),dec(q.ask,"ask")
        if bid<=0 or ask<=bid or (prev is not None and t<=prev):
            raise ValueError("Invalid quote or chronology")
        if entry is not None and t-prev>policy.max_quote_gap:
            return result("UNRESOLVED_QUOTE_GAP",entry_time=entry_time.isoformat())
        prev=t
        if t<ready:
            continue
        if entry is None:
            if t-ready>policy.max_quote_gap:
                return result("NO_ENTRY_STALE_QUOTE")
            news=entry_gate(t)
            if news is not True:
                return result("NO_ENTRY_GATE")
            if (ask-bid)/PIP>cap:
                return result("NO_ENTRY_SPREAD")
            entry=ask+adverse if direction=="LONG" else bid-adverse
            if not (stop<entry<target if direction=="LONG" else target<entry<stop):
                return result("NO_ENTRY_INVALID_PROTECTION")
            nominal_risk=(abs(entry-stop)+adverse)*units+(3 if management and management.partial_close else 2)*commission
            if nominal_risk>budget:
                return result("NO_ENTRY_RISK_BUDGET")
            entry_time=t
            if management:
                signed = units if direction=="LONG" else -units
                record = TradeRecord("1","algin-sim","EUR_USD",direction,management.grade,
                    entry,stop,target,signed,signed,stop,management.risk_pct,t)
            trace.append(dict(event="ENTRY",time=t.isoformat(),price=str(entry),nominal_risk_usd=str(nominal_risk)))
        executable=bid if direction=="LONG" else ask
        hit_stop=executable<=stop if direction=="LONG" else executable>=stop
        hit_target=executable>=target if direction=="LONG" else executable<=target
        if not (hit_stop or hit_target):
            if record is not None:
                new_stop = record.break_even_target(bid=bid,ask=ask,trigger_r=management.trigger_r) if management.break_even else None
                amount = record.partial_close_units(management.rules,bid=bid,ask=ask,trigger_r=management.trigger_r,fraction=management.fraction) if management.partial_close else None
                if amount is not None:
                    price = executable-adverse if direction=="LONG" else executable+adverse
                    if price <= 0:
                        return result("UNRESOLVED_INVALID_EXIT")
                    realized += (price-entry)*amount*(1 if direction=="LONG" else -1)
                    remaining -= amount
                    fees += commission
                    record = replace(record,current_units=remaining if direction=="LONG" else -remaining,
                        partial_phases={"phase1":{"state":"CONFIRMED","units":str(amount)}})
                    trace.append(dict(event="PARTIAL",time=t.isoformat(),price=str(price),units=str(amount)))
                if new_stop is not None:
                    stop = new_stop
                    record = replace(record,current_stop=stop,be_state="CONFIRMED")
                    trace.append(dict(event="BE",time=t.isoformat(),price=str(stop)))
            if on_mark is not None:
                debit = financing*sum(entry_time<r<=t for r in rollovers)
                on_mark(dict(time=t, bid=bid, ask=ask, remaining_units=remaining,
                    realized_gross=realized, unrealized=(executable-entry)*remaining*(1 if direction=="LONG" else -1),
                    fees=fees, financing=debit))
            continue
        exit_price=(executable-adverse if direction=="LONG" else executable+adverse) if hit_stop else target
        if exit_price<=0:
            return result("UNRESOLVED_INVALID_EXIT")
        gross=realized+(exit_price-entry)*remaining*(1 if direction=="LONG" else -1)
        debit=financing*sum(entry_time<r<=t for r in rollovers)
        fees += commission
        net=gross-fees-debit
        trace.append(dict(event="SL" if hit_stop else "TP",time=t.isoformat(),price=str(exit_price)))
        if on_mark is not None:
            on_mark(dict(time=t,bid=bid,ask=ask,remaining_units=Decimal("0"),
                realized_gross=gross,unrealized=Decimal("0"),fees=fees,financing=debit))
        return result("RESOLVED_MODELED_EXECUTION",gross_usd=str(gross),
                      commission_usd=str(fees),financing_usd=str(debit),
                      modeled_net_usd=str(net),spread_slippage_embedded=True)
    return result("UNRESOLVED_END" if entry is not None else "NO_ENTRY_NO_QUOTE")

