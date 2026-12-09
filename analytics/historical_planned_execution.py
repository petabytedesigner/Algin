"""Research-only bridge to production session and risk rules.

Caller supplies point-in-time simulated account/exposure/loss snapshots.
Never constructs verified broker evidence or connects to a broker.
"""
from itertools import chain
from datetime import timedelta
from decimal import Decimal
from data.market_sessions import MarketSessions
from risk.trade_plan import TradePlanner, PlanRejected, QuoteConversions
from analytics.historical_quote_execution import replay, ManagementPolicy
from analytics.historical_calendar import utc
from analytics.conservative_backtest import dec


def replay_planned(quotes, *, decision_time, signal, atr, account, instrument,
                   exposure, losses, execution_policy, calendar, risk_policy,
                   require_session, rollover_times, snapshot_time, structure_level=None, management=None, on_mark=None):
    if account.currency != "USD" or instrument.instrument != "EUR_USD" or instrument.units_precision != 0:
        raise ValueError("Research bridge supports EUR/USD USD accounts only")
    if type(require_session) is not bool or calendar is None or risk_policy is None:
        raise ValueError("Explicit session, calendar and risk policy required")
    decision = utc(decision_time)
    if utc(signal.timestamp) != decision:
        raise ValueError("Signal timestamp mismatch")
    if execution_policy.latency < timedelta(0):
        raise ValueError("Negative latency")
    ready = decision + execution_policy.latency
    sessions = MarketSessions()
    def reject(status, **extra):
        return dict(status=status, research_only=True, broker_verified=False, **extra)
    iterator = iter(quotes)
    previous = None
    for q in iterator:
        t = utc(q.time)
        bid, ask = dec(q.bid,"bid"), dec(q.ask,"ask")
        if bid <= 0 or ask <= bid or (previous is not None and t <= previous):
            raise ValueError("Invalid quote chronology")
        previous = t
        if t < ready:
            continue
        if t-ready > execution_policy.max_quote_gap:
            return reject("NO_ENTRY_STALE_QUOTE")
        if not sessions.market_week_open(t) or (require_session and not sessions.can_trade(t)):
            return reject("NO_ENTRY_SESSION")
        if utc(snapshot_time) != t:
            return reject("NO_ENTRY_SNAPSHOT_TIME_MISMATCH")
        news = calendar.evaluate_entry(t,instrument="EUR_USD")
        if news["hypothetical_entry_allowed"] is not True:
            return reject("NO_ENTRY_NEWS", historical_news=news)
        # USD quote currency, conservative ask for base-currency margin valuation.
        quote = QuoteConversions("EUR_USD",bid,ask,t,Decimal("1"),ask)
        try:
            plan = TradePlanner(risk_policy).plan(signal,atr,account,instrument,quote,
                exposure,losses,now=t,structure_level=structure_level)
        except PlanRejected as e:
            return reject("NO_ENTRY_RISK_POLICY",reason=str(e),historical_news=news)
        # Planner sizes without execution costs; reduce units only, never enlarge.
        slip = dec(execution_policy.slippage_pips,"slippage")*Decimal("0.0001")
        commission = dec(execution_policy.commission_usd_per_side,"commission")
        if slip < 0 or commission < 0:
            raise ValueError("Negative execution costs")
        if management is not None:
            if not isinstance(management, ManagementPolicy):
                raise ValueError("Invalid management policy")
            from dataclasses import replace
            management = replace(management,rules=instrument,grade=plan.grade,risk_pct=plan.reserved_risk_pct)
        available = plan.risk_budget_home-(3 if management and management.partial_close else 2)*commission
        per_unit = abs(plan.entry-plan.stop_loss)+2*slip
        units = min(abs(plan.units),available//per_unit)
        if units < instrument.minimum_trade_size or units <= 0:
            return reject("NO_ENTRY_COST_ADJUSTED_RISK")
        result = replay(chain((q,),iterator),decision_time=decision,
            direction=plan.direction,units=units,stop=plan.stop_loss,target=plan.take_profit,
            risk_budget_usd=plan.risk_budget_home,policy=execution_policy,
            entry_gate=lambda when: when == t,rollover_times=rollover_times,management=management,on_mark=on_mark)
        return dict(result,historical_news=news,modeled_plan_units=str(units),
                    risk_budget_usd=str(plan.risk_budget_home),session=sessions.active_session(t))
    return reject("NO_ENTRY_NO_QUOTE")

