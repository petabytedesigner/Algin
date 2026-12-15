"""Frozen ALGIN portfolio admission rules and explicitly hypothetical margin inputs."""
from __future__ import annotations
from dataclasses import dataclass
from decimal import ROUND_DOWN
from pathlib import Path
from collections import Counter,defaultdict
import json,hashlib
from ..execution_engine.models import D,positive,spec,Intent,EntryPolicy,grid
from ..data_pipeline.fx_conversion import number,ZERO,ONE
from ..data_pipeline.oanda_mba import INSTRUMENTS,IngestError

META_COMMIT="f1281356202adc4f91b31b8bf8bf1ac1595732be"
META_SHA256="3871330912f60cd0e56bd1365d5e198faa10ae1f415b634b2072fc93f0e9b948"
PRICE_COMMIT="ca330eca1a75fdf4a1ce456cdd197adcfae664f2"
STREAKS=("LOCK","OFF_DIAGNOSTIC","HALF_AFTER_3_UNTIL_WIN")
STATUSES=("PENDING","OPEN","OUTCOME_UNKNOWN")

@dataclass(frozen=True)
class Profile:
    name:str
    grade_a:D
    grade_b:D
    total:D
    instrument:D
    currency:D
    max_active:int
    max_a:int
    max_b:int
    b_by_a:tuple|None
    daily:D
    drawdown:D
    margin_fraction:D
    cooldown_minutes:int
    streak_limit:int
    streak_mode:str
    drawdown_style:str
    day_boundary:str
    entry:EntryPolicy
    def grade_risk(self,grade,streak):
        if grade not in ("A","B"):
            raise IngestError("PORTFOLIO_GRADE_INVALID")
        base=self.grade_a if grade=="A" else self.grade_b
        return base/2 if self.streak_mode=="HALF_AFTER_3_UNTIL_WIN" and streak>=self.streak_limit else base
    @classmethod
    def frozen(cls,name,*,streak_mode=None,drawdown_style=None,day_boundary="UTC_MIDNIGHT"):
        source=Path(__file__).resolve().parents[1]/"profiles.json"
        data=json.loads(source.read_text(),parse_float=D)
        if name not in ("R0_REFERENCE","R1_RESEARCH"):
            raise IngestError("PORTFOLIO_PROFILE_UNKNOWN")
        p=data["profiles"][name];s=data["strategy"]
        if name=="R0_REFERENCE":
            if streak_mode not in (None,"LOCK") or drawdown_style not in (None,"REFERENCE_THRESHOLD") or day_boundary!="UTC_MIDNIGHT":
                raise IngestError("PORTFOLIO_R0_OVERRIDE_FORBIDDEN")
            streak_mode="LOCK";drawdown_style="REFERENCE_THRESHOLD"
            streak_limit=p["max_consecutive_losses"];mix=None
        else:
            # R1 recovery/drawdown choices remain separate experiments, not
            # silently frozen to one setting or approved for real replay.
            if streak_mode not in STREAKS or drawdown_style not in ("REFERENCE_THRESHOLD","HARD_REVIEW"):
                raise IngestError("PORTFOLIO_R1_EXPLICIT_LOCK_SCENARIO_REQUIRED")
            streak_limit=p["max_consecutive_losses_reference"]
            mix=tuple(p["max_b_by_a"][str(i)] for i in range(p["max_grade_a"]+1))
        if day_boundary not in ("UTC_MIDNIGHT","NY_1700_EXPERIMENT"):
            raise IngestError("PORTFOLIO_DAY_BOUNDARY_UNKNOWN")
        if not p["duplicate_instrument_block"] or p["news_filter"] or p["avf"]!="OFF":
            raise IngestError("PORTFOLIO_PROFILE_CONTRACT_CHANGED")
        entry=EntryPolicy(s["atr_stop_multiple"],s["minimum_stop_pips"],s["reward_risk_ratio"],
            p["max_spread_pips"],p["entry_price_bound_pips"],p["signal_max_age_minutes"],p["sessions_enabled"])
        cfg=cls(name,positive(p["risk_grade_a_pct"]),positive(p["risk_grade_b_pct"]),
            positive(p["max_total_risk_pct"]),positive(p["max_instrument_risk_pct"]),
            positive(p["max_currency_risk_pct"]),p["max_active_trades"],p["max_grade_a"],p["max_grade_b"],mix,
            positive(p["max_daily_realized_loss_pct"]),positive(p["max_drawdown_pct"]),
            positive(p["max_margin_fraction"]),p["cooldown_minutes"],streak_limit,streak_mode,drawdown_style,day_boundary,entry)
        if not ZERO<cfg.grade_b<=cfg.grade_a<=cfg.instrument<=cfg.total or not ZERO<cfg.margin_fraction<=ONE:
            raise IngestError("PORTFOLIO_PROFILE_INCOHERENT")
        if any(type(x) is not int or x<=0 for x in (cfg.max_active,cfg.max_a,cfg.max_b,cfg.streak_limit)):
            raise IngestError("PORTFOLIO_PROFILE_COUNTS")
        if type(cfg.cooldown_minutes) is not int or cfg.cooldown_minutes<0:
            raise IngestError("PORTFOLIO_PROFILE_COOLDOWN")
        return cfg

@dataclass(frozen=True)
class Limits:
    pair:str
    margin_rate:D
    unit_step:D
    min_units:D
    max_order_units:D
    max_position_units:D
    provenance:str
    def __post_init__(self):
        spec(self.pair)
        for k in ("margin_rate","unit_step","min_units","max_order_units"):
            object.__setattr__(self,k,positive(getattr(self,k)))
        object.__setattr__(self,"max_position_units",number(self.max_position_units))
        if (self.margin_rate>ONE or self.max_position_units<ZERO or self.min_units>self.max_order_units
            or (self.max_position_units and self.max_position_units<self.min_units)
            or any(getattr(self,k)%self.unit_step for k in ("min_units","max_order_units","max_position_units"))
            or self.provenance not in ("SYNTHETIC_TEST","CURRENT_OANDA_SNAPSHOT_HYPOTHETICAL")):
            raise IngestError("PORTFOLIO_INVALID_LIMITS")
    @classmethod
    def synthetic(cls,pair,rate="0.05",step="1",minimum="1",max_order="100000000",max_position="0"):
        return cls(pair,rate,step,minimum,max_order,max_position,"SYNTHETIC_TEST")

def current_limits(path):
    """Private receipt only; current terms applied retrospectively is hypothetical."""
    raw=Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=META_SHA256:
        raise IngestError("PORTFOLIO_METADATA_HASH_MISMATCH")
    obj=json.loads(raw)
    if (obj.get("schema_version")!=1 or obj.get("data_price_commit")!=PRICE_COMMIT
        or obj.get("source")!="OANDA_PRACTICE_V20_ACCOUNT_INSTRUMENTS_GET"
        or any(obj.get(k) is not False for k in ("historical_metadata_verified","historical_commission_verified",
            "historical_financing_verified","account_home_currency_read","account_balance_read","broker_writes","news_used"))):
        raise IngestError("PORTFOLIO_METADATA_PROVENANCE")
    inputs=obj["instruments"];out={}
    for i in inputs:
        pair=i["instrument"];s=spec(pair)
        if (i["type"]!="CURRENCY" or pair in out or number(i["pip_size"])!=s.pip
            or number(i["price_step"])!=s.tick or i["base_currency"]!=pair.split("_")[0]
            or i["quote_currency"]!=pair.split("_")[1]):
            raise IngestError("PORTFOLIO_METADATA_STRUCTURE")
        out[pair]=Limits(pair,i["margin_rate"],i["unit_step"],i["minimum_trade_size"],i["maximum_order_units"],
                         i["maximum_position_size"],"CURRENT_OANDA_SNAPSHOT_HYPOTHETICAL")
    if set(out)!=set(INSTRUMENTS):
        raise IngestError("PORTFOLIO_METADATA_SCOPE")
    return out

@dataclass(frozen=True)
class Candidate:
    intent:Intent
    score:D
    def __post_init__(self):
        if not isinstance(self.intent,Intent):
            raise IngestError("PORTFOLIO_CANDIDATE_INTENT")
        object.__setattr__(self,"score",number(self.score))
        if not (D(80)<=self.score<=100 if self.intent.grade=="A" else D(60)<=self.score<D(80)):
            raise IngestError("PORTFOLIO_CANDIDATE_GRADE_SCORE")
    @classmethod
    def from_trace(cls,trace):
        i=Intent.from_trace(trace)
        d=next(x for x in trace.directions if x.direction==i.direction)
        return cls(i,D(str(d.score)))
    @property
    def key(self):
        i=self.intent
        return (0 if i.grade=="A" else 1,-self.score,i.pair,i.direction,i.setup_id)

@dataclass(frozen=True)
class Reservation:
    intent:Intent
    risk_pct:D
    planned_risk_home:D
    margin_home:D
    quantity:D
    status:str="PENDING"
    def __post_init__(self):
        if not isinstance(self.intent,Intent) or self.status not in STATUSES:
            raise IngestError("PORTFOLIO_RESERVATION_STATUS")
        for k in ("risk_pct","planned_risk_home","margin_home","quantity"):
            object.__setattr__(self,k,positive(getattr(self,k)))
    @property
    def key(self):
        return self.intent.pair,self.intent.setup_id

class Book:
    def __init__(self):
        self.items={}
    def counts(self):
        return Counter(r.intent.grade for r in self.items.values())
    def exposures(self):
        gross=defaultdict(lambda:ZERO);net=defaultdict(lambda:ZERO)
        for r in self.items.values():
            base,quote=r.intent.pair.split("_");sign=ONE if r.intent.direction=="LONG" else -ONE
            gross[base]+=r.risk_pct;gross[quote]+=r.risk_pct
            net[base]+=sign*r.risk_pct;net[quote]-=sign*r.risk_pct
        return dict(gross),dict(net)
    def cap_reason(self,p,i,pct):
        # Same source-style nominal reserved percentage even when actual
        # quantity is smaller due to margin/caps. No netting for gates.
        vals=list(self.items.values());n=self.counts()
        if len(vals)>=p.max_active:return "MAX_ACTIVE_TRADES"
        if any(r.intent.pair==i.pair for r in vals):return "DUPLICATE_INSTRUMENT"
        if n[i.grade]>=(p.max_a if i.grade=="A" else p.max_b):return "MAX_GRADE_"+i.grade
        a=n["A"]+(i.grade=="A");b=n["B"]+(i.grade=="B")
        if p.b_by_a is not None and b>p.b_by_a[a]:return "GRADE_A_B_COMBINATION"
        if sum((r.risk_pct for r in vals),ZERO)+pct>p.total:return "MAX_TOTAL_RISK"
        if sum((r.risk_pct for r in vals if r.intent.pair==i.pair),ZERO)+pct>p.instrument:return "MAX_INSTRUMENT_RISK"
        gross,_=self.exposures()
        if any(gross.get(c,ZERO)+pct>p.currency for c in i.pair.split("_")):return "MAX_CURRENCY_RISK"
        return None
    def reserve(self,r):
        if r.key in self.items or r.status!="PENDING":
            raise IngestError("PORTFOLIO_RESERVATION_DUPLICATE")
        self.items[r.key]=r
    def transition(self,key,state):
        from dataclasses import replace
        old=self.items.get(key)
        if old is None or state not in ("OPEN","OUTCOME_UNKNOWN") or (old.status,state) not in (
            ("PENDING","OPEN"),("PENDING","OUTCOME_UNKNOWN"),("OPEN","OUTCOME_UNKNOWN")):
            raise IngestError("PORTFOLIO_RESERVATION_TRANSITION")
        self.items[key]=replace(old,status=state)
    def release_known(self,key):
        r=self.items.get(key)
        if r is None or r.status not in ("OPEN","PENDING"):
            raise IngestError("PORTFOLIO_RELEASE_UNVERIFIED")
        del self.items[key]

def sized_units(budget,per_unit_risk,available,per_unit_margin,limits,margin_fraction):
    caps={"RISK":positive(budget)/positive(per_unit_risk),
          "MARGIN":positive(available)*positive(margin_fraction)/positive(per_unit_margin),
          "MAX_ORDER":limits.max_order_units}
    if limits.max_position_units:
        caps["MAX_POSITION"]=limits.max_position_units
    which=min(caps,key=lambda k:(caps[k],k))
    units=(caps[which]/limits.unit_step).to_integral_value(rounding=ROUND_DOWN)*limits.unit_step
    return units,which
