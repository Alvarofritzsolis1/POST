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

def test_verified_payroll_defaults():
    from datetime import date
    from app.bne_defaults import ordinary_hours, salary_code
    assert ordinary_hours(date(2026,4,25)) == 44
    assert ordinary_hours(date(2026,4,26)) == 42
    assert ordinary_hours(date(2028,4,26)) == 40
    rows=[{"codigo":"S01","nombre":"Menor a $539.000"},{"codigo":"S02","nombre":"$539.000 a $600.000"}]
    assert salary_code(rows,553553)=="S02"
    assert salary_code(rows+[{"codigo":"S03","nombre":"$539.000 a $600.000"}],553553) is None
    assert salary_code([{"codigo":"S02","nombre":"Sin rango informado"}],553553) is None
