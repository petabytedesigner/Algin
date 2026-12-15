"""Explicit narrow F gate; no performance by default."""
from pathlib import Path
import json
from decimal import Decimal
from ..data_pipeline.diagnose_pilot import require
from ..data_pipeline.oanda_mba import INSTRUMENTS
from ..execution_engine.models import Costs
from ..portfolio_engine.rules import Profile,Limits,current_limits
from .inputs import START,END

TRIAL="F_BASELINE_V1_DEVELOPMENT_2016_2021"
STATISTICS={"seed":187,"draws":5000,"confidence":0.95}
LIMIT_MODES=("CURRENT_OANDA_SNAPSHOT_HYPOTHETICAL","SYNTHETIC_TEST")
COST_MODES=("BASE_MODEL","SPREAD_ONLY_DIAGNOSTIC")
SCOPE={"from_utc":START.isoformat(),"to_exclusive_utc":END.isoformat(),"granularity":"M15","pairs":list(INSTRUMENTS)}

def validate(doc):
    require(set(doc)=={"schema_version","status","trial_id","scope","cost_scenario","limits_provenance",
                     "publication","profile","account","management","statistics","news_used","validation_final_authorized"},
            "BASELINE_AUTH_FIELDS")
    require(doc["schema_version"]==1 and doc["status"]=="USER_APPROVED_F_DEVELOPMENT_ONLY" and
            doc["trial_id"]==TRIAL and doc["scope"]==SCOPE and doc["statistics"]==STATISTICS and
            doc["cost_scenario"] in COST_MODES and doc["limits_provenance"] in LIMIT_MODES and
            doc["publication"]=="PUBLIC_AGGREGATES_PRIVATE_EPHEMERAL" and doc["profile"]=="R0_REFERENCE" and
            doc["account"]=={"currency":"USD","initial_capital":"10000","synthetic":True} and
            doc["management"]=="FULL_SL_TP" and doc["news_used"] is False and
            doc["validation_final_authorized"] is False,"BASELINE_AUTH_NOT_APPROVED_OR_SCOPE")
    return doc

def configuration(path,metadata=None):
    require(Path(path).is_file() and not Path(path).is_symlink(),"BASELINE_EXPLICIT_AUTH_REQUIRED")
    doc=validate(json.loads(Path(path).read_text()))
    path=Path(__file__).resolve().parents[1]/"portfolio_account.json"
    a=json.loads(path.read_text())
    require(a["status"]=="CONFIRMED_BY_USER_FOR_HISTORICAL_SIMULATION_ONLY" and a["initial_capital"]=="10000"
            and a["currency"]=="USD" and a["real_account"] is False,"BASELINE_ACCOUNT")
    p=Profile.frozen(doc["profile"]);c=Costs.proposed(doc["cost_scenario"])
    if doc["limits_provenance"]=="CURRENT_OANDA_SNAPSHOT_HYPOTHETICAL":
        require(metadata is not None,"BASELINE_PRIVATE_METADATA_REQUIRED")
        limits=current_limits(metadata)
    else:
        require(metadata is None,"BASELINE_UNEXPECTED_METADATA")
        limits={pair:Limits.synthetic(pair) for pair in INSTRUMENTS}
    return doc,p,c,limits,Decimal(a["initial_capital"]),a["currency"]
