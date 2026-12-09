"""Single-instrument chronological research replay; no broker connectivity."""
from itertools import chain
from datetime import timedelta
from decimal import Decimal
from analytics.historical_calendar import utc
from analytics.conservative_backtest import dec
from analytics.historical_planned_execution import replay_planned
from analytics.historical_realized_ledger import RealizedLedger
from analytics.historical_nav import PositionMarks
from risk.trade_plan import AccountFunds, ExposureBook, LossState

def replay_sequence(candidates, quotes, *, starting_balance, instrument,
                    execution_policy, calendar, risk_policy, require_session,
                    rollover_times, loss_cooldown, management=None):
    """Candidates are (unique id, signal, ATR, structure level), already causal.
    UTC day accounting uses last causal NAV before midnight and negative\n    realized balance changes (including costs); no broker liquidation model.
    Signals during an open position or pending entry are not queued.
    """
    if instrument.instrument != "EUR_USD" or not risk_policy.block_duplicate_instrument:
        raise ValueError("Single EUR/USD position policy required")
    if not isinstance(loss_cooldown, timedelta) or loss_cooldown < timedelta(0):
        raise ValueError("Explicit nonnegative cooldown required")
    ledger = RealizedLedger(starting_balance)
    peak = ledger.balance
    daily_loss = Decimal("0")
    day_start = ledger.balance
    day = None
    day_start_source = "FLAT_BALANCE"
    cooldown = None
    blocked_until = None
    previous_signal = None
    seen = set()
    results = []
    last_quote = None
    def checked():
        nonlocal last_quote
        for q in quotes:
            t = utc(q.time)
            if last_quote is not None and t <= last_quote:
                raise ValueError("Nonchronological quote stream")
            if dec(q.bid,"bid") <= 0 or dec(q.ask,"ask") <= dec(q.bid,"bid"):
                raise ValueError("Invalid quote")
            last_quote = t
            yield q
    stream = iter(checked())
    rollovers = tuple(rollover_times)
    for ident, signal, atr, structure in candidates:
        t = utc(signal.timestamp)
        if not isinstance(ident,str) or not ident or ident in seen or (previous_signal is not None and t < previous_signal):
            raise ValueError("Invalid candidate identity or chronology")
        seen.add(ident)
        previous_signal = t
        if signal.instrument != "EUR_USD":
            raise ValueError("Unexpected instrument")
        def skip(status):
            results.append(dict(id=ident,status=status,research_only=True,broker_verified=False))
        if ledger.blocked:
            skip("NO_ENTRY_UNRESOLVED_ACCOUNT")
            continue
        if blocked_until is not None and t <= blocked_until:
            skip("NO_ENTRY_POSITION_OR_PENDING")
            continue
        ready = t + execution_policy.latency
        q = next((q for q in stream if utc(q.time) >= ready), None)
        if q is None:
            skip("NO_ENTRY_NO_QUOTE")
            continue
        now = utc(q.time)
        blocked_until = now
        if now.date() != day:
            day, day_start, daily_loss = now.date(), ledger.balance, Decimal("0")
            day_start_source = "FLAT_BALANCE"
        account = AccountFunds("research","USD",ledger.balance,ledger.balance,
            ledger.balance,Decimal("0"),0,0,ident)
        losses = LossState(peak,ledger.consecutive_losses,True,
            {"EUR_USD":cooldown} if cooldown else {},day_start,daily_loss)
        marks = PositionMarks(ledger.balance,instrument.margin_rate)
        result = replay_planned(chain((q,),stream),decision_time=t,signal=signal,atr=atr,
            account=account,instrument=instrument,exposure=ExposureBook("research",(),True,True),
            losses=losses,execution_policy=execution_policy,calendar=calendar,risk_policy=risk_policy,
            require_session=require_session,rollover_times=rollovers,snapshot_time=now,
            structure_level=structure,management=management,on_mark=marks.record)
        before = ledger.balance
        previous_balance = before
        previous_nav = before
        for mark in marks.marks:
            mark_day = mark["time"].date()
            if mark_day != day:
                day, day_start, daily_loss = mark_day, previous_nav, Decimal("0")
                day_start_source = "LAST_CAUSAL_NAV"
                if day_start <= 0:
                    day_start_source = "INVALID_NAV"
            daily_loss += max(Decimal("0"), previous_balance-mark["balance"])
            previous_balance, previous_nav = mark["balance"], mark["nav"]
        # Consume before applying account blocks, since the modeled exit still occurred.
        ledger.consume(ident,result)
        if marks.marks:
            blocked_until = marks.marks[-1]["time"]
            peak = max(peak,marks.marks[-1]["peak_nav"])
            if day_start_source == "INVALID_NAV" or any(m["margin_deficit"] for m in marks.marks):
                ledger.blocked = True
        if result["status"] == "RESOLVED_MODELED_EXECUTION":
            net = ledger.balance-before
            close = ledger.last_close
            if net < 0:
                cooldown = close + loss_cooldown
        results.append(dict(result,id=ident,balance_before=before,balance_after=ledger.balance,
            peak_nav=peak,account_blocked=ledger.blocked, day_start_nav=day_start,
            daily_realized_loss_home=daily_loss, day_start_source=day_start_source))
    return dict(results=results,balance=ledger.balance,blocked=ledger.blocked,
                research_only=True,broker_verified=False)
