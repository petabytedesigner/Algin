import json
import pytest
from data_pipeline.request_gate import EXPECTED, authorized

def request(**kw):
    return json.dumps({**EXPECTED,"request_id":"pilot1",**kw}).encode()

def test_requires_new_request():
    r=request()
    assert not authorized(None,None)
    assert not authorized(r,r)
    assert authorized(r,None)
    assert authorized(request(request_id="pilot2"),r)

@pytest.mark.parametrize("kw",[
    {"owner_confirmed_storage":False},{"owner_confirmed_storage":1},
    {"destination":"petabytedesigner/Algin"},{"instrument":"USD_JPY"},
    {"granularities":["M15"]},{"request_id":"../bad"},{"schema_version":True},
    {"unrecognized":"value"}
])
def test_fail_closed_request(kw):
    with pytest.raises(ValueError,match="INVALID_PILOT_REQUEST"):
        authorized(request(**kw),None)

def test_reject_unchanged_request_id():
    first=request()
    with pytest.raises(ValueError,match="PILOT_REQUEST_ID_REUSED"):
        authorized(first+b"\n",first)
