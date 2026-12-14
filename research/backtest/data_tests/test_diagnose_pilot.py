import pytest
from datetime import timedelta
from data_tests.test_aggregate import make, series, START, candle
from data_pipeline.diagnose_pilot import categorize_groups, open_missing_runs, check_pages
from data_pipeline.oanda_mba import IngestError

def test_partial_observed_equal_is_diagnostic_only():
    raw = series(3)
    direct = candle()
    direct["volume"] = 24
    r = categorize_groups(make([raw[0],raw[2]]).to_pylist(),make([direct],"M15").to_pylist())
    assert r["counts"]["partial_group"] == 1
    assert r["counts"]["partial_observed_exact"] == 1
    assert r["counts"]["missing_m5_inside_partial"] == 1
    assert r["missing_positions"] == {"first":0,"middle":1,"last":0}
    assert r["partial_volume_comparison"]["equal"] == 1

def test_partial_observed_volume_discrepancy():
    direct = candle()
    direct["volume"] = 1
    r = categorize_groups(make(series(2)).to_pylist(),make([direct],"M15").to_pylist())
    assert r["counts"]["partial_observed_mismatch"] == 1
    assert r["partial_volume_comparison"]["direct_lt_observed"] == 1
    assert r["partial_mismatch_by_field"]["volume"] == 1

def test_full_groups_and_missing_direct():
    direct = candle()
    direct["volume"] = 36
    r = categorize_groups(make(series(6)).to_pylist(),make([direct,candle(START+timedelta(minutes=30))],"M15").to_pylist())
    assert r["counts"]["full_exact"] == 1
    assert r["counts"]["m5_group_without_direct_m15"] == 1
    assert r["counts"]["direct_without_any_m5"] == 1

def test_missing_runs_never_impute():
    rows = make([series(4)[i] for i in (0,3)]).to_pylist()
    r=open_missing_runs(rows,"M5",START,START+timedelta(minutes=25))
    assert r["internal_missing_nominal_open"] == 2
    assert r["outside_observed_missing_nominal_open"] == 1
    assert r["longest_nominal_open_missing_run_slots"] == 2
    assert r["run_length_histogram"]["2-4"] == 1
    assert r["holiday_and_tradeability_verified"] is False

def test_page_receipt_count_validation():
    rows=make([candle()]).to_pylist()
    page={"source":"OANDA_PRACTICE_V20_GET","instrument":"EUR_USD",
          "granularity":"M5","price":"MBA","smooth":False,"include_first":True,
          "units":1,"schema_version":1,"sha256":"0"*64,"bytes":100,
          "rows":1,"from":"2019-01-01T00:00:00Z","to_exclusive":"2019-01-01T00:05:00Z"}
    receipt={"max_window_slots":4000,"pages_fetched":1,"pages_reused":0,"pages":[page]}
    r=check_pages(rows,receipt,"M5",START,START+timedelta(minutes=5))
    assert r["rows"]==1 and not r["raw_response_hash_recomputed"]
    page["rows"]=2
    with pytest.raises(IngestError,match="PAGE_ROW_COUNT_MISMATCH"):
        check_pages(rows,receipt,"M5",START,START+timedelta(minutes=5))
