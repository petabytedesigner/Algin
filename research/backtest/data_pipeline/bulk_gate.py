"""Fresh authorized bounded bulk request; no secrets in CI gate."""
import json
import os
import re
from pathlib import Path
from .bulk import BRANCH,CUTOFF,INSTRUMENTS,bounds
from .request_gate import git

REQUEST="research/backtest/requests/bulk-v1.json"
BASE={"schema_version":1,"owner_confirmed_storage":True,"source":"OANDA_PRACTICE_V20_GET",
      "destination":"petabytedesigner/Data","cutoff_exclusive":CUTOFF,"granularities":["M15","M5"]}
def matrix(raw,prior):
    if raw is None or raw==prior:
        return []
    req=json.loads(raw)
    if not isinstance(req,dict) or set(req)!=set(BASE)|{"request_id","shards"} or any(req[k]!=v for k,v in BASE.items()):
        raise ValueError("INVALID_BULK_REQUEST")
    if req["owner_confirmed_storage"] is not True or type(req["schema_version"]) is not int:
        raise ValueError("INVALID_BULK_REQUEST")
    if not isinstance(req["request_id"],str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",req["request_id"]):
        raise ValueError("INVALID_BULK_ID")
    if prior is not None and json.loads(prior)["request_id"]==req["request_id"]:
        raise ValueError("BULK_ID_REUSED")
    shards=req["shards"]
    if not isinstance(shards,list) or not 1<=len(shards)<=88:
        raise ValueError("INVALID_BATCH_SIZE")
    seen=set()
    for shard in shards:
        if not isinstance(shard,dict) or set(shard)!={"instrument","year"} or shard["instrument"] not in INSTRUMENTS:
            raise ValueError("INVALID_SHARD")
        bounds(shard["year"])
        key=shard["instrument"],shard["year"]
        if key in seen:
            raise ValueError("DUPLICATE_SHARD")
        seen.add(key)
    # Small targeted batches or the exact frozen full baseline grid only.
    if len(shards)>11 and seen!={(instrument,year) for instrument in INSTRUMENTS for year in range(2016,2027)}:
        raise ValueError("FULL_GRID_REQUIRED")
    return shards

def main():
    path=Path(REQUEST)
    shards=[]
    if path.is_file() and not path.is_symlink() and os.environ.get("GITHUB_REPOSITORY")=="petabytedesigner/Algin" and os.environ.get("GITHUB_REF")==BRANCH and os.environ.get("GITHUB_EVENT_NAME")=="push" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1":
        before=os.environ.get("PUSH_BEFORE","")
        if not re.fullmatch(r"[0-9a-f]{40}",before):
            raise ValueError("INVALID_PUSH_BASE")
        git("cat-file","-e",before+"^{commit}")
        prior=git("show",before+":"+REQUEST) if git("ls-tree",before,"--",REQUEST) else None
        shards=matrix(path.read_bytes(),prior)
    with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as f:
        f.write("requested="+str(bool(shards)).lower()+"\n")
        f.write("matrix="+json.dumps({"include":shards or [{"instrument":"EUR_USD","year":2016}]},separators=(",",":"))+"\n")
    print("Authorized shard count:",len(shards))
if __name__=="__main__":
    main()
