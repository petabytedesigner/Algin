"""Independent arithmetic/first-touch checks against raw native MBA archive rows.
Only unmodified native spread and zero modeled additional costs in phase Ë.
"""
from bisect import bisect_left
from decimal import Decimal as D,ROUND_FLOOR,ROUND_CEILING
from ..execution_engine.models import BAR
from ..data_pipeline.diagnose_pilot import require

def check_trade(r,data,policy):
    p=r.plan;i=p.intent;s=data.series[r.pair]
    require(p.cost_scenario.id=="SPREAD_ONLY_DIAGNOSTIC" and p.cost_scenario.spread_multiple==1 and
            p.cost_scenario.entry_slip==p.cost_scenario.exit_slip==0 and p.cost_scenario.delay_bars==0 and
            p.cost_scenario.commission_per_100k_usd==p.cost_scenario.annual_financing_debit==0,
            "INTEGRATION_SPOT_SCOPE")
    entry=s.raw(r.entry_at)
    long=r.direction=="LONG";sign=D(1 if long else -1);side="bid" if long else "ask"
    require(entry is not None and r.entry_at==i.candle_time+BAR and
            p.native_open.bid==entry["bid_open"] and p.native_open.ask==entry["ask_open"],
            "INTEGRATION_SPOT_ENTRY_BAR")
    actual=entry["ask_open" if long else "bid_open"]
    pip=D("0.01" if r.pair.endswith("_JPY") else "0.0001");tick=pip/10
    distance=max(i.atr*policy.atr_multiple,policy.minimum_stop_pips*pip)
    def rounding(x,up):return (x/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*tick
    sl=rounding(actual-sign*distance,not long);risk=abs(actual-sl)
    tp=rounding(actual+sign*risk*policy.reward_risk,long)
    require((actual,actual,sl,tp,risk)==(p.entry_reference,p.entry_fill,p.stop,p.target,p.planned_risk_per_unit),
            "INTEGRATION_SPOT_ENTRY_PROTECTION")
    require(sl>0 and tp>0 and risk>0 and r.planned_risk_quote==risk*r.quantity,"INTEGRATION_SPOT_RISK")
    event=None;prev=None
    for row in s.rows[bisect_left(s.times,r.entry_at):bisect_left(s.times,r.exit.bar_open)+1]:
        t=row["time"];o=row[side+"_open"];lo=row[side+"_low"];hi=row[side+"_high"]
        at_stop=o<=sl if long else o>=sl
        at_target=o>=tp if long else o<=tp
        suffix="_GAP_OPEN" if prev is not None and t>prev+BAR else "_OPEN"
        if at_stop:event=(t,t,"OPEN","STOP"+suffix,o,o,False)
        elif at_target:event=(t,t,"OPEN","TARGET"+suffix,tp,tp,False)
        else:
            stop=lo<=sl if long else hi>=sl
            target=hi>=tp if long else lo<=tp
            if stop:event=(t,t+BAR,"INTRABAR","STOP_AND_TARGET_STOP_FIRST" if target else "STOP_INTRABAR",sl,sl,target)
            elif target:event=(t,t+BAR,"INTRABAR","TARGET_INTRABAR",tp,tp,False)
        if event:break
        prev=t
    x=r.exit
    require(event==(x.bar_open,x.recognized_at,x.phase,x.reason,x.trigger_reference,x.fill,x.both_levels_touched),
            "INTEGRATION_SPOT_FIRST_TOUCH")
    gross=(x.fill-actual)*sign*r.quantity
    require(gross==r.gross_quote and gross/r.planned_risk_quote==r.gross_quote_r,"INTEGRATION_SPOT_QUOTE_PNL")
    # All eight FX quote currencies in scope are USD, CAD, JPY. Exact opening
    # replacement rate for risk; positive/negative liquidation side on exit.
    quote=r.pair.split("_")[1]
    def usd(value,t):
        if quote=="USD":return value
        require(quote in ("CAD","JPY"),"INTEGRATION_SPOT_CURRENCY")
        q=data.series["USD_"+quote].raw(t)
        return None if q is None else value*(D(1)/q["ask_open" if value>=0 else "bid_open"])
    planned=-usd(-r.planned_risk_quote,r.entry_at)
    home=usd(gross,x.bar_open)
    require(planned==r.planned_risk_home and home==r.gross_home and home==r.net_home and
            (r.net_r is None if home is None else r.net_r==home/planned),"INTEGRATION_SPOT_HOME_PNL")
    require(r.entry_commission_home==r.exit_commission_home==r.financing_home==0,
            "INTEGRATION_SPOT_COST")
    return True
