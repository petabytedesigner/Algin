"""Native first-touch and full modeled cost reconciliation for F.
Independent arithmetic using archived row fields; no broker or synthetic path.
"""
from bisect import bisect_left
from datetime import datetime,time,timedelta,timezone
from decimal import Decimal as D,ROUND_FLOOR,ROUND_CEILING
from zoneinfo import ZoneInfo
from ..execution_engine.models import BAR
from ..data_pipeline.diagnose_pilot import require
from ..data_pipeline.oanda_mba import nominal_week_open

NY=ZoneInfo("America/New_York")

def convert_usd(value,currency,t,data):
    if currency=="USD":return value
    if currency in ("EUR","GBP","AUD","NZD"):
        q=data.series[currency+"_USD"].raw(t)
        return None if q is None else value*q["bid_open" if value>=0 else "ask_open"]
    require(currency in ("JPY","CAD"),"BASELINE_CHECK_CURRENCY")
    q=data.series["USD_"+currency].raw(t)
    return None if q is None else value*(D(1)/q["ask_open" if value>=0 else "bid_open"])

def liability_usd(quantity,currency,t,data):
    amount=convert_usd(-quantity,currency,t,data)
    return None if amount is None else -amount

def verify_result(r,data,policy,costs):
    p=r.plan;x=r.exit;i=p.intent;s=data.series[r.pair]
    require(p.cost_scenario==costs and costs.spread_multiple==1 and costs.delay_bars==0 and r.home_currency=="USD",
            "BASELINE_CHECK_MODEL_SCOPE")
    entry=s.raw(r.entry_at)
    long=r.direction=="LONG";sign=D(1 if long else -1);side="bid" if long else "ask"
    require(entry is not None and r.entry_at==i.candle_time+BAR and p.native_open.bid==entry["bid_open"]
            and p.native_open.ask==entry["ask_open"],"BASELINE_CHECK_ENTRY_NATIVE")
    ref=entry["ask_open" if long else "bid_open"]
    pip=D("0.01" if r.pair.endswith("_JPY") else "0.0001");tick=pip/10
    def rounding(v,up):return (v/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*tick
    fill=rounding(ref+sign*costs.entry_slip*pip,long)
    distance=max(i.atr*policy.atr_multiple,policy.minimum_stop_pips*pip)
    sl=rounding(ref-sign*distance,not long);risk=abs(ref-sl)
    tp=rounding(ref+sign*risk*policy.reward_risk,long)
    require((ref,fill,sl,tp,risk)==(p.entry_reference,p.entry_fill,p.stop,p.target,p.planned_risk_per_unit)
            and abs(fill-ref)/pip==p.entry_slippage_pips and
            (entry["ask_open"]-entry["bid_open"])/pip==p.entry_spread_pips,"BASELINE_CHECK_PROTECTION")
    event=None;prev=None;unknown_path=False
    for row in s.rows[bisect_left(s.times,r.entry_at):bisect_left(s.times,x.bar_open)+1]:
        t=row["time"];o=row[side+"_open"];lo=row[side+"_low"];hi=row[side+"_high"]
        suffix="_OPEN"
        if prev is not None and t>prev+BAR:
            suffix="_GAP_OPEN"
            g=prev+BAR
            while g<t:
                if nominal_week_open(g):unknown_path=True
                g+=BAR
        if (o<=sl if long else o>=sl):
            event=(t,t,"OPEN","STOP"+suffix,o,rounding(o-sign*costs.exit_slip*pip,not long),False)
        elif (o>=tp if long else o<=tp):event=(t,t,"OPEN","TARGET"+suffix,tp,tp,False)
        else:
            stop=lo<=sl if long else hi>=sl;target=hi>=tp if long else lo<=tp
            if stop:event=(t,t+BAR,"INTRABAR","STOP_AND_TARGET_STOP_FIRST" if target else "STOP_INTRABAR",
                           sl,rounding(sl-sign*costs.exit_slip*pip,not long),target)
            elif target:event=(t,t+BAR,"INTRABAR","TARGET_INTRABAR",tp,tp,False)
        if event:break
        prev=t
    require(event==(x.bar_open,x.recognized_at,x.phase,x.reason,x.trigger_reference,x.fill,x.both_levels_touched)
            and abs(x.fill-x.trigger_reference)/pip==x.exit_slippage_pips and r.gap_path_unknown==unknown_path,
            "BASELINE_CHECK_FIRST_TOUCH")
    base,quote=r.pair.split("_")
    planned_quote=risk*r.quantity
    planned=liability_usd(planned_quote,quote,r.entry_at,data)
    gross=(x.fill-fill)*sign*r.quantity;home=convert_usd(gross,quote,x.bar_open,data)
    require(planned is not None and planned>0 and planned_quote==r.planned_risk_quote and
            planned==r.planned_risk_home and gross==r.gross_quote and gross/planned_quote==r.gross_quote_r and
            home==r.gross_home and (r.gross_r is None if home is None else r.gross_r==home/planned),
            "BASELINE_CHECK_GROSS")
    def commission(t):
        if costs.commission_per_100k_usd==0:return D(0)
        n=liability_usd(r.quantity,base,t,data)
        return None if n is None else n*costs.commission_per_100k_usd/D(100000)
    fee_entry=commission(r.entry_at);fee_exit=commission(x.bar_open)
    require(fee_entry is not None and fee_entry==r.entry_commission_usd==r.entry_commission_home and
            fee_exit==r.exit_commission_usd==r.exit_commission_home,"BASELINE_CHECK_COMMISSION")
    day=r.entry_at.astimezone(NY).date();last=x.bar_open.astimezone(NY).date();charges=[]
    while day<=last:
        cutoff=datetime.combine(day,time(17),tzinfo=NY).astimezone(timezone.utc)
        if day.weekday()<5 and r.entry_at<cutoff<=x.bar_open:
            days=3 if day.weekday()==2 else 1
            if costs.annual_financing_debit==0:fee=D(0)
            else:
                n=liability_usd(r.quantity,base,cutoff,data)
                fee=None if n is None else n*costs.annual_financing_debit*D(days)/D(365)
            charges.append((cutoff,days,fee,fee))
        day+=timedelta(days=1)
    require(charges==[(f.cutoff,f.charged_days,f.usd,f.home) for f in r.rollovers],
            "BASELINE_CHECK_ROLLOVER")
    finance=None if any(f[2] is None for f in charges) else sum((f[2] for f in charges),D(0))
    net=None if home is None or fee_exit is None or finance is None else home-fee_entry-fee_exit-finance
    require(finance==r.financing_home and net==r.net_home and
            (r.net_r is None if net is None else r.net_r==net/planned) and
            r.monetary_valuation_known==(net is not None),"BASELINE_CHECK_NET")
    return True
