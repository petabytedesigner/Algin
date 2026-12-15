"""Immutable inputs for the offline M15 execution model; no broker dependencies."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime,timedelta
from decimal import Decimal
import json
from pathlib import Path
from ..data_pipeline.oanda_mba import INSTRUMENTS,IngestError,nominal_week_open
from ..data_pipeline.fx_conversion import number,utc,Quote,ZERO,ONE
from ..data_pipeline.cost_model import nonnegative

BAR=timedelta(minutes=15)
D=Decimal

def grid(t):
    utc(t)
    if t.second or t.microsecond or t.minute%15:
        raise IngestError("EXECUTION_OFF_GRID")

def positive(v):
    x=number(v)
    if x<=ZERO:
        raise IngestError("EXECUTION_NONPOSITIVE")
    return x

@dataclass(frozen=True)
class Spec:
    pair:str
    pip:Decimal
    tick:Decimal

def spec(pair):
    if pair not in INSTRUMENTS:
        raise IngestError("EXECUTION_PAIR_OUT_OF_SCOPE")
    # Current structural OANDA metadata checked in C, not historical margin.
    pip=D("0.01") if pair.endswith("_JPY") else D("0.0001")
    return Spec(pair,pip,pip/10)

@dataclass(frozen=True)
class OHLC:
    open:Decimal
    high:Decimal
    low:Decimal
    close:Decimal
    def __post_init__(self):
        for k in ("open","high","low","close"):
            object.__setattr__(self,k,positive(getattr(self,k)))
        if not self.low<=min(self.open,self.close)<=max(self.open,self.close)<=self.high:
            raise IngestError("EXECUTION_OHLC_INVALID")

@dataclass(frozen=True)
class Bar:
    pair:str
    time:datetime
    bid:OHLC
    ask:OHLC
    def __post_init__(self):
        grid(self.time);s=spec(self.pair)
        if not isinstance(self.bid,OHLC) or not isinstance(self.ask,OHLC):
            raise IngestError("EXECUTION_OHLC_REQUIRED")
        if not self.bid.open<self.ask.open or not self.bid.close<self.ask.close:
            raise IngestError("EXECUTION_SPREAD_INVALID")
        for side in (self.bid,self.ask):
            if any(getattr(side,k)%s.tick!=ZERO for k in ("open","high","low","close")):
                raise IngestError("EXECUTION_PRICE_GRID")
    @classmethod
    def from_row(cls,row):
        if row.get("complete") is not True or row.get("granularity")!="M15":
            raise IngestError("EXECUTION_NATIVE_COMPLETE_M15_REQUIRED")
        return cls(row["instrument"],row["time"],
                   OHLC(**{k:row["bid_"+k] for k in ("open","high","low","close")}),
                   OHLC(**{k:row["ask_"+k] for k in ("open","high","low","close")}))
    def opening(self):
        return Quote(self.pair,self.time,"OPEN",self.bid.open,self.ask.open)
    def closing(self):
        return Quote(self.pair,self.time+BAR,"CLOSE",self.bid.close,self.ask.close)

@dataclass(frozen=True)
class Intent:
    pair:str
    direction:str
    grade:str
    setup_id:str
    candle_time:datetime
    atr:Decimal
    def __post_init__(self):
        spec(self.pair);grid(self.candle_time)
        if self.direction not in ("LONG","SHORT") or self.grade not in ("A","B"):
            raise IngestError("EXECUTION_INVALID_SIGNAL")
        if not isinstance(self.setup_id,str) or not self.setup_id or len(self.setup_id)>128:
            raise IngestError("EXECUTION_SETUP_ID_REQUIRED")
        object.__setattr__(self,"atr",positive(self.atr))
    @property
    def decision_time(self):
        return self.candle_time+BAR

    @classmethod
    def from_trace(cls,trace):
        """Consume only selected D-phase signal, not grade C/D or raw mid prices."""
        from utils.time_tools import parse_utc
        if trace.scan_reason is not None or trace.selected_direction not in ("LONG","SHORT"):
            raise IngestError("EXECUTION_NO_SELECTED_SIGNAL")
        matches=[d for d in trace.directions if d.direction==trace.selected_direction]
        if len(matches)!=1 or matches[0].decision!="OBSERVED" or not isinstance(matches[0].signal,dict):
            raise IngestError("EXECUTION_INVALID_SIGNAL_TRACE")
        d=matches[0];s=d.signal;t=parse_utc(trace.candle_time)
        if (s.get("instrument")!=trace.instrument or s.get("direction")!=d.direction
            or s.get("grade")!=d.grade or parse_utc(s["timestamp"])!=t+BAR
            or s.get("score")!=d.score or trace.indicators is None):
            raise IngestError("EXECUTION_SIGNAL_TRACE_MISMATCH")
        # Strategy uses Python float. Explicit decimal representation at
        # this boundary only; all execution arithmetic henceforth Decimal.
        return cls(trace.instrument,d.direction,d.grade,s.get("setup_id"),t,D(str(trace.indicators[2])))

@dataclass(frozen=True)
class EntryPolicy:
    atr_multiple:Decimal=D("1.5")
    minimum_stop_pips:Decimal=D("3")
    reward_risk:Decimal=D("3")
    max_spread_pips:Decimal=D("2.5")
    price_bound_pips:Decimal=D("2")
    signal_max_age_minutes:int=45
    sessions_enabled:bool=True
    def __post_init__(self):
        for k in ("atr_multiple","minimum_stop_pips","reward_risk","max_spread_pips","price_bound_pips"):
            object.__setattr__(self,k,positive(getattr(self,k)))
        if type(self.signal_max_age_minutes) is not int or self.signal_max_age_minutes<=0:
            raise IngestError("EXECUTION_INVALID_SIGNAL_TTL")
        if type(self.sessions_enabled) is not bool:
            raise IngestError("EXECUTION_INVALID_SESSION_POLICY")

@dataclass(frozen=True)
class Costs:
    """Explicit simulation hypothesis, never a historical tariff."""
    id:str
    entry_slip:Decimal
    exit_slip:Decimal
    commission_per_100k_usd:Decimal
    annual_financing_debit:Decimal
    spread_multiple:Decimal
    delay_bars:int
    def __post_init__(self):
        if not isinstance(self.id,str) or not self.id:
            raise IngestError("EXECUTION_COST_SCENARIO_ID")
        for k in ("entry_slip","exit_slip","commission_per_100k_usd","annual_financing_debit"):
            object.__setattr__(self,k,nonnegative(getattr(self,k)))
        object.__setattr__(self,"spread_multiple",positive(self.spread_multiple))
        if self.spread_multiple<ONE or type(self.delay_bars) is not int or self.delay_bars not in (0,1):
            raise IngestError("EXECUTION_COST_SCENARIO_UNSUPPORTED")
    @classmethod
    def proposed(cls,scenario):
        path=Path(__file__).resolve().parents[1]/"cost_scenarios.json"
        doc=json.loads(path.read_text(),parse_float=D)
        if doc["status"]!="PROPOSED_NOT_APPROVED":
            raise IngestError("EXECUTION_COST_PROVENANCE_CHANGED")
        matches=[x for x in doc["scenarios"] if x["id"]==scenario]
        if len(matches)!=1:
            raise IngestError("EXECUTION_UNKNOWN_COST_SCENARIO")
        settings={**doc["defaults"],**matches[0]["overrides"]}
        if settings["tp_limit_slippage_pips"]!=0 or settings["financing_schedule"]!="MODELED_WEEKDAYS_17_AMERICA_NEW_YORK_WEDNESDAY_3X":
            raise IngestError("EXECUTION_COST_CONTRACT_CHANGED")
        return cls(scenario,settings["market_entry_slippage_pips"],settings["market_exit_slippage_pips"],
                   settings["commission_usd_per_100000_notional_per_filled_side"],
                   settings["financing_annual_debit_fraction"],settings["spread_multiplier"],
                   settings["entry_delay_bars"])

@dataclass(frozen=True)
class Gap:
    start:datetime
    end:datetime
    missing_slots:int
    nominal_open_slots:int
    classification:str

def gap_between(last_close,next_open,*,source_confirmed=False):
    grid(last_close);grid(next_open)
    if next_open<last_close or type(source_confirmed) is not bool:
        raise IngestError("EXECUTION_REVERSED_GAP")
    n=int((next_open-last_close)/BAR)
    if not n:
        return None
    opened=sum(nominal_week_open(last_close+i*BAR) for i in range(n))
    return Gap(last_close,next_open,n,opened,
        "NOMINAL_WEEK_CLOSED" if not opened else
        "SOURCE_CONFIRMED_NOMINAL_OPEN_ABSENCE" if source_confirmed else "UNKNOWN_OR_UNVERIFIED")
