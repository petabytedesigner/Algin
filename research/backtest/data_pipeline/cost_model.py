"""Pure explicit cost scenario primitives; not a claim of historical broker fees."""
from datetime import date,datetime,time,timedelta,timezone
from decimal import Decimal,ROUND_CEILING,ROUND_FLOOR
from zoneinfo import ZoneInfo
from .fx_conversion import number,ZERO,ONE,utc
from .oanda_mba import IngestError

USD_SCALE=Decimal("100000")
YEAR=Decimal(365)
NY=ZoneInfo("America/New_York")

def nonnegative(x):
    d=number(x)
    if d<ZERO:
        raise IngestError("NEGATIVE_MODELED_COST")
    return d

def market_fill(side,bid,ask,pip_size,slippage_pips,price_step):
    b,a,p,s,step=number(bid),number(ask),number(pip_size),nonnegative(slippage_pips),number(price_step)
    if side not in ("BUY","SELL") or not ZERO<b<a or p<=0 or step<=0:
        raise IngestError("INVALID_MODELED_FILL")
    value=a+p*s if side=="BUY" else b-p*s
    filled=(value/step).to_integral_value(rounding=ROUND_CEILING if side=="BUY" else ROUND_FLOOR)*step
    if filled<=0:
        raise IngestError("NONPOSITIVE_FILL")
    return filled

def widen_quote(bid,ask,multiple):
    """Stress a simultaneous quote only; not independently observed intrabar extrema."""
    b,a,m=number(bid),number(ask),number(multiple)
    if not ZERO<b<a or m<ONE:
        raise IngestError("INVALID_SPREAD_STRESS")
    center=(a+b)/2
    half=(a-b)*m/2
    if center-half<=0:
        raise IngestError("INVALID_SPREAD_STRESS")
    return center-half,center+half

def commission_usd(notional_usd,rate_per_100k_usd,min_usd="0"):
    n,r,m=nonnegative(notional_usd),nonnegative(rate_per_100k_usd),nonnegative(min_usd)
    return max(m,n*r/USD_SCALE) if n else ZERO

def financing_usd(notional_usd,annual_debit_rate,charged_days):
    n,r=nonnegative(notional_usd),nonnegative(annual_debit_rate)
    if type(charged_days) is not int or not 0<=charged_days<=14:
        raise IngestError("INVALID_FINANCING_DAYS")
    return n*r*Decimal(charged_days)/YEAR

def modeled_rollovers(entry,exit):
    """Hypothetical NY 17:00 weekday schedule, Wed triple.
    Positions held immediately before cutoff charged; same-time entry occurs afterwards.
    Not actual historical holiday/settlement schedule.
    """
    utc(entry);utc(exit)
    if exit<entry:
        raise IngestError("REVERSED_TRADE_TIMES")
    day=entry.astimezone(NY).date()
    last=exit.astimezone(NY).date()
    while day<=last:
        t=datetime.combine(day,time(17),tzinfo=NY).astimezone(timezone.utc)
        if day.weekday()<5 and entry<t<=exit:
            yield t,3 if day.weekday()==2 else 1
        day+=timedelta(days=1)
