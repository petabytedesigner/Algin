"""G1: isolated, preregistered EMA weight ablation, development-only.

Do not change production Strategy or F. Re-evaluate scored directions through
the ORIGINAL Strategy with exactly one injected ScoringConfig weight changed.
The baseline trace must reproduce F byte for byte before any trade replay.
"""
from collections import Counter, defaultdict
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

import numpy as np

from risk.scoring_engine import ScoringConfig, ScoringEngine
from strategy.strategy import Strategy
from .baseline_engine.authorization import validate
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
from .signal_engine.engine import FastEngine, evaluate, select

ROOT = Path(__file__).resolve().parent
TRIAL = "G1_EMA_REDUNDANCY_2016_2021"
F_HASH = "63b073d9227f791aef7388e9a223ee89f4328dd0160107a69b5263317ba10ae3"
F_TRACE = "4ad1283c6d29ef1c8e2e42531fb2820eaf8d2b2660cc271e061ecbde49c705e4"
METRICS = ("trend_strength", "structure_quality", "retest_quality",
           "candle_quality", "ema_alignment", "atr_normalized", "pattern_quality")
SIGNAL_ONLY_KEYS = ("status","candidate_outcomes","unique_selected_setups",
                    "selected_candidates_including_duplicates","summary","streak",
                    "breakdown","volatility_regime","inference","trade_audit_sha256",
                    "raw_first_touch_cost_checks","coverage_verified",
                    "acceptance_certified","positive_strata")

def distribution(values, normalized=False):
    a=np.asarray(values,dtype=float)
    require(len(a)>0 and np.isfinite(a).all(),"G1_DISTRIBUTION_EMPTY_OR_INVALID")
    q=np.quantile(a,[.1,.5,.9])
    d={"n":len(a),"mean":float(a.mean()),"min":float(a.min()),"p10":float(q[0]),
       "median":float(q[1]),"p90":float(q[2]),"max":float(a.max())}
    if normalized:
        require((a>=0).all() and (a<=1).all(),"G1_METRIC_RANGE")
        d.update(at_one=int((a==1).sum()),at_zero=int((a==0).sum()),
                 le_0_1=int((a<=.1).sum()),ge_0_9=int((a>=.9).sum()))
    return d

def check_scored(original, variant):
    require(original.metrics is not None and original.metrics==variant.metrics and
            original.score is not None and variant.score is not None and
            original.grade is not None and variant.grade is not None,
            "G1_NON_SCORE_METRIC_DRIFT")
    # Independent formula; the six original measured weights are all one.
    m=original.metrics
    require(set(m)==set(METRICS)|{"in_reset_zone"} and m["in_reset_zone"] is False,
            "G1_METRIC_CONTRACT")
    expected=(sum(m[k] for k in METRICS if k not in ("ema_alignment","pattern_quality"))/5
              *100*m["pattern_quality"])
    require(math.isclose(variant.score,expected,rel_tol=0,abs_tol=1e-12),
            "G1_WEIGHT_ONLY_FORMULA")
    for d in (original,variant):
        require((d.signal is not None)==(d.grade in ("A","B")),"G1_GRADE_GATE")
    if original.signal is not None and variant.signal is not None:
        def non_score(s):
            return {k:v for k,v in s.items() if k not in ("score","grade")}
        require(non_score(original.signal)==non_score(variant.signal),"G1_SETUP_OR_SIGNAL_DRIFT")

class Audit:
    def __init__(self):
        self.baseline_hash=hashlib.sha256()
        self.rows=0
        self.original_grades=Counter()
        self.variant_grades=Counter()
        self.transitions=Counter()
        self.grouped=defaultdict(lambda:defaultdict(list))
        self.selected={"baseline":{},"variant":{}}
        self.unscored=0

    def record(self, baseline, variant):
        self.baseline_hash.update(canon(baseline)+b"\n")
        self.rows+=1
        require((baseline.instrument,baseline.candle_time,baseline.scan_reason,baseline.indicators)==
                (variant.instrument,variant.candle_time,variant.scan_reason,variant.indicators),
                "G1_BAR_DRIFT")
        for a,b in zip(baseline.directions,variant.directions,strict=True):
            require(a.direction==b.direction,"G1_DIRECTION_DRIFT")
            if a.score is None:
                require(a==b,"G1_UNSCORED_GATE_CHANGED")
                self.unscored+=1
                continue
            check_scored(a,b)
            self.original_grades[a.grade]+=1
            self.variant_grades[b.grade]+=1
            self.transitions[a.grade+"->"+b.grade]+=1
            for key in ("ALL",baseline.instrument):
                g=self.grouped[key]
                for metric in METRICS:g[metric].append(a.metrics[metric])
                g["original_score"].append(a.score)
                g["variant_score"].append(b.score)
                g["score_delta"].append(b.score-a.score)
        for name,trace in (("baseline",baseline),("variant",variant)):
            if trace.selected_direction is not None:
                d=next(x for x in trace.directions if x.direction==trace.selected_direction)
                identity=(trace.instrument,d.signal["setup_id"])
                self.selected[name].setdefault(identity,d.grade)

    def report(self):
        count=sum(self.original_grades.values())
        require(count==sum(self.variant_grades.values())==sum(self.transitions.values()) and
                self.unscored+count==2*self.rows,"G1_GRADE_RECONCILIATION")
        groups={}
        for name,g in sorted(self.grouped.items()):
            x,y=np.asarray(g["trend_strength"]),np.asarray(g["ema_alignment"])
            groups[name]={"metrics":{k:distribution(v,k in METRICS) for k,v in sorted(g.items())},
                          "trend_ema_alignment_pearson":float(np.corrcoef(x,y)[0,1])
                          if len(x)>1 and x.std()>0 and y.std()>0 else None}
        base,new=self.selected["baseline"],self.selected["variant"]
        common=base.keys()&new.keys()
        return {"bars":self.rows,"direction_records":2*self.rows,"scored_directions":count,
                "unscored_directions":self.unscored,"baseline_trace_sha256":self.baseline_hash.hexdigest(),
                "original_grades":dict(self.original_grades),"variant_grades":dict(self.variant_grades),
                "grade_transitions":dict(self.transitions),"metric_distributions":groups,
                "unique_selected":{name:dict(Counter(m.values())) for name,m in self.selected.items()},
                "common_setups":len(common),"new_only_setups":len(new.keys()-base.keys()),
                "baseline_only_setups":len(base.keys()-new.keys()),
                "common_setup_grade_transitions":dict(Counter(base[k]+"->"+new[k] for k in common))}

class AuditedFastEngine(FastEngine):
    def __init__(self,pair,candles,audit):
        super().__init__(pair,candles)
        self.audit=audit
        self.variant_strategy=Strategy(ScoringConfig(w_ema_alignment=0.0))
        original=vars(self.strategy.scoring.config)
        changed=vars(self.variant_strategy.scoring.config)
        require(original["w_ema_alignment"]==1.0 and changed["w_ema_alignment"]==0.0 and
                {k for k in original if original[k]!=changed[k]}=={"w_ema_alignment"},
                "G1_CONFIG_DRIFT")
        self.original_directions=[]

    def directional(self,window,ind,now,direction):
        original=super().directional(window,ind,now,direction)
        self.original_directions.append(original)
        if original.score is None:return original
        variant=evaluate(self.variant_strategy,self.pair,window,ind,now,direction)
        check_scored(original,variant)
        return variant

    def at(self,i):
        self.original_directions=[]
        variant=super().at(i)
        original=(replace(variant,directions=tuple(self.original_directions),
                          selected_direction=select(self.original_directions))
                  if self.original_directions else variant)
        self.audit.record(original,variant)
        return variant

def reference():
    raw=(ROOT/"evidence/F_BASELINE_AGGREGATE.json").read_bytes()
    require(raw.endswith(b"\n") and hashlib.sha256(raw[:-1]).hexdigest()==F_HASH,
            "G1_F_BASELINE_DIGEST")
    f=json.loads(raw)
    require(raw==canon(f)+b"\n" and f["data_source"]=="OANDA_NATIVE_MBA_M15" and
            f["preregistration"]["data_commit"]==DATA_COMMIT and
            f["validation_or_final_read"] is False and f["news_used"] is False,
            "G1_F_BASELINE_PROVENANCE")
    protocol=json.loads((ROOT/"G1_SCORE_PROTOCOL.json").read_text())
    auth=validate(json.loads((ROOT/"F_BASELINE_AUTHORIZATION.json").read_text()))
    require(protocol["trial_id"]==TRIAL and protocol["base_trial"]==auth["trial_id"] and
            protocol["base_aggregate_sha256"]==F_HASH and protocol["base_trace_sha256"]==F_TRACE and
            protocol["data_commit"]==DATA_COMMIT and protocol["scope"]==auth["scope"] and
            protocol["single_factor"]=={"name":"w_ema_alignment","baseline":1,"variant":0} and
            protocol["mode"]=="SIGNAL_ONLY_DEVELOPMENT" and protocol["cost_scenario"]==auth["cost_scenario"]=="BASE_MODEL" and
            protocol["execution_profile"]==auth["profile"] and protocol["statistics"]==auth["statistics"] and
            protocol["management"]==auth["management"] and protocol["publication"]==auth["publication"] and
            all(protocol[k] is False for k in ("news_used","validation_final_authorized",
                "portfolio_variant_authorized","operational_code_changes_authorized")),
            "G1_PROTOCOL_DRIFT")
    return f,protocol

def audit_public(payload):
    banned={"setup_id","entry_at","candle_time","recognized_at","event_time","bar_open",
            "entry_plan","native_open","plan","quantity","rollovers","ledger_records",
            "margin_rate","account_id","access_token","price","bid","ask","mid"}
    if isinstance(payload,dict):
        require(not set(payload)&banned,"G1_PUBLIC_PRIVATE_FIELD")
        for v in payload.values():audit_public(v)
    elif isinstance(payload,(list,tuple)):
        for x in payload:audit_public(x)

def run(temp):
    started=time.monotonic()
    f,protocol=reference()
    output=temp/"algin-g1-results"
    output.mkdir(mode=0o700)
    data,_=load_development(temp/"algin-g1-data")
    require(data.signatures==f["input_signatures"] and sha(data.signatures)==
            f["preregistration"]["input_signatures_sha256"],"G1_F_INPUT_SIGNATURE_DRIFT")
    environment={"python":platform.python_version(),"runner_os":os.environ.get("RUNNER_OS"),
                 "runner_arch":os.environ.get("RUNNER_ARCH"),
                 "packages":{k:version(k) for k in ("numpy","pandas","pyarrow","pytest","tzdata")},
                 "requirements_sha256":hashlib.sha256((ROOT/"data_pipeline/requirements.txt").read_bytes()).hexdigest()}
    pre={"trial_id":TRIAL,"protocol_sha256":sha(protocol),"code_sha":os.environ["GITHUB_SHA"],
         "workflow_run_id":os.environ["GITHUB_RUN_ID"],"run_attempt":os.environ["GITHUB_RUN_ATTEMPT"],
         "base_aggregate_sha256":F_HASH,"data_commit":DATA_COMMIT,
         "input_signatures_sha256":sha(data.signatures),"environment_sha256":sha(environment),
         "state":"REGISTERED_BEFORE_TRACE_OR_PERFORMANCE"}
    private_write(output/"registered.json",pre)
    print("G1_REGISTERED "+json.dumps(pre,sort_keys=True),flush=True)
    audit=Audit()
    router=Router(data)
    # Reuse unmodified integration router. Replace only each research engine
    # before any observation. Release redundant engine memory before rebuild.
    router.engines.clear()
    for pair,s in sorted(data.series.items()):
        if s.rows:
            router.engines[pair]=AuditedFastEngine(pair,[mid(r) for r in s.warmup+s.rows],audit)
    t=data.start
    while t<data.end:
        router.observe(t,{} if t==data.start else data.at(t-BAR))
        t+=BAR
    sig=router.finish()
    router.engines.clear()
    measured=audit.report()
    original=f["models"]["R0_PORTFOLIO"]["signal_funnel"]
    base=f["models"]["SIGNAL_ONLY"]
    require(measured["baseline_trace_sha256"]==original["trace_sha256"]==F_TRACE and
            measured["bars"]==f["native_rows"] and
            sum(measured["unique_selected"]["baseline"].values())==base["unique_selected_setups"] and
            sum(measured["unique_selected"]["variant"].values())==sig["funnel"]["unique_selected_setups"],
            "G1_BASELINE_NOT_REPRODUCED")
    print("G1_EXACT_F_TRACE_AND_INPUT_SIGNATURES_REPRODUCED",flush=True)
    print("G1_SCORED_BASE_AND_VARIANT "+json.dumps({"baseline":measured["original_grades"],
          "variant":measured["variant_grades"],"unique_selected":measured["unique_selected"]},sort_keys=True),flush=True)
    variant=run_signal_only(data,output,router,Profile.frozen(protocol["execution_profile"]),
                            Costs.proposed(protocol["cost_scenario"]),"USD",protocol["statistics"])
    require(variant["unique_selected_setups"]==sig["funnel"]["unique_selected_setups"] and
            variant["raw_first_touch_cost_checks"]==variant["summary"]["closed"],"G1_TRADE_RECONCILIATION")
    variant={k:variant[k] for k in SIGNAL_ONLY_KEYS}
    ref={k:base[k] for k in SIGNAL_ONLY_KEYS}
    payload={"schema_version":1,"status":"G1_COMPLETED_DESCRIPTIVE_NOT_ACCEPTANCE",
             "preregistration":pre,"protocol":protocol,"environment":environment,
             "native_rows":measured["bars"],"score_audit":measured,"variant_signal_funnel":sig,
             "baseline_signal_only":ref,"variant_signal_only":variant,
             "comparison_classification":"INSUFFICIENT_EVIDENCE_FOR_ADOPTION",
             "raw_first_touch_cost_checks":variant["raw_first_touch_cost_checks"],
             "historical_trials_total_in_new_backtest":2,"historical_trials_this_run":1,
             "validation_or_final_read":False,"broker_calls":False,"news_used":False,
             "portfolio_variant_run":False,"historical_costs_verified":False,
             "coverage_and_independence_certified":False,"live_orders_authorized":False,
             "run_telemetry":{"elapsed_seconds":round(time.monotonic()-started,3),
                             "peak_rss_mib":round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,2)}}
    audit_public(payload)
    private_write(output/"public_aggregate.json",payload)
    print("G1_COMPLETE "+json.dumps({"evidence_sha256":sha(payload),
          "base_expectancy":ref["summary"]["expectancy_r"],
          "variant_expectancy":variant["summary"]["expectancy_r"],
          "variant_closed":variant["summary"]["closed"]},sort_keys=True),flush=True)

def main():
    try:
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="petabytedesigner/Algin" and
                os.environ.get("GITHUB_REF")==BRANCH and os.environ.get("GITHUB_RUN_ATTEMPT")=="1",
                "G1_ACTIONS_OR_BLIND_RETRY_FORBIDDEN")
        require(not any(os.environ.get(k) for k in ("OANDA_API_TOKEN","OANDA_ACCOUNT_ID","OANDA","DATA_REPO_TOKEN","GH_TOKEN")),
                "G1_CREDENTIAL_ENV")
        os.umask(0o077)
        run(Path(os.environ["RUNNER_TEMP"]).resolve())
        return 0
    except Exception as e:
        print("G1_BLOCKED "+safe_code(e),flush=True)
        return 3

if __name__=="__main__":
    sys.exit(main())
