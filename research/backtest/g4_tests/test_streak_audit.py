"""G4 synthetic risk semantics and ledger reconciliation."""
from dataclasses import asdict
from decimal import Decimal as D
import json
import pytest
from research.backtest.g4_streak_audit import variant,risk_usage,protocol_check
from research.backtest.portfolio_engine.rules import Profile

def test_preregistered_g4_protocol():
    _,p=protocol_check()
    assert p["single_factor"]["variant"]=="HALF_AFTER_3_UNTIL_WIN"
    assert p["account"]["synthetic"] and not p["validation_final_authorized"]

def test_half_risk_only_after_three_and_restored_when_streak_zero():
    base=Profile.frozen("R0_REFERENCE")
    p=variant(base)
    a,b=asdict(base),asdict(p)
    assert {k for k in a if a[k]!=b[k]}=={"streak_mode"}
    for grade,risk in (("A",D(1)),("B",D(".5"))):
        assert p.grade_risk(grade,0)==p.grade_risk(grade,2)==risk
        assert p.grade_risk(grade,3)==p.grade_risk(grade,9)==risk/2
    assert p.total==D(1)

def test_ledger_risk_admissions_audited_against_streak(tmp_path):
    t="2019-01-02T10:00:00+00:00";u="2019-01-02T11:00:00+00:00"
    def nav(time,streak):
        return {"kind":"NAV","phase":"OPEN","event_time":time,"data":{"snapshot":{"loss_streak":streak}}}
    def entry(time,grade,risk):
        return {"kind":"CANDIDATE_DECISION","phase":"OPEN","event_time":time,
                "data":{"reason":"ENTRY_MODELED","grade":grade,"reserved_risk_pct":risk}}
    rows=[nav(t,3),entry(t,"B","0.25"),nav(u,0),entry(u,"A","1")]
    path=tmp_path/"ledger.jsonl"
    path.write_text("".join(json.dumps(r)+"\n" for r in rows))
    p=variant(Profile.frozen("R0_REFERENCE"))
    x=risk_usage(path,p)
    assert x["counts"]["half_risk_admissions"]==x["counts"]["normal_risk_admissions"]==1
    assert x["counts"]["recovery_below_threshold"]==1 and x["counts"]["checked_admissions"]==2
    rows[1]["data"]["reserved_risk_pct"]="0.5"
    path.write_text("".join(json.dumps(r)+"\n" for r in rows))
    with pytest.raises(Exception):risk_usage(path,p)
