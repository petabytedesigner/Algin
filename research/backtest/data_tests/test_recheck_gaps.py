from datetime import timedelta
from data_tests.test_aggregate import make, series, START, candle
from data_pipeline.recheck_gaps import gap_runs, partial_samples, recheck_rows

def test_nominal_open_runs():
    rows=make([candle(START+timedelta(minutes=15)),candle(START+timedelta(minutes=45))],"M15").to_pylist()
    assert gap_runs(rows,START,START+timedelta(hours=1))==[
        (START,START+timedelta(minutes=15)),(START+timedelta(minutes=30),START+timedelta(minutes=45))]

def test_samples_earliest_per_month():
    raw=series(6)
    m5=make([raw[0],raw[2],raw[3]]).to_pylist()
    m15=make([candle(),candle(START+timedelta(minutes=15))],"M15").to_pylist()
    assert partial_samples(m5,m15)==[START]

def test_reprobe_no_changes_and_changes():
    rows=make(series(3)).to_pylist()
    end=START+timedelta(minutes=15)
    assert recheck_rows(rows,START,end,rows)["changed_overlap"]==0
    assert recheck_rows(rows,START,end,rows[:2])["missing_from_reprobe"]==1
    modified=rows[1].copy()
    modified["volume"]+=1
    assert recheck_rows(rows,START,end,[rows[0],modified,rows[2]])["changed_overlap"]==1
