"""User's predeclared numeric targets; no historical PASS authority in E."""
def review(report,inference,*,min_year_trades,min_pair_trades,max_drawdown_pct):
    """Assess observed point targets, but never certify independent evidence.
    Support and drawdown thresholds must be supplied (no hidden defaults).
    Missing years/pairs remain in denominator and are marked insufficient.
    """
    if (type(min_year_trades) is not int or min_year_trades<1 or
        type(min_pair_trades) is not int or min_pair_trades<1 or not 0<max_drawdown_pct<100):
        raise ValueError("PREDECLARED_SUPPORT_AND_DRAWDOWN_REQUIRED")
    s=report["summary"];b=report["breakdown"];dd=report["portfolio_drawdown"]
    def strata(field,min_count,target):
        groups=b[field]
        supported=[x for x in groups.values() if x["known"]>=min_count and not x["unknown"]]
        positive=sum(x["expectancy_r"]>0 for x in supported)
        fraction=positive/len(groups) if groups else None
        status=("INSUFFICIENT_SUPPORT" if not groups or len(supported)!=len(groups) else
                "MET_POINT_TARGET" if fraction>=target else "MISSED_POINT_TARGET")
        return {"status":status,"positive":positive,"supported":len(supported),"declared":len(groups),
                "positive_fraction_all_declared":fraction,"target":target}
    def target(v,t,op):
        return "INSUFFICIENT_SUPPORT" if v is None else "MET_POINT_TARGET" if op(v,t) else "MISSED_POINT_TARGET"
    import operator
    pf=s["net_pf"]
    results={"known_trades":target(s["known"],300,operator.ge),
        "expectancy":target(s["expectancy_r"],.15,operator.gt),
        "profit_factor":("INSUFFICIENT_SUPPORT" if pf["status"]!="FINITE" else target(pf["value"],1.2,operator.gt)),
        "positive_years":strata("year",min_year_trades,.7),"positive_pairs":strata("pair",min_pair_trades,.6),
        "observed_drawdown":target(dd["max_observed_drawdown_pct"],max_drawdown_pct,operator.le),
        "independent_trades":"NOT_VERIFIED",
        "holding_clusters_upper_bound":inference["holding_interval_clusters"],
        "interval_support":inference.get("bootstrap"),
        "cost_stress":"NOT_EVALUATED","independent_final":"NOT_AUTHORIZED"}
    return {"status":"NOT_CERTIFIED_PHASE_E","criteria":results,
            "coverage_verified":False,"performance_acceptance":False}
