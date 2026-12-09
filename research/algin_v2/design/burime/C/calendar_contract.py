"""Offline reference only, not an operational provider or trading authorization."""
from datetime import datetime, timedelta, timezone

D = timedelta(minutes=10)
def utc(s):
    if isinstance(s, str):
        s = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if not isinstance(s, datetime) or s.utcoffset() != timedelta(0):
        raise ValueError("Explicit UTC required")
    return s.astimezone(timezone.utc)

def iso(t):
    return t.isoformat().replace("+00:00", "Z")

def merge(intervals):
    """Union of half-open intervals, including touching intervals."""
    out = []
    for a,b in sorted((utc(a),utc(b)) for a,b in intervals):
        if not a < b: raise ValueError("Invalid interval")
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(b,out[-1][1]))
        else:
            out.append((a,b))
    return out

def window(t):
    t=utc(t)
    return t-D,t+D

def contains(intervals,t):
    t=utc(t)
    return any(a<=t<b for a,b in intervals)

def known_windows(revisions, decision):
    """Only explicitly verified schedule revisions observed by decision.
    Latest version per identity wins; conflicting simultaneous versions fail.
    Actual release observations are never schedule evidence.
    Caller must independently attest coverage/completeness before clearance.
    Returns (merged_windows, uncertain_ids), never a trading permission.
    """
    t=utc(decision)
    latest={}
    for r in revisions:
        if r.get("currency") not in ("EUR","USD") or r.get("importance")!="HIGH":
            continue
        if r.get("kind") not in ("scheduled","tentative","date_only","cancelled"):
            continue
        if r.get("known_at_utc") is None: continue
        k=utc(r["known_at_utc"])
        if k>t: continue
        i=r["value_id"]
        if i in latest and k==latest[i][0] and latest[i][1]!=r:
            raise ValueError("Conflicting simultaneous revisions")
        if i not in latest or k>latest[i][0]:
            latest[i]=(k,r)
    windows=[]; unknown=set()
    for i,(known_at,r) in latest.items():
        if r.get("verified") is not True or not r.get("evidence_id"):
            unknown.add(i); continue
        if r["kind"]=="cancelled": continue
        if r["kind"]!="scheduled" or not r.get("scheduled_utc"):
            unknown.add(i); continue
        if known_at > utc(r["scheduled_utc"]):
            unknown.add(i); continue
        windows.append(window(r["scheduled_utc"]))
    return merge(windows), sorted(unknown)
