"""Phase E: offline descriptive metrics, exact ledger contract, no price IO."""
from collections import Counter
from datetime import datetime
from decimal import Decimal
import math
import pandas as pd
from ..portfolio_engine.ledger import canon,verify
from ..data_pipeline.oanda_mba import INSTRUMENTS,IngestError
from ..execution_engine.models import spec
from utils.time_tools import parse_utc

COLS=("pair","setup_id","direction","grade","entry","recognized","session","cost_scenario",
      "year","month","hour_utc","exit_reason","known","unknown_path","possible_only_stop",
      "net_r","gross_r","gross_quote_r","explicit_cost_r","slippage_quote_r","opening_spread_stop_pct",
      "mae_known_r","mfe_known_r","mae_possible_r","mfe_possible_r","duration_min_lower","duration_min_upper")

def fail(reason):
    raise IngestError("STATISTICS_"+reason)

def dec(x):
    if x is None or isinstance(x,bool):fail("INVALID_NUMBER")
    try:
        v=Decimal(str(x))
    except Exception:
        fail("INVALID_NUMBER")
    if not v.is_finite():fail("INVALID_NUMBER")
    return v

def num(x):
    v=float(dec(x))
    if not math.isfinite(v):fail("INVALID_NUMBER")
    return v

def optional(x):return None if x is None else num(x)

def stamp(x):
    if not isinstance(x,str):fail("INVALID_TIME")
    t=parse_utc(x)
    if t is None or t.utcoffset() is None or t.utcoffset().total_seconds()!=0:fail("INVALID_TIME")
    return t

def trade_row(r):
    """Wire Result as emitted by DH. R denominator never changes after entry."""
    pair=r["pair"];setup=r["setup_id"];plan=r["plan"];intent=plan["intent"];exit=r["exit"]
    entry=stamp(r["entry_at"]);bar=stamp(exit["bar_open"]);end=stamp(exit["recognized_at"])
    if (pair not in INSTRUMENTS or not setup or r["direction"] not in ("LONG","SHORT") or
        r["grade"] not in ("A","B","C","D") or (intent["pair"],intent["setup_id"],intent["direction"],intent["grade"])!=
        (pair,setup,r["direction"],r["grade"]) or stamp(plan["entry_at"])!=entry or not entry<=bar<=end):
        fail("TRADE_ID_OR_TIME")
    risk=dec(r["planned_risk_home"]);riskq=dec(r["planned_risk_quote"])
    unit=dec(plan["planned_risk_per_unit"]);qty=dec(r["quantity"])
    if min(risk,riskq,unit,qty)<=0 or riskq!=unit*qty:fail("RISK_DENOMINATOR")
    values=[r[k] for k in ("gross_home","entry_commission_home","exit_commission_home","financing_home")]
    path=r["gap_path_unknown"]
    if type(path) is not bool or type(r["monetary_valuation_known"]) is not bool:fail("UNKNOWN_FLAG")
    complete=all(x is not None for x in values)
    if complete:
        gross,entry_fee,exit_fee,finance=map(dec,values)
        if min(entry_fee,exit_fee,finance)<0:fail("NEGATIVE_FEE")
        if (r["net_home"] is None or dec(r["net_home"])!=gross-entry_fee-exit_fee-finance or
            dec(r["net_r"])!=dec(r["net_home"])/risk or dec(r["gross_r"])!=gross/risk):
            fail("TRADE_RECONCILIATION")
    elif r["net_home"] is not None or r["net_r"] is not None:fail("INCOMPLETE_NET")
    if r["monetary_valuation_known"]!=complete or r["keep_risk_reservation"]!=(not complete or path):
        fail("UNCERTAINTY_RECONCILIATION")
    known=complete and not path
    def excursion(k):
        val=r[k]
        if val is None:return None
        if dec(val)<0:fail("NEGATIVE_EXCURSION")
        return num(dec(val)/unit)
    mae=excursion("mae_known_quote_per_unit");mfe=excursion("mfe_known_quote_per_unit")
    maep=excursion("mae_possible_quote_per_unit");mfep=excursion("mfe_possible_quote_per_unit")
    if mae is None or mfe is None or (maep is not None and maep<mae) or (mfep is not None and mfep<mfe):
        fail("EXCURSION_BOUNDS")
    slip=(dec(plan["entry_slippage_pips"])+dec(exit["exit_slippage_pips"]))*spec(pair).pip/unit
    spread=dec(plan["entry_spread_pips"])*spec(pair).pip/unit*100
    if min(slip,spread)<0:fail("NEGATIVE_EXECUTION_COST")
    return dict(zip(COLS,(pair,setup,r["direction"],r["grade"],entry,end,plan["session_name"] or "NONE",
        r["cost_scenario"],entry.year,entry.strftime("%Y-%m"),entry.hour,exit["reason"],known,path,
        exit.get("stress_stop_certainty")=="POSSIBLE_ONLY",num(r["net_r"]) if known else None,
        num(r["gross_r"]) if known else None,num(r["gross_quote_r"]) if known else None,
        num((entry_fee+exit_fee+finance)/risk) if known else None,num(slip),num(spread),
        mae,mfe,maep,mfep,(bar-entry).total_seconds()/60,(end-entry).total_seconds()/60)))

def frame(results):
    """For independent execution diagnostics; accepts serialized Results only."""
    rows=[];keys=set()
    for r in results:
        x=trade_row(r);key=(x["pair"],x["setup_id"])
        if key in keys:fail("DUPLICATE_TRADE")
        keys.add(key);rows.append(x)
    return pd.DataFrame(rows,columns=COLS)

def avg(s):
    known=s.dropna()
    return None if known.empty else float(known.mean())

def pf(values):
    pos=sum(x for x in values if x>0);neg=-sum(x for x in values if x<0)
    return {"value":pos/neg if neg else None,
            "status":"FINITE" if neg else ("NO_LOSSES" if pos else "UNDEFINED")}

def summarize(df):
    known=df[df["known"]==True]  # unknown is not a zero or win/loss
    r=known["net_r"].tolist();g=known["gross_r"].tolist()
    wins=sum(x>0 for x in r);losses=sum(x<0 for x in r)
    out={"closed":len(df),"known":len(r),"unknown":len(df)-len(r),"wins":wins,"losses":losses,
         "breakeven":len(r)-wins-losses,"win_rate":wins/len(r) if r else None,
         "total_net_r":float(sum(r)) if r else None,"expectancy_r":avg(known["net_r"]),
         "gross_expectancy_r":avg(known["gross_r"]),"net_pf":pf(r),"gross_pf":pf(g),
         "possible_only_stops":int(df["possible_only_stop"].sum()),
         "unknown_paths":int(df["unknown_path"].sum())}
    for k in ("explicit_cost_r","slippage_quote_r","opening_spread_stop_pct","mae_known_r","mfe_known_r",
              "mae_possible_r","mfe_possible_r","duration_min_lower","duration_min_upper"):
        out[k]={"mean":avg(known[k]),"observations":int(known[k].notna().sum())}
    return out

def breakdown(df,*,years,pairs):
    """Entry-time attribution. Enumerate every declared year/pair, even zero trades."""
    pairs=tuple(pairs);years=tuple(years)
    if (not pairs or len(set(pairs))!=len(pairs) or not set(pairs)<=set(INSTRUMENTS) or
        not years or len(set(years))!=len(years) or not set(df["year"])<=set(years) or
        not set(df["pair"])<=set(pairs)):fail("BREAKDOWN_SCOPE")
    universe={"year":years,"month":tuple(f"{y}-{m:02d}" for y in years for m in range(1,13)),
              "pair":pairs,"direction":("LONG","SHORT"),"grade":("A","B","C","D"),
              "session":tuple(sorted(set(df["session"]))),"hour_utc":range(24),
              "exit_reason":tuple(sorted(set(df["exit_reason"])))}
    tables={}
    for field,keys in universe.items():
        groups={k:g for k,g in df.groupby(field,sort=False)}
        tables[field]={str(k):summarize(groups.get(k,df.iloc[:0])) for k in keys}
    return tables

def streak(df):
    # DH settlement ledger determines simultaneous recognition order.
    # Unknown breaks the known run; maximum is a lower bound.
    n=best=0
    for row in df.itertuples(index=False):
        if row.known and row.net_r<0:n+=1;best=max(best,n)
        else:n=0
    return {"longest_observed_losses":best,"unknown_breaks":int((df["known"]!=True).sum())}

def drawdown(points):
    """Chronological (timestamp, NAV or None) observations, not intrabar path."""
    peak=None;peak_at=None;start=None;crossed=False;previous=None;last=None
    max_dd=Decimal(0);episodes=[];missing=0;n=0;unknown_since_peak=False
    for t,x in points:
        if previous is not None and t<previous:fail("NAV_TIME_ORDER")
        previous=t;n+=1
        if x is None:
            missing+=1;unknown_since_peak=True
            if start is not None:crossed=True
            continue
        v=dec(x);last=t
        if peak is None:
            if v<=0:fail("NAV_INITIAL_NOT_POSITIVE")
            peak=v;peak_at=t;unknown_since_peak=False;continue
        if v>=peak:
            if start is not None:
                episodes.append({"peak_at":peak_at.isoformat(),"first_underwater_at":start.isoformat(),
                    "end_at":t.isoformat(),"seconds_from_peak":(t-peak_at).total_seconds(),
                    "recovered":True,"crosses_unknown":crossed})
            peak=v;peak_at=t;start=None;crossed=False;unknown_since_peak=False
        else:
            if start is None:start=t;crossed=unknown_since_peak
            max_dd=max(max_dd,(peak-v)/peak*100)
    if start is not None:
        episodes.append({"peak_at":peak_at.isoformat(),"first_underwater_at":start.isoformat(),
            "end_at":last.isoformat(),"seconds_from_peak":(last-peak_at).total_seconds(),
            "recovered":False,"crosses_unknown":crossed or last!=previous})
    recovered=[e["seconds_from_peak"] for e in episodes if e["recovered"] and not e["crosses_unknown"]]
    return {"max_observed_drawdown_pct":num(max_dd) if peak is not None else None,"observations":n,
            "unknown_observations":missing,"intrabar_path_known":False,
            "maximum_observed_recovery_seconds":max(recovered,default=None),
            "episodes":episodes,"complete_sampled_path":missing==0 and n>0}

def portfolio_report(records,*,expected_head,expected_count,years,pairs):
    """Read once, validate anchored chain & end counts. Private runner only.
    Does not infer the coverage or independence of a market sample from trades.
    """
    results=[];points=[];balance=[];funnel=Counter();limiters=Counter();flags=Counter()
    cash=None;cash_known=True;init=None;end=None;final=None;n=0;last_kind=None
    filled=set();closed=set();horizon=set();maxima={}
    def consume():
        nonlocal cash,cash_known,init,end,final,n,last_kind
        for rec in records:
            kind=rec["kind"];d=rec["data"];t=stamp(rec["event_time"]);n+=1
            if last_kind=="PORTFOLIO_END":fail("AFTER_TERMINAL")
            if n==1 and kind!="PORTFOLIO_INITIALIZED":fail("NO_INIT")
            if kind=="PORTFOLIO_INITIALIZED":
                if init is not None:fail("DUPLICATE_INIT")
                init=d;cash=dec(d["initial_capital"])
                points.append((t,cash));balance.append((t,cash))
            elif kind=="CANDIDATE_DECISION":
                funnel[d["reason"]]+=1
                if d["reason"]=="ENTRY_MODELED":
                    key=(d["pair"],d["setup_id"])
                    if key in filled:fail("DUPLICATE_FILL")
                    filled.add(key);limiters[d["limiter"]]+=1
            elif kind in ("ENTRY_COMMISSION","FINANCING","EXIT_CASH","KNOWN_EXIT_GROSS","KNOWN_EXIT_FEE","EXIT_CASH_UNKNOWN"):
                delta=d["cash_delta"]
                if delta is None:cash_known=False
                else:cash+=dec(delta)
                if cash!=dec(d["observed_cash_subtotal"]):fail("CASH_RECONCILIATION")
            elif kind in ("NAV","FINAL_SNAPSHOT"):
                s=d["snapshot"]
                if stamp(s["time"])!=t or dec(s["observed_cash_subtotal"])!=cash:fail("SNAPSHOT_RECONCILIATION")
                if s["balance"] is not None and (not cash_known or dec(s["balance"])!=cash):fail("BALANCE_RECONCILIATION")
                points.append((t,s["nav"]));balance.append((t,s["balance"]))
                if s["valuation_issue"]:flags[s["valuation_issue"]]+=1
                for field in ("reserved_slots","grade_a","grade_b","reserved_risk_pct","actual_initial_risk_pct",
                              "reserved_margin_home","margin_used"):
                    if s[field] is not None:maxima[field]=max(maxima.get(field,Decimal(0)),dec(s[field]))
                if s["margin_used"] is not None and s["nav"] is not None and dec(s["nav"])>0:
                    maxima["margin_used_pct_nav"]=max(maxima.get("margin_used_pct_nav",Decimal(0)),dec(s["margin_used"])/dec(s["nav"])*100)
                for currency,risk in s["gross_currency_risk_pct"].items():
                    field="gross_currency_risk_pct:"+currency
                    maxima[field]=max(maxima.get(field,Decimal(0)),dec(risk))
                if kind=="FINAL_SNAPSHOT":
                    if final is not None:fail("DUPLICATE_FINAL")
                    final=s
            elif kind=="TRADE_CLOSED_MODELED":
                key=tuple(d["key"]);r=d["result"]
                if key not in filled or key in closed or key!=(r["pair"],r["setup_id"]) or stamp(r["exit"]["recognized_at"])!=t:
                    fail("TRADE_LEDGER_RECONCILIATION")
                if d["reservation_retained"]!=r["keep_risk_reservation"]:fail("RESERVATION_RECONCILIATION")
                closed.add(key);results.append(r)
            elif kind=="OPEN_UNRESOLVED":
                key=tuple(d["key"])
                if key not in filled or key in closed or key in horizon:fail("HORIZON_RECONCILIATION")
                horizon.add(key)
            elif kind=="UNCERTAINTY":flags[d["reason"]]+=1
            elif kind=="PORTFOLIO_END":end=d
            last_kind=kind
            yield rec
    if verify(consume())!=expected_head or n!=expected_count:fail("LEDGER_ANCHOR")
    if init is None or end is None or final is None or last_kind!="PORTFOLIO_END" or end["unresolved"]!=len(horizon):
        fail("INCOMPLETE_PORTFOLIO")
    df=frame(results)
    unresolved_faults=len(filled-closed-horizon)
    if unresolved_faults>end["unknown_reservations"]:fail("MISSING_TRADE_OUTCOME")
    dd=drawdown(points)
    incomplete=bool(end["uncertainties"] or end["unknown_reservations"] or horizon or unresolved_faults or
                    dd["unknown_observations"] or (df["known"]!=True).any() or funnel["ENTRY_OUTCOME_UNKNOWN"])
    rep={"status":"INCOMPLETE_MODEL" if incomplete else "CLOSED_MODEL_DESCRIPTIVE_ONLY",
         "provenance":{"ledger_sha256":expected_head,"ledger_events":n,"profile":init["profile"],
         "home":init["home"],"cost_scenario":init["cost_scenario"],"limit_provenance":init["limit_provenance"]},
         "trade_counts":{"modeled_entries":len(filled),"closed":len(closed),"open_unresolved":len(horizon),
                         "unknown_reservations":end["unknown_reservations"],"missing_outcomes":unresolved_faults},
         "summary":summarize(df),"breakdown":breakdown(df,years=years,pairs=pairs),
         "streak":streak(df),"portfolio_drawdown":dd,"balance_drawdown":drawdown(balance),
         "initial_capital":num(init["initial_capital"]),"final_balance":optional(final["balance"]),
         "final_nav":optional(final["nav"]),"funnel_first_reason":dict(funnel),
         "sizing_limiters":dict(limiters),"uncertainty_flags":dict(flags),
         "max_observed_reservations_and_margin":{k:num(v) for k,v in maxima.items()},
         "coverage_verified":False,"acceptance_certified":False}
    return rep,df
