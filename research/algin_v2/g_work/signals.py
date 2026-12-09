"""Causal, bounded DH scanner with the reviewed D.4 confirmation gates."""
from dataclasses import asdict
from fractions import Fraction
import json
from research.algin_v2.dh_work import model as dh
from strategy.ema_engine import EMAEngine
from strategy.atr_engine import ATREngine
from strategy.trend_engine import TrendEngine
from strategy.candle_rules import CandleRules
from strategy.pattern_filters import PatternFilters
from .inputs import utc_ms


def confirmation_gate(history, direction):
    bars = [{k: float(Fraction(b[k])) for k in ('open', 'high', 'low', 'close')} for b in history]
    closes = [b['close'] for b in bars]
    ema = EMAEngine()
    e20, e50 = ema.ema(closes, 20), ema.ema(closes, 50)
    atr = dh.atr(history)
    if atr <= 0:
        return {'status': 'ATR_UNAVAILABLE'}
    trend = TrendEngine().evaluate(closes[-1], e20, e50, float(atr))
    wanted = 'UP' if direction == 'LONG' else 'DOWN'
    if trend.direction != wanted or trend.is_overextended or trend.in_reset_zone:
        return {'status': 'TREND_OR_RESET'}
    candle = CandleRules().evaluate(bars[-1])
    pattern = PatternFilters().check(bars, float(atr), wanted)
    if candle.is_doji or not pattern.is_valid:
        return {'status': 'PATTERN_OR_CANDLE_REJECTED'}
    return dict(status='PASS', atr_confirmation=str(atr), ema20=str(e20), ema50=str(e50),
                history_sha=dh.digest(history), pattern_quality=str(pattern.quality),
                metrics=dict(trend_strength=str(trend.strength), candle_quality=str(candle.quality),
                             ema_alignment=str(ema.ema_alignment(e20, e50)),
                             atr_normalized=str(ATREngine().normalize_for_scoring(float(atr), closes[-1]))))


class Scanner:
    def __init__(self, dataset_sha, state=None):
        self.dataset_sha = dataset_sha
        self.history = [] if state is None else state['history']
        self.active = {}
        self.levels = [(int(Fraction(b['high'])*200000000),int(Fraction(b['low'])*200000000)) for b in self.history]
        self.journal = dh.Journal(':memory:')
        if state:
            for direction, obj in state['active'].items():
                setup = dh.Snapshot(**obj)
                self.journal.add('G', setup)
                for b in self.history:
                    if dh.ts(b['time']) > dh.ts(setup.breakout_time):
                        status = self.journal.step('G', setup.setup_id, b,
                            decision_at=dh.ts(b['time']) + dh.Q, gate=None)
                        if status != 'WAIT_RETEST':
                            raise ValueError('invalid active setup checkpoint')
                self.active[direction] = setup

    def state(self):
        return dict(history=self.history, active={k: asdict(v) for k, v in self.active.items()})

    def reset(self, reason, trace):
        for setup in self.active.values():
            trace(dict(kind='UNKNOWN', setup_id=setup.setup_id, reason=reason))
        self.active.clear()
        self.history.clear()
        self.levels.clear()

    def feed(self, row, trace):
        raw, o, h, l, c, n, zero, first, last, gap = row
        t = utc_ms(raw) // 1000
        if self.history and t != dh.ts(self.history[-1]['time']) + dh.Q:
            self.reset('M15_DISCONTINUITY', trace)
        # Keep all reconstructed bars in inventory; zero-only or single-tick
        # bars cannot support this conservative indicator scenario.
        if n <= 1 or zero == n:
            self.reset('UNUSABLE_M15', trace)
            return
        b = dh.bar(t, *(Fraction(v, 200000000) for v in (o, h, l, c)))
        self.history.append(b)
        self.history = self.history[-200:]
        self.levels = (self.levels+[(h,l)])[-200:]
        if len(self.history) < 50:
            trace(dict(kind='WARMUP', time=b['time']))
            return
        candidates = []
        # The latest eligible structural breakout wins per direction before grading.
        # Cheap necessary condition avoids scanning both directions on every bar.
        prev, close = (Fraction(x['close']) for x in self.history[-2:])
        direction = 'LONG' if close > prev else 'SHORT' if close < prev else None
        new = None
        if direction:
            i = 0 if direction == 'LONG' else 1
            for j in range(len(self.levels)-4,1,-1):
                point = self.levels[j][i]
                neighbors = [self.levels[k][i] for k in (j-2,j-1,j+1,j+2)]
                if (all(point>x for x in neighbors) if i==0 else all(point<x for x in neighbors)):
                    pivot = Fraction(point,200000000)
                    if (prev<=pivot<close if i==0 else close<pivot<=prev):
                        new = dh.discover(self.history, 'EUR_USD', direction, 'MT5_CANDIDATE', self.dataset_sha)
                    break
        if new:
            old = self.active.pop(direction, None)
            if old:
                trace(dict(kind='SUPERSEDED', setup_id=old.setup_id, by=new.setup_id))
            self.journal.add('G', new)
            self.active[direction] = new
            trace(dict(kind='BREAKOUT', setup_id=new.setup_id, time=new.breakout_time, snapshot=asdict(new)))
        for direction, setup in list(self.active.items()):
            if setup is new:
                continue
            # Only a structurally valid retest needs indicator scoring.
            ok, _, _ = dh.retest(setup, b)
            gate = confirmation_gate(self.history, direction) if ok else None
            status = self.journal.step('G', setup.setup_id, b, decision_at=t + dh.Q, gate=gate)
            if status == 'WAIT_RETEST':
                continue
            del self.active[direction]
            candidate = self.journal.candidate('G', setup.setup_id)
            event = self.journal.db.execute('SELECT payload FROM events WHERE scope=? AND id=? AND t=?',
                                            ('G', setup.setup_id, t)).fetchone()
            if event is None:
                raise ValueError('missing terminal journal evidence')
            evidence = json.loads(event[0])
            trace(dict(kind=status, setup_id=setup.setup_id, time=b['time'],
                       gate=gate and gate['status'], candidate=bool(candidate),
                       reason=evidence['reason'], denial=evidence.get('denial'), dh_event=evidence))
            if candidate:
                trace(dict(kind='QUALIFIED', setup_id=setup.setup_id, time=b['time'],
                           grade=candidate['grade'], score=candidate['score']))
            if candidate:
                candidates.append(candidate)
        winner = dh.arbitrate(candidates)
        for candidate in candidates:
            if candidate is not winner:
                trace(dict(kind='ARBITRATION_REJECTED', setup_id=candidate['setup_id'], time=b['time'], candidate=candidate))
        return winner
