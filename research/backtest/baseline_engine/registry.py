"""One explicitly authorized development baseline bundle, SQLite append-only.
Reuses E's transactional table / hash / finish methods without opening E's
synthetic registry or allowing validation/final / parameter experiments.
"""
from datetime import datetime,timezone
import json,re
from collections import Counter
from ..statistics_engine.experiments import Registry,digest,ZERO_HASH,OUTCOMES
from ..data_pipeline.diagnose_pilot import require
from .authorization import TRIAL,validate

def manifest(m):
    require(set(m)=={"trial_id","authorization","authorization_sha256","code_sha","data_commit",
                     "input_signatures_sha256","environment_sha256","hypothesis","workflow_run_id","run_attempt"},
            "BASELINE_REGISTRY_FIELDS")
    require(m["trial_id"]==TRIAL and validate(m["authorization"])==m["authorization"] and
            digest(m["authorization"])==m["authorization_sha256"],"BASELINE_REGISTRY_AUTH")
    require(all(re.fullmatch(r"[0-9a-f]{64}",m[k]) for k in ("authorization_sha256","input_signatures_sha256","environment_sha256"))
            and all(re.fullmatch(r"[0-9a-f]{40}",m[k]) for k in ("code_sha","data_commit")) and
            re.fullmatch(r"[0-9]+",m["workflow_run_id"]) and re.fullmatch(r"[0-9]+",m["run_attempt"])
            and m["hypothesis"]=="MEASURE_FROZEN_V1_R0_AND_SIGNAL_ONLY_WITHOUT_TUNING",
            "BASELINE_REGISTRY_PROVENANCE")
    return m

class BaselineRegistry(Registry):
    def _read(self):
        prev=ZERO_HASH;n=0;trials={}
        for seq,t,event,raw,previous,h in self._rows():
            p=json.loads(raw)
            require(seq==n and previous==prev and digest([seq,t,event,p,previous])==h and t==TRIAL,
                    "BASELINE_REGISTRY_HASH")
            if event=="REGISTER":
                require(not trials,"BASELINE_REGISTRY_DUPLICATE")
                trials[t]={"manifest":manifest(p["manifest"]),"registered_at":p["at"],"result":None}
            elif event=="RESULT":
                require(t in trials and trials[t]["result"] is None and p["outcome"] in OUTCOMES,
                        "BASELINE_REGISTRY_ORPHAN")
                trials[t]["result"]=p
            else:require(False,"BASELINE_REGISTRY_EVENT")
            prev=h;n+=1
        return n,prev,trials
    def register(self,m):
        m=manifest(m)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            n,prev,trials=self._read()
            require(not trials,"BASELINE_TRIAL_ALREADY_REGISTERED")
            h=self._append(n,prev,TRIAL,"REGISTER",{"at":datetime.now(timezone.utc).isoformat(),"manifest":m})
            self.db.execute("COMMIT");return h
        except Exception:
            self.db.execute("ROLLBACK");raise
    def audit(self,*,expected_count=None,expected_head=None):
        n,head,trials=self._read()
        require((expected_count is None or n==expected_count) and (expected_head is None or head==expected_head),
                "BASELINE_REGISTRY_ANCHOR")
        outcomes=Counter(x["result"]["outcome"] if x["result"] else "REGISTERED" for x in trials.values())
        return {"journal_rows":n,"sha256":head,"registered_trials":len(trials),"outcomes":dict(outcomes),
                "historical_trials":len(trials),"mode":"F_DEVELOPMENT_BASELINE_BUNDLE"}
