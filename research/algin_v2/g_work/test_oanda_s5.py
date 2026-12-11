"""Offline synthetic S5 contracts; never access network or real credentials."""
from datetime import timedelta
import json
import unittest
from . import oanda_s5 as s

class S5Tests(unittest.TestCase):
    def setUp(self):
        self.cases=s.load_cases()
        self.case=self.cases[0]
        self.params=s.params_for(self.case)
    def candle(self,t,side=None,high=None):
        v={"o":"1.05500","h":"1.05510","l":"1.05490","c":"1.05500"}
        c={"time":s.iso(t),"volume":1,"complete":True,
           "bid":dict(v),"ask":dict(v),"mid":dict(v)}
        if side:c[side]["h"]=high
        return c
    def body(self,candles):
        return json.dumps({"instrument":"EUR_USD","granularity":"S5","candles":candles}).encode()
    def grid(self):
        t=s.parse(self.params["from"])
        return [self.candle(t+i*s.S5) for i in range(180)]
    def test_fixed_inventory(self):
        self.assertEqual(len(self.cases),8)
        self.assertEqual(self.params["units"],"1")
        self.assertEqual(s.parse(self.params["to"])-s.parse(self.params["from"]),timedelta(minutes=15))
    def test_no_touch_and_zero_is_numeric(self):
        a=s.classify(self.case,s.validate(json.loads(self.body(self.grid())),self.params),self.params)
        self.assertEqual(a["status"],"REFERENCE_NO_BOUNDARY_IN_OVERLAPPING_S5")
        self.assertEqual(a["zero_open_close"],360)
    def test_missing_overlap_distinct(self):
        t=s.parse(self.case["anchor"])
        grid=[q for q in self.grid() if not s.parse(q["time"])<=t<s.parse(q["time"])+s.S5]
        a=s.classify(self.case,s.validate(json.loads(self.body(grid)),self.params),self.params)
        self.assertEqual(a["status"],"REFERENCE_INCOMPLETE_OVERLAP")
    def test_touch_overlap_not_fill(self):
        q=self.grid()
        t=s.parse(self.case["anchor"])
        for item in q:
            if s.parse(item["time"])<=t<s.parse(item["time"])+s.S5:item["ask"]["h"]=self.case["stop"]
        a=s.classify(self.case,s.validate(json.loads(self.body(q)),self.params),self.params)
        self.assertEqual(a["status"],"REFERENCE_BOUNDARY_IN_OVERLAPPING_S5_UNLOCALIZED")
    def test_touch_outside_bracket_is_separate(self):
        q=self.grid();q[-1]["ask"]["h"]=self.case["stop"]
        a=s.classify(self.case,s.validate(json.loads(self.body(q)),self.params),self.params)
        self.assertEqual(a["status"],"REFERENCE_NO_BOUNDARY_IN_OVERLAPPING_S5")
        self.assertEqual(len(a["all_touch_slots"]),1)
    def test_invalid_schema_and_times(self):
        for change in ("bad-price","incomplete","duplicate","unaligned","crossed"):
            q=self.grid()
            if change=="bad-price":q[0]["ask"]["h"]="NaN"
            if change=="incomplete":q[0]["complete"]=False
            if change=="duplicate":q[1]["time"]=q[0]["time"]
            if change=="unaligned":q[0]["time"]=q[0]["time"].replace(":00Z",":01Z")
            if change=="crossed":q[0]["ask"]["o"]="1.05499"
            with self.subTest(change=change),self.assertRaises(ValueError):
                s.validate(json.loads(self.body(q)),self.params)
    def test_all_eight_bounded_requests(self):
        seen=[]
        def fetch(p):
            seen.append(p)
            return 200,self.body([self.candle(s.parse(p["from"]))])
        result=s.collect(fetch,self.cases)
        self.assertEqual(len(seen),8)
        self.assertEqual(len(result),8)
        self.assertTrue(all(x["status"]=="VALIDATED_S5" for x in result))
    def test_auth_failure_no_retry_or_body_persistence(self):
        calls=[]
        def fetch(p):
            calls.append(p);return 401,b"PRIVATE_TOKEN"
        out=s.collect(fetch,self.cases)
        self.assertEqual(len(calls),1)
        self.assertEqual(out[0]["http_status"],401)
        self.assertNotIn("PRIVATE_TOKEN",json.dumps(out))
    def test_unavailable_old_window_continue_without_retry(self):
        calls=[]
        def fetch(p):
            calls.append(p);return 404,b"PRIVATE_TOKEN"
        out=s.collect(fetch,self.cases)
        self.assertEqual(len(calls),8)
        self.assertTrue(all(x["status"]=="HTTP_UNAVAILABLE" for x in out))
        self.assertNotIn("PRIVATE_TOKEN",json.dumps(out))
    def test_invalid_success_stops(self):
        self.assertEqual(len(s.collect(lambda p:(200,b'{}'),self.cases)),1)
    def test_manual_main_only(self):
        env={"GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"workflow_dispatch",
             "GITHUB_REF":"refs/heads/main","ALGIN_PRACTICE_PROBE_MODE":"G6_S5"}
        self.assertTrue(s.action_gate(env))
        for k in env:
            self.assertFalse(s.action_gate(dict(env,**{k:"wrong"})))
