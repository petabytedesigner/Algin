"""Append-only experiment registry. Phase E authorizes synthetic runs only."""
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
import re
import sqlite3
from ..portfolio_engine.ledger import canon,ZERO_HASH
from .metrics import fail,stamp

SHA=re.compile(r"^[0-9a-f]{64}$")
COMMIT=re.compile(r"^[0-9a-f]{40}$")
KINDS=("BASELINE","SINGLE_FACTOR","PROFILE_BUNDLE","COMBINED_STRESS","RANDOM_CONTROL")
OUTCOMES=("COMPLETED","FAILED","ABORTED","BLOCKED")

def digest(x):return hashlib.sha256(canon(x)).hexdigest()

def manifest(m):
    needed={"trial_id","mode","split","kind","hypothesis","base_trial","code_sha","data_sha256",
            "environment_sha256","parameters","scope","statistics","protocol_sha256"}
    if set(m)!=needed:fail("TRIAL_MANIFEST_FIELDS")
    if not isinstance(m["trial_id"],str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}",m["trial_id"]):fail("TRIAL_ID")
    if m["mode"]!="SYNTHETIC_ENGINEERING" or m["split"]!="SYNTHETIC":
        # Other scopes require an explicit later, reviewed approval gate.
        fail("HISTORICAL_EXPERIMENT_NOT_AUTHORIZED_IN_PHASE_E")
    if m["kind"] not in KINDS or not isinstance(m["hypothesis"],str) or not m["hypothesis"].strip():
        fail("TRIAL_HYPOTHESIS")
    if not COMMIT.fullmatch(m["code_sha"]) or any(not SHA.fullmatch(m[k]) for k in
          ("data_sha256","environment_sha256","protocol_sha256")):fail("TRIAL_PROVENANCE")
    if not isinstance(m["parameters"],dict) or not m["parameters"] or not isinstance(m["scope"],dict):
        fail("TRIAL_PARAMETERS_SCOPE")
    scope=m["scope"]
    if set(scope)!={"from_utc","to_exclusive_utc","pairs","granularity"} or stamp(scope["from_utc"])>=stamp(scope["to_exclusive_utc"]):
        fail("TRIAL_SCOPE")
    from ..data_pipeline.oanda_mba import INSTRUMENTS
    if (not isinstance(scope["pairs"],list) or not scope["pairs"] or
         len(set(scope["pairs"]))!=len(scope["pairs"]) or not set(scope["pairs"])<=set(INSTRUMENTS) or scope["granularity"]!="M15"):
        fail("TRIAL_SCOPE")
    s=m["statistics"]
    if (set(s)!={"seed","draws","confidence","equivalence_r","min_nonempty_blocks"} or
        type(s["seed"]) is not int or s["seed"]<0 or type(s["draws"]) is not int or not 100<=s["draws"]<=50000
        or not 0<s["confidence"]<1 or s["equivalence_r"]<0 or type(s["min_nonempty_blocks"]) is not int
        or s["min_nonempty_blocks"]<2):fail("TRIAL_STAT_POLICY")
    if (m["kind"]=="BASELINE")!=(m["base_trial"] is None):fail("TRIAL_PARENT")
    canon(m)
    return m

class Registry:
    """SQLite transactions serialize registration and completion, no UPDATE/DELETE.
    Anchor exported head plus row count independently in private evidence.
    This guards accidents/tampering against an external anchor, not a privileged
    writer who can replace both registry and anchor.
    """
    def __init__(self,path):
        self.db=sqlite3.connect(path,timeout=30,isolation_level=None)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS journal(
             seq INTEGER PRIMARY KEY, trial TEXT NOT NULL, event TEXT NOT NULL,
             payload TEXT NOT NULL, previous TEXT NOT NULL, sha TEXT NOT NULL,
             UNIQUE(trial,event));
          CREATE TRIGGER IF NOT EXISTS no_update BEFORE UPDATE ON journal BEGIN
             SELECT RAISE(ABORT,'APPEND_ONLY'); END;
          CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON journal BEGIN
             SELECT RAISE(ABORT,'APPEND_ONLY'); END;
        """)
    def close(self):self.db.close()
    def _rows(self):
        return self.db.execute("SELECT seq,trial,event,payload,previous,sha FROM journal ORDER BY seq")
    def _read(self):
        prev=ZERO_HASH;n=0;trials={}
        for seq,t,event,raw,previous,h in self._rows():
            payload=json.loads(raw)
            if seq!=n or previous!=prev or digest([seq,t,event,payload,previous])!=h:fail("REGISTRY_HASH")
            if event=="REGISTER":
                if t in trials:fail("REGISTRY_DUPLICATE")
                trials[t]={"manifest":manifest(payload["manifest"]),"registered_at":payload["at"],"result":None}
            elif event=="RESULT":
                if t not in trials or trials[t]["result"] is not None:fail("REGISTRY_ORPHAN")
                trials[t]["result"]=payload
            else:fail("REGISTRY_EVENT")
            prev=h;n+=1
        return n,prev,trials
    def _append(self,n,prev,t,event,payload):
        h=digest([n,t,event,payload,prev])
        self.db.execute("INSERT INTO journal VALUES(?,?,?,?,?,?)",
             (n,t,event,canon(payload).decode("ascii"),prev,h))
        return h
    def register(self,m):
        m=manifest(m);t=m["trial_id"]
        self.db.execute("BEGIN IMMEDIATE")
        try:
            n,prev,trials=self._read()
            if t in trials:fail("TRIAL_ALREADY_REGISTERED")
            if m["base_trial"] is not None:
                parent=trials.get(m["base_trial"])
                if parent is None or not parent["result"] or parent["result"]["outcome"]!="COMPLETED":
                    fail("TRIAL_PARENT_NOT_COMPLETE")
                b=parent["manifest"]
                for k in ("data_sha256","environment_sha256","scope","statistics","protocol_sha256","mode","split"):
                    if m[k]!=b[k]:fail("TRIAL_NONCOMPARABLE_"+k.upper())
                keys=set(m["parameters"])|set(b["parameters"])
                changed=[k for k in keys if (k in m["parameters"])!=(k in b["parameters"]) or
                         m["parameters"].get(k)!=b["parameters"].get(k)]
                if m["kind"]=="SINGLE_FACTOR" and len(changed)!=1:fail("TRIAL_NOT_SINGLE_FACTOR")
                if m["kind"] in ("PROFILE_BUNDLE","COMBINED_STRESS") and not changed:fail("TRIAL_NO_CHANGE")
            payload={"at":datetime.now(timezone.utc).isoformat(),"manifest":m}
            h=self._append(n,prev,t,"REGISTER",payload)
            self.db.execute("COMMIT");return h
        except Exception:
            self.db.execute("ROLLBACK");raise
    def finish(self,t,outcome,*,evidence_sha256,note):
        if (outcome not in OUTCOMES or not isinstance(note,str) or not note.strip()
            or not isinstance(evidence_sha256,str) or not SHA.fullmatch(evidence_sha256)):
            fail("TRIAL_RESULT")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            n,prev,trials=self._read()
            if t not in trials or trials[t]["result"] is not None:fail("TRIAL_UNREGISTERED_OR_TERMINAL")
            h=self._append(n,prev,t,"RESULT",{"at":datetime.now(timezone.utc).isoformat(),"outcome":outcome,
                "evidence_sha256":evidence_sha256,"note":note})
            self.db.execute("COMMIT");return h
        except Exception:
            self.db.execute("ROLLBACK");raise
    def audit(self,*,expected_count=None,expected_head=None):
        # One coherent read even if another worker is adding a trial.
        n,head,trials=self._read()
        if (expected_count is not None and n!=expected_count) or (expected_head is not None and head!=expected_head):
            fail("REGISTRY_ANCHOR")
        counts=Counter(t["result"]["outcome"] if t["result"] else "REGISTERED" for t in trials.values())
        return {"journal_rows":n,"sha256":head,"registered_trials":len(trials),"outcomes":dict(counts),
                "historical_trials":0,"synthetic_trials":len(trials)}
