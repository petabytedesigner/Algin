"""H1 composite-gate audit + H2 single semantic retest depth change.

Original production code and F are not modified. Baseline source scan is
preserved and independently reconciled against F's full trace SHA256.
"""
from collections import Counter
from copy import copy
from dataclasses import replace
from pathlib import Path
import hashlib
import json
import math
import os
import platform
import resource
import sys
import time
from importlib.metadata import version
from typing import Dict, Any

from strategy.strategy import Strategy
from strategy.breakout_retest import BreakoutRetest, BreakRetest
from strategy.retest_engine import RetestEngine, RetestResult
from .baseline_engine.inputs import load_development
from .baseline_engine.main import safe_code, private_write
from .baseline_engine.replay import run_signal_only
from .data_pipeline.bulk import BRANCH
from .data_pipeline.diagnose_pilot import require
from .data_pipeline.full_audit import DATA_COMMIT
from .execution_engine.models import BAR, Costs
from .integration_engine.inputs import mid
from .integration_engine.replay import sha
from .integration_engine.signals import Router
from .portfolio_engine.ledger import canon
from .portfolio_engine.rules import Profile
from .signal_engine.engine import FastEngine, evaluate, select, rejected, WINDOW
from .g1_score_audit import ROOT, F_HASH, F_TRACE, reference, audit_public

TRIAL="H2_RETEST_DEPTH_60_2016_2021"
DEPTH=.60
BASE_DEPTH=.30
CHEAP={"INVALID_INDICATORS","TREND_OR_RESET","CANDLE_DIRECTION"}

class DepthRetestEngine(RetestEngine):
    # Exact copy of original downstream gate except depth threshold and its explanatory text.
    def __init__(self, depth):
        self.max_retest_depth=depth

    def check_retest(
        self,
        candle: Dict[str, Any],
        zone_low: float,
        zone_high: float,
        direction: str,
    ) -> RetestResult:
        """Kthen RetestResult duke analizuar kandilin e retestit dhe zonën.

        - candle: një qiri i vetëm (dict) me open/high/low/close
        - zone_low / zone_high: kufijtë e zonës së retestit
        - direction: 'LONG' ose 'SHORT'
        """
        high = candle["high"]
        low = candle["low"]
        close = candle["close"]
        open_ = candle["open"]

        # -------------------------------
        # 1) A prek qiriu zonën?
        # -------------------------------
        if high < zone_low or low > zone_high:
            return RetestResult(
                is_valid=False,
                reason="Nuk preku zonën fare.",
                quality=0.0,
                retest_price=None,
            )

        # -------------------------------
        # 2) Llogarisim retest depth
        # -------------------------------
        if direction == "LONG":
            # Qiri bie në zonë → retest nga lart
            depth = zone_high - low
            full = zone_high - zone_low
        else:
            # SHORT → retest nga poshtë
            depth = high - zone_low
            full = zone_high - zone_low

        if full <= 0:
            return RetestResult(False, "Zonë invalide.", 0.0, None)

        depth_pct = depth / full

        if depth_pct > self.max_retest_depth:
            return RetestResult(
                is_valid=False,
                reason=f"Retest thellë mbi {self.max_retest_depth:.0%} zonës.",
                quality=0.0,
                retest_price=None,
            )

        # -------------------------------
        # 3) Analiza wick manipulimi
        # -------------------------------
        wick_up = high - max(open_, close)
        wick_down = min(open_, close) - low

        avg_body = abs(close - open_) or 1e-6

        # Wick shumë i gjatë → manipulim
        if wick_up > avg_body * 3 or wick_down > avg_body * 3:
            return RetestResult(
                False,
                "Wick manipulues (më i madh se 3× trupi).",
                0.0,
                None,
            )

        # -------------------------------
        # 4) Body direction & placement
        # -------------------------------
        if direction == "LONG":
            if close < zone_high:
                return RetestResult(
                    False,
                    "Close nën zonë (s'do hyjmë LONG).",
                    0.0,
                    None,
                )
        else:
            if close > zone_low:
                return RetestResult(
                    False,
                    "Close mbi zonë (s'do hyjmë SHORT).",
                    0.0,
                    None,
                )

        # -------------------------------
        # 5) Cilësia e retestit (0–1)
        # -------------------------------
        quality = 1.0 - depth_pct
        # retest i cekët = më i pastër → quality e lartë

        return RetestResult(
            is_valid=True,
            reason="Retest i vlefshëm dhe i pastër.",
            quality=quality,
            retest_price=close,
        )


def qualifier_reason(c,d,zlo,zhi,depth_limit):
    # Independent, ordered decomposition of _qualifying_retest.
    o,h,l,x=c["open"],c["high"],c["low"],c["close"]
    if (d=="LONG" and x<=o) or (d=="SHORT" and x>=o):return "DIRECTION"
    if d=="LONG":
        touched=l<=zhi and h>=zlo; depth=zhi-l; closed=x>zhi
        adverse=min(o,x)-l
    else:
        touched=h>=zlo and l<=zhi; depth=h-zlo; closed=x<zlo
        adverse=h-max(o,x)
    if not touched or depth<0:return "NO_TOUCH"
    if not closed:return "CLOSE_NOT_BEYOND_ZONE"
    if depth/(zhi-zlo)>depth_limit:return "DEPTH"
    body=abs(x-o)
    if body<=0:return "BODY"
    if adverse>3*body:return "ADVERSE_WICK"
    return "QUALIFYING"

def explain_breakout(engine,window,d,atr,counts,expected):
    # Count attempted k, NOT unique setups. Stop the search exactly at
    # the first successful candidate as source confirm() does.
    last=len(window)-1;final=window[last]
    width=atr*engine.zone_atr;buffer=atr*engine.break_buffer_atr
    found=None
    for k in range(last-1,max(1,last-engine.expiry_bars-1),-1):
        if k<5:break
        counts["attempts"]+=1
        pivots=engine._pivots(window[:k],d)
        if not pivots:
            counts["NO_PIVOT"]+=1;continue
        j,level=pivots[-1];p=window[k-1]["close"];x=window[k]["close"]
        if ((d=="LONG" and (not p<=level or not x>level+buffer)) or
            (d=="SHORT" and (not p>=level or not x<level-buffer))):
            counts["NO_CLOSING_CROSS"]+=1;continue
        zlo,zhi=level-width,level+width
        if zlo<=0:
            counts["INVALID_ZONE"]+=1;continue
        middle=window[k+1:last]
        if (d=="LONG" and any(c["close"]<zlo for c in middle)) or (
            d=="SHORT" and any(c["close"]>zhi for c in middle)):
            counts["INVALIDATED"]+=1;continue
        reason=qualifier_reason(final,d,zlo,zhi,engine.max_retest_depth)
        q=engine._qualifying_retest(final,d,zlo,zhi)
        require((reason=="QUALIFYING")== (q is not None),"H1_QUALIFIER_MISMATCH")
        if q is None:
            counts["FINAL_"+reason]+=1
            continue
        if any(engine._qualifying_retest(c,d,zlo,zhi) is not None for c in middle):
            counts["EARLIER_QUALIFYING"]+=1;continue
        counts["CONFIRMED"]+=1
        found=BreakRetest(d,k,j,level,zlo,zhi,q)
        break
    require(found==expected,"H1_BREAKOUT_EXPLANATION_MISMATCH")

class Audit:
    def __init__(self):
        self.baseline_hash=hashlib.sha256()
        self.rows=0
        self.trend_first=Counter()
        self.trend_flags=Counter()
        self.attempts=Counter()
        self.confirm_calls=0
        self.confirmed=0
        self.baseline_reasons=Counter()
        self.variant_reasons=Counter()
        self.grade_transitions=Counter()
        self.selected={"baseline":{},"variant":{}}
    def record(self,a,b):
        self.baseline_hash.update(canon(a)+b"\n")
        self.rows+=1
        require((a.instrument,a.candle_time,a.scan_reason,a.indicators)==
                (b.instrument,b.candle_time,b.scan_reason,b.indicators),"H2_BAR_DRIFT")
        for x,y in zip(a.directions,b.directions,strict=True):
            require(x.direction==y.direction,"H2_DIRECTION_DRIFT")
            self.baseline_reasons[x.reason_code]+=1
            self.variant_reasons[y.reason_code]+=1
            self.grade_transitions[(x.grade or "UNSCORED")+"->"+(y.grade or "UNSCORED")]+=1
            if x.reason_code in CHEAP or a.scan_reason:
                require(x==y,"H2_CHEAP_GATE_DRIFT")
        for name,trace in (("baseline",a),("variant",b)):
            if trace.selected_direction is not None:
                x=next(v for v in trace.directions if v.direction==trace.selected_direction)
                self.selected[name].setdefault((trace.instrument,x.signal["setup_id"]),x.grade)
    def report(self):
        require(sum(self.baseline_reasons.values())==sum(self.variant_reasons.values())==
                sum(self.grade_transitions.values())==2*self.rows,"H1_DIRECTION_RECONCILIATION")
        require(sum(self.trend_first.values())==self.baseline_reasons["TREND_OR_RESET"]==
                self.trend_flags["total"],"H1_TREND_RECONCILIATION")
        require(sum(v for k,v in self.attempts.items() if k!="attempts")==self.attempts["attempts"] and
                self.attempts["CONFIRMED"]==self.confirmed and
                self.confirm_calls-self.confirmed==self.baseline_reasons["BREAKOUT_RETEST_MISSING"],
                "H1_BREAKOUT_RECONCILIATION")
        a,b=self.selected["baseline"],self.selected["variant"]
        return {"bars":self.rows,"direction_records":2*self.rows,
                "baseline_trace_sha256":self.baseline_hash.hexdigest(),
                "trend_first_reasons":dict(self.trend_first),"trend_overlapping_flags":dict(self.trend_flags),
                "breakout_search_calls":self.confirm_calls,"breakout_confirmed":self.confirmed,
                "breakout_attempt_first_reasons":dict(self.attempts),
                "baseline_direction_reasons":dict(self.baseline_reasons),
                "variant_direction_reasons":dict(self.variant_reasons),
                "grade_transitions":dict(self.grade_transitions),
                "unique_selected":{k:dict(Counter(v.values())) for k,v in self.selected.items()},
                "common_setups":len(a.keys()&b.keys()),"new_only_setups":len(b.keys()-a.keys()),
                "baseline_only_setups":len(a.keys()-b.keys())}

class DepthAuditEngine(FastEngine):
    def __init__(self,pair,candles,audit):
        super().__init__(pair,candles)
        self.audit=audit
        self.variant_breakout=copy(self.breakout)
        require(self.breakout.max_retest_depth==BASE_DEPTH,"H2_BASE_DEPTH_DRIFT")
        self.variant_breakout.max_retest_depth=DEPTH
        self.variant_strategy=Strategy()
        self.variant_strategy.breakout_retest=BreakoutRetest(max_retest_depth=DEPTH)
        self.variant_strategy.retest_engine=DepthRetestEngine(DEPTH)
        self.original_directions=[]
    def directional(self,window,ind,now,d):
        original=super().directional(window,ind,now,d)
        self.original_directions.append(original)
        if original.reason_code=="TREND_OR_RESET":
            t=self.strategy.trend_engine.evaluate(window[-1]["close"],*ind)
            wrong=t.direction!=("UP" if d=="LONG" else "DOWN")
            x=self.audit.trend_flags;x["total"]+=1
            x["wrong_direction"]+=int(wrong)
            x["overextended"]+=int(t.is_overextended)
            x["reset_zone"]+=int(t.in_reset_zone)
            x["wrong_and_overextended"]+=int(wrong and t.is_overextended)
            self.audit.trend_first["WRONG_DIRECTION" if wrong else
                "OVEREXTENDED" if t.is_overextended else "RESET_ZONE"]+=1
        if original.reason_code in CHEAP:return original
        candidate=self.breakout.confirm(window,d,ind[2])
        self.audit.confirm_calls+=1;self.audit.confirmed+=int(candidate is not None)
        explain_breakout(self.breakout,window,d,ind[2],self.audit.attempts,candidate)
        self.variant_breakout.set_window(self.breakout.start,self.breakout.end)
        new=self.variant_breakout.confirm(window,d,ind[2])
        if new is None:return rejected(d,"BREAKOUT_RETEST_MISSING")
        # Source parity remains authoritative on every eligible candidate.
        variant=evaluate(self.variant_strategy,self.pair,window,ind,now,d)
        require(variant.reason_code!="BREAKOUT_RETEST_MISSING","H2_FAST_SOURCE_MISMATCH")
        return variant
    def at(self,i):
        self.original_directions=[]
        variant=super().at(i)
        original=replace(variant,directions=tuple(self.original_directions),
            selected_direction=select(self.original_directions)) if self.original_directions else variant
        self.audit.record(original,variant)
        return variant

def protocol_check():
    f,_=reference();p=json.loads((ROOT/"H_RETEST_PROTOCOL.json").read_text())
    auth=f["preregistration"]["authorization"]
    require(p["status"]=="PREREGISTERED_DEVELOPMENT_ONLY" and p["trial_id"]==TRIAL and
            p["base_trial"]==auth["trial_id"] and p["base_commit"]=="534ebb1b9443484d7421a10297b031bdf2d8f1fc" and
            p["base_aggregate_sha256"]==F_HASH and p["base_trace_sha256"]==F_TRACE and
            p["data_commit"]==DATA_COMMIT and p["scope"]==auth["scope"] and
            p["cost_scenario"]==auth["cost_scenario"]=="BASE_MODEL" and
            p["execution_profile"]==auth["profile"]=="R0_REFERENCE" and
            p["mode"]=="SIGNAL_ONLY_DEVELOPMENT" and p["management"]==auth["management"] and
            p["statistics"]==auth["statistics"] and p["publication"]==auth["publication"] and
            p["single_factor"]["baseline"]==BASE_DEPTH and p["single_factor"]["variant"]==DEPTH and
            p["single_factor"]["gates"]==["BreakoutRetest","RetestEngine"] and
            all(p[k] is False for k in ("g_variants_adopted","news_used","validation_final_authorized",
                "portfolio_variant_authorized","operational_code_changes_authorized")),"H_PROTOCOL_DRIFT")
    return f,p

def run(temp):
    start=time.monotonic();f,p=protocol_check();out=temp/"algin-h-results"
    out.mkdir(mode=0o700)
    data,_=load_development(temp/"algin-h-data")
    require(data.signatures==f["input_signatures"] and sha(data.signatures)==
            f["preregistration"]["input_signatures_sha256"],"H_DATA_DRIFT")
    environment={"python":platform.python_version(),"runner_os":os.environ.get("RUNNER_OS"),
        "runner_arch":os.environ.get("RUNNER_ARCH"),
        "packages":{k:version(k) for k in ("numpy","pandas","pyarrow","pytest","tzdata")},
        "requirements_sha256":hashlib.sha256((ROOT/"data_pipeline/requirements.txt").read_bytes()).hexdigest()}
    pre={"trial_id":TRIAL,"protocol_sha256":sha(p),"code_sha":os.environ["GITHUB_SHA"],
        "workflow_run_id":os.environ["GITHUB_RUN_ID"],"run_attempt":os.environ["GITHUB_RUN_ATTEMPT"],
        "data_commit":DATA_COMMIT,"input_signatures_sha256":sha(data.signatures),
        "environment_sha256":sha(environment),"base_aggregate_sha256":F_HASH,
        "state":"REGISTERED_BEFORE_TRACE_OR_PERFORMANCE"}
    private_write(out/"registered.json",pre)
    print("H_REGISTERED "+json.dumps(pre,sort_keys=True),flush=True)
    a=Audit();router=Router(data);router.engines.clear()
    for pair,s in sorted(data.series.items()):
        if s.rows:router.engines[pair]=DepthAuditEngine(pair,[mid(r) for r in s.warmup+s.rows],a)
    t=data.start;year=t.year
    while t<data.end:
        router.observe(t,{} if t==data.start else data.at(t-BAR));t+=BAR
        if t.year!=year:
            print("H_SCAN_YEAR_COMPLETE "+str(year),flush=True);year=t.year
    sig=router.finish();router.engines.clear()
    diag=a.report();base=f["models"]["SIGNAL_ONLY"]
    require(diag["baseline_trace_sha256"]==f["models"]["R0_PORTFOLIO"]["signal_funnel"]["trace_sha256"]==F_TRACE and
            diag["bars"]==f["native_rows"] and
            sum(diag["unique_selected"]["baseline"].values())==base["unique_selected_setups"] and
            sum(diag["unique_selected"]["variant"].values())==sig["funnel"]["unique_selected_setups"],
            "H_BASELINE_TRACE_OR_COUNT_DRIFT")
    print("H_EXACT_BASELINE_TRACE_REPRODUCED",flush=True)
    variant=run_signal_only(data,out,router,Profile.frozen(p["execution_profile"]),
                            Costs.proposed(p["cost_scenario"]),"USD",p["statistics"])
    require(variant["unique_selected_setups"]==sig["funnel"]["unique_selected_setups"] and
            variant["raw_first_touch_cost_checks"]==variant["summary"]["closed"],"H2_TRADE_RECONCILIATION")
    payload={"schema_version":1,"status":"H1_H2_COMPLETED_DESCRIPTIVE_NOT_ACCEPTANCE",
        "protocol":p,"preregistration":pre,"environment":environment,"native_rows":diag["bars"],
        "baseline_trace_reproduced":True,"gate_diagnostic":diag,"variant_signal_funnel":sig,
        "baseline_signal_only":base,"variant_signal_only":variant,
        "historical_trials_total_in_new_backtest":6,"historical_trials_this_run":1,
        "baseline_reproduction_not_new_trial":True,"strategy_variant_adopted":False,
        "validation_or_final_read":False,"broker_calls":False,"news_used":False,
        "portfolio_variant_run":False,"historical_costs_verified":False,
        "coverage_and_independence_certified":False,"live_orders_authorized":False,
        "run_telemetry":{"elapsed_seconds":round(time.monotonic()-start,3),
                         "peak_rss_mib":round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,2)}}
    audit_public(payload);private_write(out/"public_aggregate.json",payload)
    print("H_COMPLETE "+json.dumps({"evidence_sha256":sha(payload),"closed":variant["summary"]["closed"],
             "known":variant["summary"]["known"],"expectancy_r":variant["summary"]["expectancy_r"],
             "pf":variant["summary"]["net_pf"]},sort_keys=True),flush=True)

def main():
    try:
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="petabytedesigner/Algin" and
            os.environ.get("GITHUB_REF")==BRANCH and os.environ.get("GITHUB_RUN_ATTEMPT")=="1","H_ACTIONS_ONLY")
        require(not any(os.environ.get(k) for k in ("OANDA_API_TOKEN","OANDA_ACCOUNT_ID","OANDA","DATA_REPO_TOKEN","GH_TOKEN")),
                "H_CREDENTIAL_ENV")
        os.umask(0o077);run(Path(os.environ["RUNNER_TEMP"]).resolve());return 0
    except Exception as e:
        print("H_BLOCKED "+safe_code(e),flush=True);return 3

if __name__=="__main__":
    sys.exit(main())
