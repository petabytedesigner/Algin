"""Global event-grid driver; MID signal callback receives only completed prior bars."""
from collections.abc import Mapping
from ..execution_engine.models import BAR,Bar,grid
from ..data_pipeline.oanda_mba import INSTRUMENTS,IngestError
from .engine import Portfolio

def run_grid(portfolio,bars_by_pair,horizon,signal_at=None):
    """Streams observed native bars. No per-trade forward scan.

    Input streams must be pre-scoped to development/authorized horizon.
    Current bar OPEN alone flows into Portfolio.step; its extrema are
    delivered at its next close. A causal MID signal provider receives prior
    completed observed pair/time bars only, not the current open/extrema.
    """
    if not isinstance(portfolio,Portfolio) or not isinstance(bars_by_pair,Mapping) or not set(bars_by_pair)<=set(INSTRUMENTS):
        raise IngestError("PORTFOLIO_GRID_INPUT")
    grid(horizon)
    if horizon<=portfolio.start:
        raise IngestError("PORTFOLIO_HORIZON_RANGE")
    cursors={k:iter(v) for k,v in bars_by_pair.items()}
    heads={};last={}
    def pull(k):
        b=next(cursors[k],None)
        if b is not None:
            if (not isinstance(b,Bar) or b.pair!=k or b.time<portfolio.start
                or (k in last and b.time<=last[k])):
                raise IngestError("PORTFOLIO_STREAM_BAR_ORDER_OR_SCOPE")
            last[k]=b.time
        heads[k]=b
    for k in sorted(cursors):pull(k)
    t=portfolio.start;prior={}
    while t<horizon:
        # Signal callback is invoked before current opening quote construction.
        c=tuple(signal_at(t,dict(prior))) if signal_at is not None else ()
        current={}
        for k in sorted(cursors):
            b=heads[k]
            if b is not None and b.time<t:
                raise IngestError("PORTFOLIO_STREAM_SKIPPED_BAR")
            if b is not None and b.time==t:
                current[k]=b
        portfolio.step(t,prior,{k:b.opening() for k,b in current.items()},c)
        prior=current;t+=BAR
        # Do not pull another row once the exclusive horizon is reached.
        if t<horizon:
            for k in current:pull(k)
    return portfolio.finish(horizon,prior)
