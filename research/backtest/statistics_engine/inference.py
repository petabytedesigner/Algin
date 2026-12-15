"""Dependence-aware resampling of modeled R, not account-capital simulation."""
from datetime import timedelta
import numpy as np
from .metrics import fail

def _week(t):
    return (t.date()-timedelta(days=t.weekday())).toordinal()//7

def overlapping_clusters(df):
    """Connected holding intervals incl. equal endpoints; upper bound only."""
    end=None;n=0
    for row in df.sort_values(["entry","recognized"],kind="stable").itertuples(index=False):
        if end is None or row.entry>end:n+=1;end=row.recognized
        else:end=max(end,row.recognized)
    return n

def calendar_blocks(frames,start,end):
    """Union of Monday UTC weeks linked by any trade's holding interval.
    All weeks in declared scope, incl. zero-entry weeks; no split of overlapping
    held trades across week boundaries, no claim of statistical independence.
    """
    if start>=end or any(t.utcoffset() is None or t.utcoffset().total_seconds()!=0 for t in (start,end)):
        fail("RESAMPLE_SCOPE")
    lo=_week(start);hi=_week(end-timedelta(microseconds=1))
    reach=list(range(hi-lo+1))
    for df in frames:
        for t in df.itertuples(index=False):
            if not (start<=t.entry<end and t.entry<=t.recognized<=end):
                fail("RESAMPLE_TRADE_SCOPE")
            a=_week(t.entry)-lo;b=min(hi,_week(t.recognized))-lo
            if a<0 or a>=len(reach) or b<a:fail("RESAMPLE_TRADE_SCOPE")
            reach[a]=max(reach[a],b)
    output=[];wk=0;index={}
    while wk<len(reach):
        begin=wk;last=reach[wk]
        while wk<=last:
            last=max(last,reach[wk]);index[wk+lo]=len(output);wk+=1
        output.append((begin+lo,last+lo))
    packed=[]
    for df in frames:
        blocks=[[] for _ in output]
        # Preserve ledger order within each block, including ties.
        for t in df.sort_values("recognized",kind="stable").itertuples(index=False):
            if t.known:
                if not np.isfinite(t.net_r):fail("INVALID_RESAMPLE_R")
                blocks[index[_week(t.entry)]].append(float(t.net_r))
        packed.append([np.asarray(x,dtype=np.float64) for x in blocks])
    return output,packed

def _config(seed,draws,confidence):
    if (type(seed) is not int or seed<0 or type(draws) is not int or not 100<=draws<=50000
        or not 0<confidence<1):fail("RESAMPLE_CONFIG")
    return np.random.default_rng(seed)

def _interval(values,confidence):
    if not values:return None
    alpha=(1-confidence)/2
    a,b=np.quantile(values,[alpha,1-alpha])
    return [float(a),float(b)]

def r_path_stats(r):
    peak=0.;total=0.;max_dd=0.;streak=best=0
    for x in r:
        total+=x;peak=max(peak,total);max_dd=max(max_dd,peak-total)
        streak=streak+1 if x<0 else 0;best=max(best,streak)
    return max_dd,best,total

def infer(df,start,end,*,seed,draws,confidence):
    rng=_config(seed,draws,confidence)
    scopes,(blocks,)=calendar_blocks([df],start,end)
    n=len(blocks);nonempty=sum(len(b)>0 for b in blocks)
    out={"method":"MERGED_UTC_CALENDAR_WEEK_BLOCKS","seed":seed,"draws_requested":draws,"confidence":confidence,
         "blocks":n,"nonempty_blocks":nonempty,"holding_interval_clusters":overlapping_clusters(df),
         "independence_verified":False,"unknown_closed":int((df["known"]!=True).sum()),
         "conditional_known_subset":True,"nav_monte_carlo":False,"bootstrap":None,"monte_carlo":None}
    if nonempty<2:
        out["status"]="INSUFFICIENT_BLOCKS";return out
    counts=np.array([len(b) for b in blocks]);sums=np.array([b.sum() for b in blocks])
    wins=np.array([(b>0).sum() for b in blocks]);profits=np.array([b[b>0].sum() for b in blocks])
    losses=np.array([-b[b<0].sum() for b in blocks])
    means=[];wrs=[];pfs=[];empty=0;undefined_pf=0;dd=[];ls=[]
    for j in range(draws):
        idx=rng.integers(0,n,size=n);count=counts[idx].sum()
        if count:
            means.append(float(sums[idx].sum()/count));wrs.append(float(wins[idx].sum()/count))
            neg=losses[idx].sum()
            if neg>0:pfs.append(float(profits[idx].sum()/neg))
            else:undefined_pf+=1
        else:empty+=1
        order=rng.permutation(n)
        # Absolute cumulative fixed-initial-risk R drawdown, no fabricated NAV.
        d,s,_=r_path_stats(x for k in order for x in blocks[k])
        dd.append(d);ls.append(s)
    out["bootstrap"]={"expectancy_r_ci":_interval(means,confidence),"win_rate_ci":_interval(wrs,confidence),
        "pf_ci":_interval(pfs,confidence) if not undefined_pf else None,
        "undefined_pf_draws":undefined_pf,"empty_draws":empty,"valid_draws":len(means)}
    out["monte_carlo"]={"model":"PERMUTE_BLOCKS_WITHOUT_REPLACEMENT","unit":"R_NOT_NAV_PERCENT",
        "drawdown_r_interval":_interval(dd,confidence),"drawdown_r_p95":float(np.quantile(dd,.95)),
        "longest_loss_streak_p95":float(np.quantile(ls,.95)),"max_simulated_drawdown_r":max(dd)}
    out["status"]="CONDITIONAL_DESCRIPTIVE_ONLY"
    return out

def compare(base,variant,start,end,*,seed,draws,confidence,equivalence_r,min_nonempty_blocks):
    """Joint calendar resampling: same sampled opportunity periods, not same rows.
    Positive delta means higher net expectancy; not a strategy approval.
    """
    rng=_config(seed,draws,confidence)
    if equivalence_r<0 or type(min_nonempty_blocks) is not int or min_nonempty_blocks<2:
        fail("COMPARISON_CONFIG")
    scope,(a,b)=calendar_blocks([base,variant],start,end)
    n=len(scope)
    out={"method":"PAIRED_CALENDAR_BLOCK_BOOTSTRAP","blocks":n,"seed":seed,"draws_requested":draws,
         "confidence":confidence,"equivalence_r":equivalence_r,"decision":"INSUFFICIENT_EVIDENCE",
         "delta_expectancy_r":None,"delta_ci":None,"valid_draws":0,"empty_draws":0}
    counts=[np.array([len(x) for x in blocks]) for blocks in (a,b)]
    totals=[np.array([x.sum() for x in blocks]) for blocks in (a,b)]
    if not counts[0].sum() or not counts[1].sum():return out
    out["delta_expectancy_r"]=float(totals[1].sum()/counts[1].sum()-totals[0].sum()/counts[0].sum())
    if (min(sum(x>0 for x in c) for c in counts)<min_nonempty_blocks or
        any((df["known"]!=True).any() for df in (base,variant))):return out
    diffs=[]
    for _ in range(draws):
        idx=rng.integers(0,n,size=n)
        k=[c[idx].sum() for c in counts]
        if min(k)==0:out["empty_draws"]+=1;continue
        diffs.append(float(totals[1][idx].sum()/k[1]-totals[0][idx].sum()/k[0]))
    out["valid_draws"]=len(diffs);ci=_interval(diffs,confidence);out["delta_ci"]=ci
    # No selection if materially many undefined bootstrap draws.
    if ci is None or len(diffs)<.95*draws:return out
    lo,hi=ci;e=equivalence_r
    if lo>e:out["decision"]="IMPROVEMENT"
    elif hi<-e:out["decision"]="DEGRADATION"
    elif lo>=-e and hi<=e:out["decision"]="NEUTRAL"
    return out
