"""Isolated single-intent replay driver; not a portfolio or capital simulator."""
from dataclasses import dataclass
from collections.abc import Mapping
from .models import BAR,Bar,grid
from .fills import prepare_entry,SetupJournal
from .lifecycle import Trade,Result,Horizon
from ..data_pipeline.oanda_mba import IngestError

@dataclass(frozen=True)
class Replay:
    status:str
    reason:str
    trade:Result|Horizon|None=None

def merge_quotes(quote,lookup):
    raw=lookup(quote.event_time,quote.phase) if lookup is not None else {}
    if raw is None:
        raw={}
    if not isinstance(raw,Mapping):
        raise IngestError("EXECUTION_REPLAY_QUOTE_MAP")
    if quote.instrument in raw and raw[quote.instrument]!=quote:
        raise IngestError("EXECUTION_REPLAY_OWN_QUOTE_CONFLICT")
    return {**raw,quote.instrument:quote}

def simulate_intent(intent,bars,horizon,policy,costs,quantity,home,
                    *,quote_at=None,journal=None,source_confirmed_gap=False):
    """Replay a single candidate; all bars must be native, chronological.

    Only complete bars ending no later than exclusive horizon are processed.
    No new order is scheduled after a missing exact entry opening. A terminal
    mark (if known) is not a realized exit. Portfolio must not call this
    forward-scanning driver to release capital ahead of global event time.
    """
    grid(horizon)
    due=intent.decision_time+costs.delay_bars*BAR
    if due>=horizon:
        return Replay("PENDING","ENTRY_AFTER_HORIZON")
    j=journal if journal is not None else SetupJournal()
    trade=None;previous=None
    def rollover_lookup(t):
        return quote_at(t,"OPEN") if quote_at is not None else {}
    for bar in bars:
        if not isinstance(bar,Bar) or bar.pair!=intent.pair:
            raise IngestError("EXECUTION_REPLAY_BAR_SCOPE")
        if bar.time>=horizon:
            break
        if previous is not None and bar.time<=previous:
            raise IngestError("EXECUTION_REPLAY_BAR_ORDER")
        previous=bar.time
        if bar.time<due:
            continue
        if bar.time+BAR>horizon:
            raise IngestError("EXECUTION_REPLAY_PARTIAL_BAR")
        q=bar.opening()
        if trade is None:
            entry=prepare_entry(intent,bar.time,q,policy,costs)
            if entry.status!="READY":
                return Replay(entry.status,entry.reason)
            opening=merge_quotes(q,quote_at)
            try:
                trade=Trade(entry.plan,quantity,home,opening,j)
            except IngestError as e:
                if str(e) in ("MISSING_EXACT_CONVERSION_QUOTE","ENTRY_DUPLICATE_SETUP"):
                    return Replay("REJECTED",str(e))
                raise
        else:
            opening=merge_quotes(q,quote_at)
            result=trade.on_open(q,opening,source_confirmed_gap=source_confirmed_gap,
                                 rollover_lookup=rollover_lookup)
            if result is not None:
                return Replay("CLOSED_MODELED",result.exit.reason,result)
        result=trade.on_close(bar,opening)
        if result is not None:
            return Replay("CLOSED_MODELED",result.exit.reason,result)
    if trade is None:
        return Replay("REJECTED","ENTRY_GAP_CANCELLED")
    closing=None
    if trade.last_close==horizon:
        closing=merge_quotes(trade.last_mark,quote_at)
    unresolved=trade.finish(horizon,closing,rollover_lookup)
    return Replay(unresolved.status,"HORIZON_NO_REALIZED_EXIT",unresolved)
