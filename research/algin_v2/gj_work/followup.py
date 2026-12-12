"""GJ.3 follow-up S3/S12. Isolated historical research, no order transport."""
from dataclasses import asdict
from fractions import Fraction as F
from decimal import Decimal as D
from collections import Counter
import hashlib,json
from research.algin_v2.dh_work import model as dh
from research.algin_v2.g_work import signals,replay,inputs
from research.algin_v2.e_work import policy as e
from .variant_study import StudyEngine,Scenario
from .variant_scan import Variant

class WaitQuoteEngine(StudyEngine):
    """One observation, not a pending order. Terminal on first fresh positive quote."""
    def __init__(self,ledger,trace,windows):
        super().__init__('S12',ledger,trace,windows)
        self.wait=None
    def finish_wait(self,t,reason):
        w=self.wait;self.wait=None
        candidate=w['candidate'];ident=candidate['setup_id']
        if not self.halted:
            c=candidate['confirmation_closed_at']
            self.ledger.event('OBSERVE',t,candle=c)
            self.ledger.event('DECIDE_NO_ORDER',t,candle=c,reason=reason)
        self.record(t,ident,reason,wait_started=replay.stamp(w['started']),deadline=replay.stamp(w['deadline']))
    def advance(self,t):
        if self.wait and self.wait['deadline']<=t:
            d=self.wait['deadline']
            super().advance(d)
            self.finish_wait(d,'WAIT_EXPIRED' if not self.halted else 'WAIT_HALTED')
        super().advance(t)
        if self.wait and self.halted:self.finish_wait(t,'WAIT_HALTED')
    def signal(self,t,candidate):
        self.advance(t)
        if self.wait:self.finish_wait(t,'WAIT_SUPERSEDED')
        # Only the same first reason and an actual zero-spread causal quote
        # trigger observation. All other denials and active orders stay original.
        if (not self.halted and not self.active and self.last_quote is not None
                and D(self.last_quote[2])==D(self.last_quote[3])>0):
            r=self.plan(candidate,t,self.last_quote)
            if r['first_reason']=='QUOTE_INVALID_SPREAD':
                deadline=inputs.millis(e.utc(candidate['confirmation_closed_at']))+e.POLICY['signal_ttl_seconds']*1000
                if t>=deadline:raise ValueError('expired wait')
                self.trace(dict(kind='CANDIDATE',time=replay.stamp(t),candidate=candidate,
                    retrospective_news_mask=any(e.utc(a)<=inputs.instant(t)<e.utc(b) for a,b in self.windows)))
                self.wait=dict(candidate=candidate,started=t,deadline=deadline,zero=list(self.last_quote))
                self.record(t,candidate['setup_id'],'WAIT_STARTED',first_reason=r['first_reason'],
                    zero_quote=list(self.last_quote),deadline=replay.stamp(deadline))
                return
        super().signal(t,candidate)
    def quote(self,q):
        # Parent validates canonical quote/order and advances time before we use it.
        super().quote(q)
        w=self.wait
        if w is None:return
        t=q[0]
        if t<=w['started'] or D(q[2])==D(q[3]):return
        if self.active or self.halted or t>=w['deadline']:raise ValueError('invalid waiting state')
        self.wait=None
        candidate=w['candidate']
        self.record(t,candidate['setup_id'],'WAIT_READY',elapsed_ms=t-w['started'],
                    quote=list(q),deadline=replay.stamp(w['deadline']))
        # Original E/Ë/F solver, same immutable candidate, new current quote,
        # no duplicate CANDIDATE trace or second retry on denial/fill failure.
        trace=self.trace
        try:
            self.trace=lambda x:trace(x) if x['kind']!='CANDIDATE' else None
            super().signal(t,candidate)
        finally:self.trace=trace
    def end(self,t):
        super().end(t)
        if self.wait:self.finish_wait(t,'WAIT_HORIZON')

def latest_pivot(history,levels,direction):
    """Same confirmed pivot search/index as G scanner; no future candle."""
    i=0 if direction=='LONG' else 1
    for j in range(len(levels)-4,1,-1):
        point=levels[j][i]
        neighbors=[levels[k][i] for k in (j-2,j-1,j+1,j+2)]
        if all(point>x for x in neighbors) if i==0 else all(point<x for x in neighbors):
            return j,F(point,200000000)
    return None

def arm_cross(history,levels,direction):
    latest=latest_pivot(history,levels,direction)
    if latest is None:return None
    j,p=latest
    prev,c=(F(x['close']) for x in history[-2:])
    crossing=prev<=p<c if direction=='LONG' else c<p<=prev
    if not crossing:return None
    ar=dh.atr(history[:-1])
    if ar<=0 or p-ar/5<=0:return None
    if (c>p+ar/20 if direction=='LONG' else c<p-ar/20):return None
    return dict(direction=direction,pivot=str(p),pivot_time=history[j]['time'],
                cross_time=history[-1]['time'],atr_ref=str(ar),
                cross_bar_sha=dh.digest(history[-1]),cross_history_sha=dh.digest(history))

def mature_cross(history,levels,w,dataset_sha):
    d=w['direction'];p=F(w['pivot']);ar=F(w['atr_ref']);now=dh.ts(history[-1]['time'])
    if now!=dh.ts(w['cross_time'])+dh.Q:return None,'CROSS_NOT_CONTIGUOUS'
    latest=latest_pivot(history,levels,d)
    if latest is None or history[latest[0]]['time']!=w['pivot_time'] or latest[1]!=p:return None,'PIVOT_CHANGED'
    prev,c=(F(b['close']) for b in history[-2:])
    ok=(p<prev<=p+ar/20 and c>p+ar/20) if d=='LONG' else (p>prev>=p-ar/20 and c<p-ar/20)
    if not ok:return None,'BUFFER_NOT_CLEARED'
    a=[dh.vals(b) for b in history];points=dh.swings(a[:-1]);j=latest[0]
    pt,bt=history[j]['time'],history[-1]['time']
    key=json.dumps(('M15','EUR_USD',d,pt,bt),separators=(',',':'),ensure_ascii=True)
    sid='algin-setup-'+hashlib.sha256(key.encode('ascii')).hexdigest()[:40]
    spacing=points[-1][0]-points[-2][0] if len(points)>1 else -1
    quality=F(0) if spacing<0 else F(2,5) if spacing<5 else F(7,10) if spacing<10 else F(1)
    s=dh.Snapshot('EUR_USD',d,pt,dh.iso(a[j+2][0]+dh.Q),bt,dh.iso(now+dh.Q),
        dh.iso(now+5*dh.Q),str(p),str(ar),str(dh.atr(history)),str(p-ar/5),str(p+ar/5),
        dh.classification(points,d),str(quality),sid,'MT5_CANDIDATE',dataset_sha,
        'algin-v2-D-R1-R4-S3',dh.digest(history),dh.digest(history[-1]))
    return s,'GRADUAL_BREAKOUT'

class FollowScanner:
    def __init__(self,dataset_sha,emit):
        self.base=signals.Scanner(dataset_sha);self.variant=Variant('S3');self.arm=None
        self.dataset_sha=dataset_sha;self.emit=emit;self.counts=Counter()
    def note(self,reason,**data):
        self.counts[reason]+=1;self.emit(dict(reason=reason,**data))
    def feed(self,row):
        history=self.base.history;t=signals.utc_ms(row[0])//1000
        reset=bool(history and t!=dh.ts(history[-1]['time'])+dh.Q) or row[5]<=1 or row[6]==row[5]
        new=[]
        def trace(x):
            if x['kind']=='BREAKOUT':new.append(dh.Snapshot(**x['snapshot']))
        base=self.base.feed(row,trace)
        h,lev=self.base.history,self.base.levels
        if reset and self.arm:
            self.note('CROSS_RESET',arm=self.arm);self.arm=None
        if len(h)>=50:
            if self.arm:
                s,reason=mature_cross(h,lev,self.arm,self.dataset_sha)
                self.note(reason,arm=self.arm,decision_at=dh.iso(t+dh.Q),snapshot=asdict(s) if s else None)
                if s:
                    if any(x.direction==s.direction for x in new):raise ValueError('same direction discovery conflict')
                    new.append(s)
                self.arm=None
            prev,c=(F(x['close']) for x in h[-2:])
            d='LONG' if c>prev else 'SHORT' if c<prev else None
            if d and not any(x.direction==d for x in new):
                self.arm=arm_cross(h,lev,d)
                if self.arm:self.note('CROSS_ARMED',arm=self.arm,decision_at=dh.iso(t+dh.Q))
        winner,_=self.variant.feed(h,new,{},reset)
        return base,winner

def scenario(id,windows,out):
    s=Scenario(id,windows,out)
    if id=='S12':s.engine=WaitQuoteEngine(s.ledger,s.trace,windows)
    return s

def tracked(s):
    return not s.engine.halted and (s.engine.active or bool(getattr(s.engine,'wait',None)))
