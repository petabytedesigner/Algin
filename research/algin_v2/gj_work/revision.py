"""GJ revision: causal, research-only; frozen baseline modules unmodified."""
from collections import Counter
from fractions import Fraction as F
from decimal import Decimal as D
from research.algin_v2.g_work import signals, replay, inputs
from research.algin_v2.dh_work import model as dh
from research.algin_v2.e_work import policy as e
from .variant_scan import Variant
from .variant_study import StudyEngine, Scenario
from .followup import WaitQuoteEngine


def exact_candle(bar):
    """CandleRules mathematical contract, without float comparisons at boundaries."""
    _,o,h,l,c=dh.vals(bar)
    if h==l:
        return True,False,F(1,10)
    body=abs(c-o)/(h-l); wick=1-body
    doji=body<F(1,5); strong=body>=F(1,2)
    if doji:return True,False,F(1,10)
    if wick>F(3,5):return False,False,F(1,5)
    if strong:return False,True,F(1) if wick<F(3,10) else F(4,5)
    return False,False,F(1,2)


def exact_gate(history,direction):
    # Preserve ATR, EMA, trend/direction, pattern logic, history sha and hard gates.
    bars=[{k:float(F(b[k])) for k in ('open','high','low','close')} for b in history]
    closes=[b['close'] for b in bars];ema=signals.EMAEngine()
    x,y=ema.ema(closes,20),ema.ema(closes,50);atr=dh.atr(history)
    if atr<=0:return {'status':'ATR_UNAVAILABLE'}
    trend=signals.TrendEngine().evaluate(closes[-1],x,y,float(atr))
    wanted='UP' if direction=='LONG' else 'DOWN'
    if trend.direction!=wanted or trend.is_overextended or trend.in_reset_zone:return {'status':'TREND_OR_RESET'}
    doji,_,quality=exact_candle(history[-1]);pattern=signals.PatternFilters().check(bars,float(atr),wanted)
    if doji or not pattern.is_valid:return {'status':'PATTERN_OR_CANDLE_REJECTED'}
    # Match serialization for unchanged values; newly corrected boundary may change quality.
    return dict(status='PASS',atr_confirmation=str(atr),ema20=str(x),ema50=str(y),history_sha=dh.digest(history),
                pattern_quality=str(pattern.quality),metrics=dict(trend_strength=str(trend.strength),
                candle_quality=str(float(quality)),ema_alignment=str(ema.ema_alignment(x,y)),
                atr_normalized=str(signals.ATREngine().normalize_for_scoring(float(atr),closes[-1]))))


class ExactCache(dict):
    """Lazy, per-bar cache for Variant.feed; leaves its arbitration and lifecycle intact."""
    def __init__(self,history):super().__init__();self.history=history
    def __contains__(self,key):
        if key[0]!='BASE':raise ValueError('unexpected exact-gate key')
        if not super().__contains__(key):self[key]=exact_gate(self.history,key[1])
        return True


class RevisionScanner:
    def __init__(self,digest):
        self.base=signals.Scanner(digest)
        self.variants={'S6a':Variant('S6a'),'S6b':Variant('S6b'),'R1':Variant('R1'),'R3':Variant('S6b')}
    def feed(self,row):
        h=self.base.history;t=signals.utc_ms(row[0])//1000
        reset=bool(h and t!=dh.ts(h[-1]['time'])+dh.Q) or row[5]<=1 or row[6]==row[5]
        new=[]
        def trace(x):
            if x['kind']=='BREAKOUT':new.append(dh.Snapshot(**x['snapshot']))
        base=self.base.feed(row,trace);h=self.base.history
        result={'S0':base};original={};exact=ExactCache(h)
        for id,v in self.variants.items():
            result[id],_=v.feed(h,new,exact if id in ('R1','R3') else original,reset)
        return result


class StableQuoteEngine(WaitQuoteEngine):
    """R5/S12b: pre-intent observation; one E decision after observed readiness.

    Start from the same fresh zero-spread first denial as S12. Positive quotes
    are observations, not proof of continuous tradeability. No retry once the
    planner is reached. Zero during observation resets its readiness, not TTL.
    """
    def __init__(self,id,ledger,trace,windows):
        super().__init__(ledger,trace,windows);self.id=id
    def quote(self,q):
        # Skip S12's immediate re-evaluation, keep all EventReplay/Replay checks.
        StudyEngine.quote(self,q)
        w=self.wait
        if w is None:return
        t,_,b,a,_=q
        if t<=w['started']:return
        if self.active or self.halted or t>=w['deadline']:raise ValueError('invalid observation state')
        ident=w['candidate']['setup_id'];spread=(D(a)-D(b))/D('.0001')
        if spread>D(e.POLICY['spread_max_pips']):
            self.finish_wait(t,'WAIT_SPREAD_TOO_WIDE');return
        if not spread:
            if 'positive_since' in w:
                self.record(t,ident,'WAIT_RESET_ZERO',quote=list(q),first_positive=w['positive_since'])
                w.pop('positive_since');w.pop('last_positive')
            return
        gap = 'last_positive' in w and t-w['last_positive']>replay.POLICY.max_quote_gap_seconds*1000
        if gap:
            self.record(t,ident,'WAIT_RESET_GAP',quote=list(q),last_positive=w['last_positive'])
            w.pop('positive_since');w.pop('last_positive')
        if 'positive_since' not in w:
            w['positive_since']=t;w['last_positive']=t
            self.record(t,ident,'WAIT_POSITIVE_OBSERVED',quote=list(q));return
        w['last_positive']=t
        # Existing 1s modeled latency is reused as observation duration, not fitted.
        if t-w['positive_since']<replay.POLICY.latency_ms:return
        self.wait=None
        self.record(t,ident,'WAIT_STABLE_OBSERVED',quote=list(q),first_positive=w['positive_since'],
                    elapsed_ms=t-w['positive_since'],deadline=replay.stamp(w['deadline']))
        trace=self.trace
        try:
            self.trace=lambda x:trace(x) if x['kind']!='CANDIDATE' else None
            StudyEngine.signal(self,t,w['candidate'])
        finally:self.trace=trace


class RevisionScenario(Scenario):
    def __init__(self,id,windows,out,stable=False,stress=None):
        super().__init__(stress or id,windows,out)
        self.id=id;self.stress=stress
        self.engine=StableQuoteEngine(id,self.ledger,self.trace,windows) if stable else StudyEngine(id,self.ledger,self.trace,windows)
    def call(self,name,*args):
        if self.stress:
            with self.context():return getattr(self.engine,name)(*args)
        return getattr(self.engine,name)(*args)


def locked(s):
    return s.ledger.state['streak']>=3


def recovery_receipt(s):
    """Snapshot a modeled locked portfolio. Never clear or write any ledger field."""
    state=s.ledger.state
    from research.algin_v2.f_work import model as f
    a=f.snap(state)
    flat=not f.active(state) and state['trade'] is None
    reconciled=flat and not state['halt'] and a['nav'] is not None and a['reserved_risk']==a['reserved_margin']==0
    status='NOT_LOCKED' if state['streak']<3 else ('SHADOW_VALIDATION_ONLY' if reconciled else 'HARD_LOCK')
    return dict(status=status,source='SYNTHETIC_RESEARCH_NOT_BROKER_RECONCILIATION',authorization=False,can_rearm=False,
                ledger_sha=s.ledger.digest,ledger_seq=s.ledger.seq,observed_at=state['time'],streak=state['streak'],
                balance=str(state['balance']),peak_nav=str(state['peak']),daily_loss=str(state['daily_loss']),
                nav=None if a['nav'] is None else str(a['nav']),flat=flat,halt=state['halt'],
                reserved_risk=str(a['reserved_risk']),reserved_margin=str(a['reserved_margin']),
                closed_count=len(state['closed']),postings_count=len(state['postings']))


def evaluate_recovery(receipt,shadow,*,independent_holdout=False,verified_provenance=False):
    """No path to entry or epoch reset; even adequate future evidence needs a separate review.

    Inputs are research evidence, not authenticated broker receipts. The false
    defaults are intentional. This study must never set either to True.
    """
    if receipt['status']!='SHADOW_VALIDATION_ONLY' or receipt['authorization'] or receipt['can_rearm']:
        status='NO_REVIEW_LOCK_OR_UNRECONCILED'
    elif not independent_holdout or not verified_provenance:
        status='INSUFFICIENT_PROVENANCE_OR_HOLDOUT'
    elif shadow['closed']<30:
        status='INSUFFICIENT_SAMPLE'
    else:
        status='MANUAL_EVIDENCE_REVIEW_REQUIRED'  # no automatic decision even after sample adequacy
    return dict(status=status,shadow_closed=shadow['closed'],original_ledger_sha=receipt['ledger_sha'],
                independent_holdout=independent_holdout,verified_provenance=verified_provenance,
                authorization=False,can_rearm=False)
