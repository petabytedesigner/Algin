"""Causal research FX conversion. No API or fallback to future/stale quotes."""
from dataclasses import dataclass
from datetime import datetime,timedelta
from decimal import Decimal,InvalidOperation
from .oanda_mba import INSTRUMENTS,IngestError

CURRENCIES=frozenset(x for pair in INSTRUMENTS for x in pair.split("_"))
ZERO=Decimal(0)
ONE=Decimal(1)
def number(x):
    if isinstance(x,bool) or isinstance(x,float):
        raise IngestError("DECIMAL_REQUIRED")
    try:
        d=Decimal(x)
    except (TypeError,InvalidOperation,ValueError):
        raise IngestError("INVALID_DECIMAL") from None
    if not d.is_finite():
        raise IngestError("NONFINITE_DECIMAL")
    return d

def utc(t):
    if not isinstance(t,datetime) or t.utcoffset()!=timedelta(0):
        raise IngestError("EVENT_NOT_UTC")

@dataclass(frozen=True)
class Quote:
    instrument:str
    event_time:datetime
    phase:str
    bid:Decimal
    ask:Decimal
    def __post_init__(self):
        utc(self.event_time)
        if self.instrument not in INSTRUMENTS or self.phase not in ("OPEN","CLOSE"):
            raise IngestError("INVALID_CONVERSION_QUOTE")
        b,a=number(self.bid),number(self.ask)
        if not ZERO<b<a:
            raise IngestError("INVALID_CONVERSION_SPREAD")
        object.__setattr__(self,"bid",b)
        object.__setattr__(self,"ask",a)

def quote_from_candle(row,event_time,phase,bar=timedelta(minutes=15)):
    utc(event_time)
    if row["complete"] is not True:
        raise IngestError("INCOMPLETE_CONVERSION_CANDLE")
    t=row["time"]
    utc(t)
    if phase=="OPEN" and t==event_time:
        return Quote(row["instrument"],event_time,"OPEN",row["bid_open"],row["ask_open"])
    if phase=="CLOSE" and t+bar==event_time:
        return Quote(row["instrument"],event_time,"CLOSE",row["bid_close"],row["ask_close"])
    raise IngestError("CONVERSION_QUOTE_NOT_EXACT_EVENT")

def leg(source,target):
    if source+"_"+target in INSTRUMENTS:
        return source+"_"+target,True
    if target+"_"+source in INSTRUMENTS:
        return target+"_"+source,False
    return None

def route(source,target):
    if source not in CURRENCIES or target not in CURRENCIES:
        raise IngestError("UNSUPPORTED_CONVERSION_CURRENCY")
    if source==target:
        return ()
    direct=leg(source,target)
    if direct:
        return (direct,)
    a,b=leg(source,"USD"),leg("USD",target)
    if a and b:
        return (a,b)
    raise IngestError("CONVERSION_ROUTE_UNAVAILABLE")

@dataclass(frozen=True)
class Conversion:
    amount:Decimal
    source:str
    target:str
    event_time:datetime
    phase:str
    legs:tuple
    factor:Decimal

def convert(amount,source,target,event_time,phase,quotes):
    """Positive P&L sells source currency; negative liability acquires source.
    Exact-event direct route first, otherwise static USD bridge; no price-based route selection.
    """
    utc(event_time)
    if phase not in ("OPEN","CLOSE"):
        raise IngestError("INVALID_CONVERSION_PHASE")
    amt=number(amount)
    legs=route(source,target)
    factor=ONE
    for pair,forward in legs:
        q=quotes.get(pair)
        if not isinstance(q,Quote) or q.instrument!=pair or q.event_time!=event_time or q.phase!=phase:
            raise IngestError("MISSING_EXACT_CONVERSION_QUOTE")
        if forward:
            rate=q.bid if amt>=0 else q.ask
        else:
            rate=ONE/(q.ask if amt>=0 else q.bid)
        factor*=rate
    return Conversion(amt*factor,source,target,event_time,phase,legs,factor)

def liability_value(units,source,target,event_time,phase,quotes):
    """Positive conservative replacement-value estimate for risk/margin.
    This is not OANDA's historical account-specific positionValue factor.
    """
    n=number(units)
    if n<0:
        raise IngestError("NEGATIVE_NOTIONAL")
    return -convert(-n,source,target,event_time,phase,quotes).amount
