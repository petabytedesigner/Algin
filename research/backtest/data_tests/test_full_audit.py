from datetime import timedelta
import pytest
from data_pipeline import full_audit as a
from data_pipeline.oanda_mba import IngestError,parse_time,nominal_week_open

def test_exact_grid_and_pinned_provenance():
    assert len(a.expected_paths())==440
    assert "snapshots/v1/USD_JPY/2026/M15.parquet" in a.expected_paths()
    a.verify_provenance({"workflow_run_id":"49404535527","code_sha":a.RUNS["49404535527"],"kind":"DIRECT_GET"},"GBP_USD",2020)
    with pytest.raises(IngestError,match="UNAPPROVED_ACQUISITION_RUN"):
        a.verify_provenance({"workflow_run_id":"66","code_sha":"0"*40,"kind":"DIRECT_GET"},"GBP_USD",2020)
    with pytest.raises(IngestError,match="PILOT_PROVENANCE_MISMATCH"):
        a.verify_provenance({"workflow_run_id":"49403732784","code_sha":a.RUNS["49403732784"],"kind":"VERIFIED_PILOT_REUSE"},"GBP_USD",2020)

def test_global_missing_internal_and_edges():
    lo=parse_time("2019-01-02T12:00:00Z","M15")
    q=timedelta(minutes=15)
    ledger=a.GapLedger(lo,lo+q*8,"M15")
    for i in (1,2,5,6): ledger.add(lo+i*q)
    r=ledger.finish()
    assert r["requested_slots"]==8 and r["received"]==4
    assert r["missing_nominal_week_open"]==4 and r["missing_nominal_week_closed"]==0
    assert r["missing_open_internal"]==2 and r["missing_open_outside_observed_coverage"]==2
    assert r["gap_run_histogram"]=={"1":2,"2-4":1,"5-12":0,"13+":0}
    assert r["longest_nominal_open_slots_in_gap"]==2

def test_absence_entire_range_is_edge_not_fabricated():
    lo=parse_time("2019-01-02T12:00:00Z","M5")
    r=a.GapLedger(lo,lo+timedelta(hours=1),"M5").finish()
    assert r["missing_open_outside_observed_coverage"]==12 and r["missing_open_internal"]==0
    assert r["received"]==0

def test_weekend_not_classified_open_and_duplicates_blocked():
    lo=parse_time("2024-01-06T12:00:00Z","M15")
    q=timedelta(minutes=15)
    ledger=a.GapLedger(lo,lo+q*4,"M15")
    ledger.add(lo)
    with pytest.raises(IngestError,match="CROSS_SHARD_DUPLICATE_OR_REVERSED"): ledger.add(lo)
    r=ledger.finish()
    assert r["missing_nominal_week_closed"]==3 and r["missing_nominal_week_open"]==0
    assert r["received_outside_nominal_week"]==1
