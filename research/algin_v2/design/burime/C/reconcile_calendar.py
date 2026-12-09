"""Reproduce C deliverables from the pinned A4 consolidated Category 2 archive."""
import csv, io, json, hashlib, zipfile, sys
from collections import Counter
from pathlib import Path
from calendar_contract import utc, iso, merge, window

PIN="8b74ada28a63c5148ba667dbad6d6dcff9cc27cf18ba693a8a3af58b3e1f695e"
START,END=map(utc,["2023-01-01T00:00:00Z","2026-11-01T00:00:00Z"])
INNER_START,INNER_END=map(utc,["2023-01-04T00:00:00Z","2026-10-30T00:00:00Z"])
def sha(b):return hashlib.sha256(b).hexdigest()
def write_json(p,x):p.write_text(json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2)+"\n")
def write_csv(p,header,rows):
    with p.open("w",newline="") as f:
        w=csv.writer(f);w.writerow(header);w.writerows(rows)
def clip(intervals,a,b):
    return merge((max(x,a),min(y,b)) for x,y in intervals if max(x,a)<min(y,b))
def minute(a,b):
    s=(b-a).total_seconds()
    assert s%60==0
    return int(s//60)
def main(archive,out):
    out.mkdir(parents=True,exist_ok=True)
    raw=archive.read_bytes();assert sha(raw)==PIN
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.testzip() is None
        m=json.loads(z.read("manifest_sha256.json"))
        assert len(z.namelist())==len(set(z.namelist()))
        assert set(m)==set(z.namelist())-{"manifest_sha256.json"}
        assert all(sha(z.read(k))==v for k,v in m.items())
        read=lambda k: z.read(k).decode("utf-8")
        ledger=[json.loads(l) for l in read("data/original_ledger.jsonl").splitlines()]
        review=list(csv.DictReader(io.StringIO(read("data/review_398.csv"))))
        highresearch=[json.loads(l) for l in read("data/high_research.jsonl").splitlines()]
        expected=json.loads(read("data/summary.json"))
    by={r["value_id"]:r for r in ledger}; rv={r["value_id"]:r for r in review}; hr={r["value_id"]:r for r in highresearch}
    high={k:r for k,r in by.items() if r["importance_code"]=="3"}
    assert len(ledger)==len(by)==26518 and len(review)==len(rv)==398 and len(highresearch)==len(hr)==len(high)==2490
    assert set(high)==set(hr);assert set(rv)=={k for k,r in high.items() if r["retrospective_timing_policy"]!="REFERENCE_CLOCK_RETROSPECTIVE"}
    assert all(r["source_currency"] in ("EUR","USD") for r in ledger)
    checked={k:0 for k in expected}; checked.update(total=len(ledger),high=len(high),review=len(review),
        original_reference=sum(r["retrospective_timing_policy"]=="REFERENCE_CLOCK_RETROSPECTIVE" for r in high.values()),
        with_candidate=sum(bool(r["original_utc_candidate"] or r["proposed_utc"]) for r in highresearch),
        without_candidate=sum(not(r["original_utc_candidate"] or r["proposed_utc"]) for r in highresearch),
        date_only=sum(r["time_mode_code"]=="1" for r in high.values()),
        new_candidate=sum(bool(r["proposed_utc"]) and not r["original_utc_candidate"] for r in highresearch),
        review_status_counts=dict(Counter(r["status"] for r in review)),
        strict_permitted=sum(r["historical_news_filter_permitted"] is True for r in highresearch))
    assert checked==expected
    proposals=[]; events=[]; windows=[]; uncertainty=[]; sensitivity=[]
    for i,r in high.items():
        h=hr[i]; v=rv.get(i)
        assert h["server_time"]==r["server_time"] and h["currency"]==r["source_currency"] and h["event"]==r["event_name"]
        assert h["original_utc_candidate"]==r["normalized_utc_candidate"] and h["date_only"]==(r["time_mode_code"]=="1")
        assert h["research_only"] is True and h["historical_news_filter_permitted"] is False and h["actual_release_and_as_known_then_certified"] is False
        if v:
            assert h["review"]==v and v["event_id"]==r["event_id"] and v["event_code"]==r["event_code"] and v["original_server_time"]==r["server_time"]
            assert (v["original_utc_candidate"] or None)==r["normalized_utc_candidate"] and (v["proposed_utc"] or None)==h["proposed_utc"]
            if v["anchor_value_id"]:assert v["anchor_value_id"] in by
            if v["proposed_utc"]:
                assert v["source_url"]; utc(v["proposed_utc"])
                proposals.append([i,r["event_id"],r["source_currency"],r["event_name"],r["server_time"],v["original_utc_candidate"],v["proposed_utc"],v["status"],v["source_url"],v["additional_source"],v["anchor_value_id"],v["notes"],"minute candidate; retrospective link only; accuracy and as-of not certified"])
        if r["normalized_utc_candidate"]:assert r["source_sha256"] or r["ff_page_sha256"]
        clocks=h["reference_clocks_utc"]; candidate_windows=merge(window(t) for t in clocks)
        if h["date_only"]:assert not clocks and not h["proposed_utc"]
        assert [[iso(a),iso(b)] for a,b in candidate_windows]==h["reference_windows_10m"]
        modeled=merge(window(t) for t in set(clocks+r["modeled_event_times_utc"]))
        assert [[iso(a),iso(b)] for a,b in modeled]==h["sensitivity_windows_10m"]
        uncertain=merge([tuple(map(utc,h["original_modeled_envelope_utc"])),*candidate_windows,*modeled]) if v or not clocks else []
        windows.extend(candidate_windows); sensitivity.extend(modeled);uncertainty.extend(uncertain)
        events.append(dict(value_id=i,event_id=r["event_id"],event_code=r["event_code"],currency=r["source_currency"],event=r["event_name"],server_time=r["server_time"],time_mode_code=r["time_mode_code"],date_only=h["date_only"],tentative=False,scheduled_utc_certified=None,actual_utc_certified=None,known_at_utc=None,scheduled_candidate_utc=h["proposed_utc"] if v and v["status"] in {"AUCTION_CLOSE_SCHEDULE_CANDIDATE","OFFICIAL_SCHEDULE_REFERENCE","SCHEDULE_INFERENCE_CANDIDATE","OFFICIAL_AUCTION_CLOSE_REFERENCE"} else None,original_candidate_utc=h["original_utc_candidate"],proposed_utc=h["proposed_utc"],reference_clocks_utc=clocks,reference_kind=r["reference_kind"],normalization_status=r["normalization_status"],review_status=h["review_status"],source_url=r["source"],source_sha256=r["source_sha256"],ff_event_id=r["ff_event_id"],ff_family_id=r["ff_family_id"],ff_page_sha256=r["ff_page_sha256"],review=v,accuracy="UTC minute candidate; actual and pre-event evidence not certified",candidate_windows_half_open=[[iso(a),iso(b)] for a,b in candidate_windows],uncertainty_intervals_half_open=[[iso(a),iso(b)] for a,b in uncertain],strict_permitted=False))
    assert len(proposals)==274 and len(events)==2490
    write_csv(out/"C2_corrections.csv",["value_id","event_id","currency","event","server_time","original_candidate","proposal_utc","status","source_url","additional_source","anchor_value_id","notes","accuracy"],proposals)
    (out/"C2_calendar_v1.jsonl").write_text("".join(json.dumps(e,ensure_ascii=False,sort_keys=True)+"\n" for e in events))
    write_csv(out/"C2_time_modes.csv",["importance_scope","time_mode_code","rows"],[(scope,key,n) for scope,rows in [("all",ledger),("HIGH",list(high.values()))] for key,n in sorted(Counter(r["time_mode_code"] for r in rows).items())])
    w=clip(windows,INNER_START,INNER_END);u=clip(uncertainty,INNER_START,INNER_END);s=clip(sensitivity,INNER_START,INNER_END)
    for name,vals in [("candidate",w),("uncertain",u),("sensitivity",s)]:
        write_csv(out/f"C3_{name}_merged.csv",["start_inclusive_utc","end_exclusive_utc"],[(iso(a),iso(b)) for a,b in vals])
    # Disjoint partition; possible event uncertainty takes priority over modeled reference windows.
    bounds=sorted({START,END,INNER_START,INNER_END,*[t for p in w+u for t in p]})
    p=[];i=j=0
    for a,b in zip(bounds,bounds[1:]):
        while i<len(w) and w[i][1]<=a:i+=1
        while j<len(u) and u[j][1]<=a:j+=1
        if a<INNER_START or a>=INNER_END:label="EXCLUDED_OUTSIDE_RESEARCH_SCOPE"
        elif j<len(u) and u[j][0]<=a<u[j][1]:label="UNCERTAIN_EVENT_TIMING"
        elif i<len(w) and w[i][0]<=a<w[i][1]:label="RETROSPECTIVE_CANDIDATE_WINDOW"
        else:label="NO_MODELED_EVENT_BUT_COVERAGE_UNATTESTED"
        if p and p[-1][2]==label:p[-1]=(p[-1][0],b,label)
        else:p.append((a,b,label))
    tally=Counter()
    for a,b,l in p:tally[l]+=minute(a,b)
    assert sum(tally.values())==minute(START,END)
    write_csv(out/"C4_partition.csv",["start_inclusive_utc","end_exclusive_utc","research_class","minutes","strict_status"],[(iso(a),iso(b),l,minute(a,b),"EXCLUDED" if l.startswith("EXCLUDED") else "UNKNOWN") for a,b,l in p])
    result=dict(archive_sha256=PIN,manifest_entries=len(m),counts=checked,event_definitions_all=len({r["event_id"] for r in ledger}),event_definitions_high=len({r["event_id"] for r in high.values()}),currencies_all=dict(Counter(r["source_currency"] for r in ledger)),currencies_high=dict(Counter(r["source_currency"] for r in high.values())),original_candidates=sum(bool(r["normalized_utc_candidate"]) for r in high.values()),proposals=len(proposals),proposals_existing_candidate=sum(bool(r[5]) for r in proposals),proposal_same_as_original=sum(r[5]==r[6] for r in proposals),asof_certified=0,actual_certified=0,scheduled_certified=0,strict_covered_minutes=0,strict_unknown_minutes=minute(INNER_START,INNER_END),strict_excluded_minutes=tally["EXCLUDED_OUTSIDE_RESEARCH_SCOPE"],target_minutes=minute(START,END),research_partition=dict(tally),merged_counts={"candidate":len(w),"uncertain":len(u),"sensitivity":len(s)},candidate_union_minutes=sum(minute(a,b) for a,b in w),uncertainty_union_minutes=sum(minute(a,b) for a,b in u),sensitivity_union_minutes=sum(minute(a,b) for a,b in s),research_interior=[iso(INNER_START),iso(INNER_END)],target=[iso(START),iso(END)])
    write_json(out/"C1_C4_summary.json",result)
    print(json.dumps(result,indent=2,sort_keys=True))
if __name__=="__main__": main(Path(sys.argv[1]),Path(sys.argv[2]))
