from app.network_bne_api import BNE_TRANSITIONS, BNE_STAGES, TrackingInput
from app.network_models import NetworkBneTracking
from pydantic import ValidationError
import pytest

def test_tracking_stage_guards():
    assert "entered" not in BNE_TRANSITIONS["received"]
    assert BNE_TRANSITIONS["entered"] == set()
    assert "entered" in BNE_TRANSITIONS["documents"]
    assert set(BNE_TRANSITIONS) == set(BNE_STAGES)

def test_tracking_payload():
    assert TrackingInput(revision=0,stage="received").note == ""
    with pytest.raises(ValidationError):
        TrackingInput(revision=-1,stage="received")
    with pytest.raises(ValidationError):
        TrackingInput(revision=0,stage="signed")
    with pytest.raises(ValidationError):
        TrackingInput(revision=0,stage="received",note="a"*1001)

def test_tracking_scope_unique_constraint():
    constraints = NetworkBneTracking.__table__.constraints
    assert any(c.name == "uq_bne_tracking_revision" for c in constraints)


def test_document_payload_identity_format_and_size():
    from app.network_bne_api import decode_bne_document
    from fastapi import HTTPException
    import base64
    data={"id":8,"idPersona":9,"extension":"pdf","archivo":base64.b64encode(b"%PDF-1.7\n").decode()}
    assert decode_bne_document(data,8,9)==(b"%PDF-1.7\n","application/pdf","pdf")
    for patch in ({"idPersona":10},{"id":7},{"extension":"html"},{"archivo":"@@@"},{"archivo":base64.b64encode(b"<html>").decode()}):
        with pytest.raises(HTTPException):
            decode_bne_document({**data,**patch},8,9)
