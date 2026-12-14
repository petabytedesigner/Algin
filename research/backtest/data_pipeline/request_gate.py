"""Real pilot requires a new, owner-authorized fixed request on the research branch."""
import json
import os
import re
import subprocess
from pathlib import Path

REQUEST = "research/backtest/requests/pilot-2019.json"
EXPECTED={
    "schema_version":1,"owner_confirmed_storage":True,
    "instrument":"EUR_USD","from":"2019-01-01T00:00:00Z",
    "to_exclusive":"2020-01-01T00:00:00Z",
    "granularities":["M15","M5"],"destination":"petabytedesigner/Data"
}

def authorized(raw, prior):
    if raw is None or raw==prior:
        return False
    obj=json.loads(raw)
    if not isinstance(obj,dict) or set(obj)!=set(EXPECTED)|{"request_id"}:
        raise ValueError("INVALID_PILOT_REQUEST")
    if (type(obj["schema_version"]) is not int or obj["owner_confirmed_storage"] is not True
            or any(obj[k]!=v for k,v in EXPECTED.items())
            or not isinstance(obj["request_id"],str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",obj["request_id"])):
        raise ValueError("INVALID_PILOT_REQUEST")
    if prior is not None and json.loads(prior).get("request_id")==obj["request_id"]:
        raise ValueError("PILOT_REQUEST_ID_REUSED")
    return True

def git(*args):
    return subprocess.check_output(["git",*args],stderr=subprocess.DEVNULL)

def main():
    # Workflow runs from repository root. Reruns never repeat real GET or push.
    path=Path(REQUEST)
    go=False
    if (path.is_file() and not path.is_symlink()
            and os.environ.get("GITHUB_REPOSITORY")=="petabytedesigner/Algin"
            and os.environ.get("GITHUB_REF")=="refs/heads/research/algin-backtest-v1-2026-12-13"
            and os.environ.get("GITHUB_EVENT_NAME")=="push"
            and os.environ.get("GITHUB_RUN_ATTEMPT")=="1"):
        before=os.environ.get("PUSH_BEFORE","")
        if not re.fullmatch(r"[0-9a-f]{40}",before):
            raise ValueError("INVALID_PUSH_BASE")
        git("cat-file","-e",before+"^{commit}")
        prior=git("show",before+":"+REQUEST) if git("ls-tree",before,"--",REQUEST) else None
        go=authorized(path.read_bytes(),prior)
    with open(os.environ["GITHUB_OUTPUT"],"a",encoding="utf-8") as f:
        f.write("requested="+str(go).lower()+"\n")
    print("Real pilot request:", "AUTHORIZED" if go else "NOT_REQUESTED")

if __name__=="__main__":
    main()
