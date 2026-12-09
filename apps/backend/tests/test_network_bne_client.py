from app import network_bne as bne
from app.network_bne_api import Offer
from pydantic import ValidationError
import pytest

def test_bne_test_host_and_paths():
    assert bne.BASE == "https://test.api.bne.cl"
    assert bne.TOKEN == "/login-microservice/login/api/token"
    assert bne.CATALOGS["contracts"].endswith("esPracticaProfesional=false")

def test_unconfigured_org(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(bne,"settings",lambda:SimpleNamespace(bne_enabled=True,bne_org_id="a",bne_company_id=1,bne_consumer_key="test",bne_consumer_secret="fake"))
    assert bne.configured("a")
    assert not bne.configured("b")

def test_requires_explicit_confirmation():
    with pytest.raises(ValidationError):
        Offer.model_validate({"confirmed":False})
