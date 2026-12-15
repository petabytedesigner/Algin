"""F development-only mounted data. No arbitrary holdout scope."""
from datetime import datetime,timezone
from pathlib import Path
from ..data_pipeline.bulk import scope,validate_gran
from ..data_pipeline.full_audit import DATA_COMMIT,verify_provenance,GapLedger
from ..data_pipeline.full_gap_probe import check_repo
from ..data_pipeline.diagnose_pilot import require,read_json
from ..data_pipeline.oanda_mba import INSTRUMENTS
from ..integration_engine.inputs import Dataset,Series

YEARS=tuple(range(2016,2022))
START=datetime(2016,1,1,tzinfo=timezone.utc)
END=datetime(2022,1,1,tzinfo=timezone.utc)

def load_development(repo):
    """Full continuous development scope; no invented pre-2016 warmup."""
    repo=Path(repo);check_repo(repo);series={};signatures={};annual={}
    for pair in INSTRUMENTS:
        rows=[];annual[pair]={}
        for year in YEARS:
            root=repo/"snapshots"/"v1"/pair/str(year)
            m=read_json(root/"manifest.json")
            require(all(m.get(k)==v for k,v in scope(pair,year).items()),"BASELINE_MANIFEST_SCOPE")
            verify_provenance(m["provenance"],pair,year)
            part,stats=validate_gran(root,pair,year,"M15")
            require(stats==m["granularities"]["M15"],"BASELINE_MANIFEST_M15")
            # Late starts and empty shards remain absent; no artificial prices.
            a=datetime(year,1,1,tzinfo=timezone.utc);b=datetime(year+1,1,1,tzinfo=timezone.utc)
            gap=GapLedger(a,b,"M15")
            for r in part:gap.add(r["time"])
            coverage=gap.finish()
            require(coverage["received"]==stats["rows"] and
                    coverage["missing_nominal_week_open"]==stats["missing_nominal_open"] and
                    coverage["missing_open_outside_observed_coverage"]==stats["missing_outside_observed"],
                    "BASELINE_COVERAGE_RECONCILIATION")
            annual[pair][str(year)]={**coverage,"status":stats["status"]}
            signatures[f"{pair}:{year}"]={k:stats[k] for k in ("rows","sha256","logical_sha256","receipt_sha256")}
            rows.extend(part)
        require(len(rows)==sum(signatures[f"{pair}:{y}"]["rows"] for y in YEARS),"BASELINE_ROW_COUNT")
        series[pair]=Series(pair,[],rows)
    return Dataset(START,END,series,signatures,DATA_COMMIT),annual
