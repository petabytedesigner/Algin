import numpy as np
from data_pipeline import conversion_coverage as c

def test_exact_route_masks_and_no_fallback():
    masks={p:np.ones(3,dtype=bool) for p in c.INSTRUMENTS}
    masks["EUR_USD"][1]=False
    masks["USD_JPY"][2]=False
    usd=c.analyze(masks,"USD",{2016:slice(None)})
    assert usd["EUR_JPY"]["total"]["missing_pnl_conversion"]==1
    assert usd["EUR_JPY"]["total"]["missing_margin_conversion"]==1
    assert usd["EUR_JPY"]["total"]["missing_any_required_conversion"]==2
    assert usd["USD_JPY"]["total"]["missing_any_required_conversion"]==0
    eur=c.analyze(masks,"EUR",{2016:slice(None)})
    assert eur["GBP_USD"]["total"]["missing_any_required_conversion"]==1
    assert eur["GBP_JPY"]["pnl_route"]==["EUR_JPY"]
