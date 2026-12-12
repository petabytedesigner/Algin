"""GJ.3 isolated causal sensitivity scanner. No operational imports for orders."""
from collections import Counter
from dataclasses import asdict, replace
from fractions import Fraction as F
from research.algin_v2.g_work import signals
from research.algin_v2.dh_work import model as dh

SCAN_IDS = ('S1','S2','S4','S5','S6a','S6b','S7','S8','S9a','S9b','N1')

def depth_retest(s,b,cap):
    _,o,h,l,c=dh.vals(b)
    lo,hi=F(s.low),F(s.high)
    d=(hi-l)/(hi-lo) if s.direction=='LONG' else (h-lo)/(hi-lo)
    if not 0<=d<=cap:return False,'NO_TOUCH_OR_DEPTH',None
    if not (c>o and c>hi if s.direction=='LONG' else c<o and c<lo):return False,'DIRECTION_OR_CLOSE',None
    body=abs(c-o)
    if not body or not h>l or body/(h-l)<F(1,5):return False,'DOJI',None
    if max(h-max(o,c),min(o,c)-l)>3*body:return False,'WICK',None
    return True,'RETEST_VALID',str(1-d)

def gate_override(history,direction,variant):
    bars=[{k:float(F(b[k])) for k in ('open','high','low','close')} for b in history]
    closes=[b['close'] for b in bars]
    ema=signals.EMAEngine()
    x,y=ema.ema(closes,20),ema.ema(closes,50)
    atr=dh.atr(history)
    if atr<=0:return {'status':'ATR_UNAVAILABLE'}
    trend=signals.TrendEngine().evaluate(closes[-1],x,y,float(atr))
    wanted='UP' if direction=='LONG' else 'DOWN'
    if (variant!='S9b' and trend.direction!=wanted) or (variant!='S9a' and (trend.is_overextended or trend.in_reset_zone)):
        return {'status':'TREND_OR_RESET'}
    candle=signals.CandleRules().evaluate(bars[-1])
    pattern=signals.PatternFilters().check(bars,float(atr),wanted)
    doji,quality=candle.is_doji,candle.quality
    if variant=='N1':
        _,o,h,l,c=dh.vals(history[-1]); r=abs(c-o)/(h-l)
        # Only the audited exact 20% boundary; no other threshold changed.
        if r==F(1,5) and doji:doji,quality=False,.2
    if doji or not pattern.is_valid:return {'status':'PATTERN_OR_CANDLE_REJECTED'}
    return dict(status='PASS',atr_confirmation=str(atr),ema20=str(x),ema50=str(y),
                history_sha=dh.digest(history),pattern_quality=str(pattern.quality),
                metrics=dict(trend_strength=str(trend.strength),candle_quality=str(quality),
                             ema_alignment=str(ema.ema_alignment(x,y)),
                             atr_normalized=str(signals.ATREngine().normalize_for_scoring(float(atr),closes[-1]))))

class Variant:
    def __init__(self,id):
        self.id=id;self.active={};self.counts=Counter()
    def feed(self,history,new,gate_cache,reset=False):
        if reset:
            self.counts['UNKNOWN']+=len(self.active);self.active.clear()
        if len(history)<50:return None,[]
        b=history[-1];t,_,_,_,close=dh.vals(b); candidates=[]; shadows=[]
        for s in new:
            if self.id=='S2':s=replace(s,expires_at=dh.iso(dh.ts(s.breakout_time)+9*dh.Q))
            if self.id!='S4':
                for key,old in list(self.active.items()):
                    if old.direction==s.direction:
                        self.counts['SUPERSEDED']+=1;del self.active[key]
            self.active[s.setup_id]=s;self.counts['BREAKOUT']+=1
        for key,s in list(self.active.items()):
            if t==dh.ts(s.breakout_time):continue
            final=t+dh.Q==dh.ts(s.expires_at)
            if t+dh.Q>dh.ts(s.expires_at):raise ValueError('overdue setup')
            if (close<F(s.low) if s.direction=='LONG' else close>F(s.high)):
                self.counts['INVALIDATED']+=1;del self.active[key];continue
            ok,reason,qual=depth_retest(s,b,F(1,2)) if self.id=='S1' else dh.retest(s,b)
            if not ok:
                if final:self.counts['EXPIRED']+=1;del self.active[key]
                continue
            self.counts['VALID_RETEST_ATTEMPTS']+=1
            kind=self.id if self.id in ('S9a','S9b','N1') else 'BASE'
            cachekey=(kind,s.direction)
            if cachekey not in gate_cache:
                gate_cache[cachekey]=signals.confirmation_gate(history,s.direction) if kind=='BASE' else gate_override(history,s.direction,kind)
            gate=gate_cache[cachekey];gr=None
            if gate['status']=='PASS':
                m=dict(gate['metrics'],structure_quality=s.structure_quality,retest_quality=qual)
                p='1' if self.id=='S7' else gate['pattern_quality']
                if self.id=='S6a':m['ema_alignment']=m['trend_strength']
                if self.id=='S6b':
                    sc=str(sum(F(v) for k,v in m.items() if k!='ema_alignment')*100/5*F(p))
                    gr='A' if F(sc)>=80 else 'B' if F(sc)>=60 else 'C' if F(sc)>=40 else 'D'
                else:sc,gr=dh.score(m,p)
                self.counts['GRADE_'+gr]+=1
                if gr in ('A','B') or self.id=='S8' and gr=='C':
                    cand=dict(schema='algin-signal-v2-prototype',snapshot=asdict(s),confirmation=b,
                        confirmation_closed_at=dh.iso(t+dh.Q),decision_time=dh.iso(t+dh.Q),signal_timestamp=dh.iso(t+dh.Q),
                        atr_confirmation=str(F(gate['atr_confirmation'])),ema20=str(F(gate['ema20'])),ema50=str(F(gate['ema50'])),
                        metrics=m,pattern_quality=str(p),score=sc,grade=gr,setup_id=key,instrument=s.instrument,direction=s.direction,
                        structure_level=s.low if s.direction=='LONG' else s.high,reason_code='STRUCTURAL_RETEST_CONFIRMED',
                        risk_status='NOT_EVALUATED_UNRECONCILED',authorization=False,research_only=True,
                        confirmation_history_sha=gate['history_sha'])
                    if gr=='C':shadows.append(cand)
                    else:candidates.append(cand)
            else:self.counts[gate['status']]+=1
            if self.id=='S5' and gr not in ('A','B') and not final:
                self.counts['RETAINED_AFTER_REJECT']+=1
                continue
            del self.active[key];self.counts['CONSUMED']+=1
        winner=dh.arbitrate(candidates)
        self.counts['ARBITRATION_REJECTED']+=len(candidates)-bool(winner)
        self.counts['CANDIDATE']+=bool(winner)
        self.counts['SHADOW_C']+=len(shadows)
        return winner,shadows

class StudyScanner:
    def __init__(self,digest):
        self.baseline=signals.Scanner(digest)
        self.variants={id:Variant(id) for id in SCAN_IDS}
    def feed(self,row):
        new=[];reset=False
        t=signals.utc_ms(row[0])//1000
        history=self.baseline.history
        reset=bool(history and t!=dh.ts(history[-1]['time'])+dh.Q) or row[5]<=1 or row[6]==row[5]
        def trace(item):
            if item['kind']=='BREAKOUT':new.append(dh.Snapshot(**item['snapshot']))
        base=self.baseline.feed(row,trace)
        winners={'S0':base}; shadows=[];cache={}
        for id,v in self.variants.items():
            winner,shadow=v.feed(self.baseline.history,new,cache,reset)
            winners[id]=winner
            shadows.extend(shadow)
        if winners['S8']!=base:raise ValueError('shadow changed baseline')
        return winners,shadows
