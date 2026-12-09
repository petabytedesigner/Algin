from test_model import *
from decimal import Decimal,localcontext,ROUND_CEILING,ROUND_FLOOR
from types import SimpleNamespace
from risk.trade_plan import TradePlanner,AccountFunds,InstrumentRules,QuoteConversions,ExposureBook,LossState,PlanRejected
def exact_to_decimal(v,rounding):
 f=F(v)
 with localcontext() as c:
  c.prec=34;c.rounding=rounding
  return Decimal(f.numerator)/Decimal(f.denominator)
def adapt(x):
 assert x['authorization'] is False and x['research_only'] is True
 t=datetime.fromisoformat(x['signal_timestamp'].replace('Z','+00:00'))
 signal=SimpleNamespace(instrument=x['instrument'],direction=x['direction'],grade=x['grade'],score=exact_to_decimal(x['score'],ROUND_FLOOR),timestamp=t,setup_id=x['setup_id'])
 return signal,exact_to_decimal(x['atr_confirmation'],ROUND_CEILING),exact_to_decimal(x['structure_level'],ROUND_FLOOR if x['direction']=='LONG' else ROUND_CEILING)
class AdapterTest(unittest.TestCase):
 def candidate(self):
  s=discover(history(),'EUR_USD','LONG','SYNTHETIC','b'*64);j=Journal(':memory:');j.add('fixture',s);b=confirm(s);j.step('fixture',s.setup_id,b,decision_at=ts(b['time'])+Q,gate=gate());x=j.candidate('fixture',s.setup_id);j.db.close();return x
 def test_actual_planner_preview(self):
  x=self.candidate();signal,a,level=adapt(json.loads(json.dumps(x)));now=signal.timestamp
  account=AccountFunds('SYNTHETIC','USD',10000,10000,10000,0,0,0,'simulated')
  inst=InstrumentRules('EUR_USD','CURRENCY',-4,5,0,1,1000000,0,'.02')
  quote=QuoteConversions('EUR_USD','1.1004','1.1005',now,1,'1.1005')
  loss=LossState(10000,0,True,day_start_nav=10000,daily_realized_loss_home=0)
  plan=TradePlanner().plan(signal,a,account,inst,quote,ExposureBook('SYNTHETIC',(),True,True),loss,now=now,structure_level=level)
  self.assertTrue(plan.preview_only);self.assertEqual(plan.stop_basis,'ATR+STRUCTURE');self.assertEqual(plan.direction,signal.direction)
  with self.assertRaises(PlanRejected):TradePlanner().plan(signal,a,account,inst,quote,ExposureBook('SYNTHETIC'),loss,now=now,structure_level=level)
 def test_fraction_conversion(self):
  r=F(1,7);self.assertGreaterEqual(F(exact_to_decimal(r,ROUND_CEILING)),r);self.assertLessEqual(F(exact_to_decimal(r,ROUND_FLOOR)),r)
if __name__=='__main__':unittest.main(verbosity=2)
