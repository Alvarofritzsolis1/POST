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
