import unittest
from analytics.mt5_calendar_release_family_v2 import candidate, extend, digest, validate_frozen

ECB = b"<html><p>Press conference starting at 14:45 CET today.</p></html>"
FED = b"frozen official Fed statement"
BEA = b"frozen BEA release"

def row(eid, code, clock, *, cur="EUR", kind="UNKNOWN_UNMATCHED", ref=None, src=ECB, ident="1", mode="0"):
    return dict(event_id=eid, event_code=code, source_currency=cur, server_time=clock,
                importance_code="3", time_mode_code=mode, value_id=ident,
                reference_kind=kind, reference_utc=ref, source="official", source_sha256=digest(src),
                historical_news_filter_permitted=False, actual_release_and_as_known_then_certified=False)

def ecb(day="2023.07.27", ref="2023-07-27T12:15:00Z"):
    return row("999010003","ecb-monetary-policy-press-conference",day+" 14:45:00"), row(
        "999010007","ecb-interest-rate-decision",day+" 14:15:00",kind="DIRECT_ECB_REFERENCE",ref=ref,ident="2")

class TestReleaseFamilyV2(unittest.TestCase):
    def test_ecb_summer(self):
        r,a=ecb()
        out=candidate(r,a,ECB)
        self.assertEqual(out["reference_utc"],"2023-07-27T12:45:00Z")
        self.assertEqual(out["observed_offset_seconds"],7200)
        self.assertFalse(out["historical_news_filter_permitted"])
    def test_ecb_winter(self):
        r,a=ecb("2023.02.02","2023-02-02T13:15:00Z")
        r["server_time"]="2023.02.02 15:45:00"
        self.assertEqual(candidate(r,a,ECB)["reference_utc"],"2023-02-02T13:45:00Z")
    def test_ecb_requires_explicit_source(self):
        r,a=ecb()
        a["source_sha256"]=digest(b"unrelated")
        self.assertIsNone(candidate(r,a,b"unrelated"))
        with self.assertRaises(ValueError):
            candidate(r,a,ECB)
    def test_duplicate_and_missing(self):
        r,a=ecb()
        out,missing=extend([r,a,dict(a,value_id="3")],{digest(ECB):ECB})
        self.assertIsNone(out[0]["reference_utc"])
        self.assertEqual(len(missing),1)
        self.assertIsNone(extend([r],{})[0][0]["reference_utc"])
    def test_fed_dst(self):
        r=row("840050018","fomc-press-conference","2023.06.14 20:30:00",cur="USD",src=FED)
        a=row("840050002","fomc-meeting-statement","2023.06.14 20:00:00",cur="USD",src=FED,ident="2",kind="DIRECT_FOMC_REFERENCE",ref="2023-06-14T18:00:00Z")
        self.assertEqual(candidate(r,a,FED)["reference_utc"],"2023-06-14T18:30:00Z")
    def test_gdp_same_clock(self):
        r=row("840010018","gdp-sales-qq","2023.01.26 15:30:00",cur="USD",src=BEA)
        a=row("840010007","gross-domestic-product-qq","2023.01.26 15:30:00",cur="USD",src=BEA,ident="2",kind="DIRECT_BEA_REFERENCE",ref="2023-01-26T13:30:00Z")
        self.assertEqual(candidate(r,a,BEA)["reference_utc"],"2023-01-26T13:30:00Z")
        r["server_time"]="2023.01.26 14:30:00"
        self.assertIsNone(candidate(r,a,BEA))
    def test_nonexact_wrong_identity_and_bad_offset(self):
        r,a=ecb()
        self.assertIsNone(candidate(dict(r,time_mode_code="1"),a,ECB))
        self.assertIsNone(candidate(dict(r,event_id="123"),a,ECB))
        self.assertIsNone(candidate(dict(r,server_time="2023.07.27 17:45:00"),a,ECB))
    def test_tampered_frozen_input(self):
        with self.assertRaises(ValueError):
            validate_frozen(b"tampered",b"tampered")
