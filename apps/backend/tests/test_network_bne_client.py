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

def test_contact_and_catalog_bounds():
    from app.bne_defaults import has_contact, salary_code, normalize
    assert has_contact("Correo: a@b.cl")
    assert has_contact("Llamar +56 9 1234 5678")
    assert not has_contact("Moldaje de 3 niveles, jornada de 42 horas")
    assert salary_code([{"codigo":"S14","nombre":"$2.260.001 o más"}],2260001)=="S14"
    assert normalize(" Jornada Completa ")=="jornada completa"

def test_draft_fields_are_bounded():
    from app.network_bne_api import DraftInput
    with pytest.raises(ValidationError):
        DraftInput.model_validate({"version":1,"draft_revision":0,"fields":{str(i):"x" for i in range(19)}})

def test_production_transport_blocks_offer_operations(monkeypatch):
    def unexpected(*args,**kwargs):
        raise AssertionError("Production offer must never reach the network")
    monkeypatch.setattr(bne,"HTTPSConnection",unexpected)
    monkeypatch.setattr(bne.time,"sleep",lambda _:None)
    with pytest.raises(bne.BneError) as e:
        bne._request("POST",bne.O+"/ofertas/v2",{},environment="PRODUCTION")
    assert e.value.status==403

def test_connection_identity_requires_matching_rut():
    from app.network_bne_connections import identity
    class MockClient:
        def call(self,method,path):
            assert method=="GET"
            if "busqueda-rut" in path:
                return 200,{"idEmpresario":123,"rut":"76123456-7","razonSocial":"Empresa QA"},"qa"
            return 200,{"idEmpresario":123,"rut":"99999999-9"},"qa"
    with pytest.raises(bne.BneError):
        identity(MockClient(),"76.123.456-7")

def test_web_connection_waf_diagnosis_is_safe():
    from app.network_bne_connections import safe_error
    result=safe_error(bne.BneError(403,"qa-correlation",waf=True))
    assert result.status_code==502
    assert "firewall" in result.detail
    assert "qa-correlation" in result.detail

@pytest.mark.parametrize("lookup,summary",[
    ({"idEmpresario":"350068","rut":"78.561.172-1","razonSocial":"GALANT SPA"},{"rut":"785611721"}),
    ({"idEmpresario":350068,"razonSocial":"GALANT SPA"},{"id":"350068","rut":"78561172-1"}),
])
def test_identity_accepts_equivalent_serialization(lookup,summary):
    from app.network_bne_connections import identity
    class Client:
        def call(self,method,path):
            return 200,lookup if "busqueda-rut" in path else summary,"qa"
    assert identity(Client(),"78.561.172-1")== (350068,"78561172-1","GALANT SPA")

def test_identity_requires_rut_and_rejects_wrong_company():
    from app.network_bne_connections import identity,safe_error
    class Client:
        def call(self,method,path):
            return 200,{"idEmpresario":"350068","razonSocial":"GALANT SPA"} if "busqueda-rut" in path else {"idEmpresario":350068},"qa"
    with pytest.raises(bne.BneError) as exc:
        identity(Client(),"78.561.172-1")
    assert exc.value.reason=="rut_missing"
    assert "Resumen de empresa" in safe_error(exc.value).detail

def test_identity_reports_stage_on_transport_failure():
    from app.network_bne_connections import identity,safe_error
    class Client:
        def call(self,method,path):
            raise bne.BneError(502,"qa",reason="tls")
    with pytest.raises(bne.BneError) as exc:
        identity(Client(),"78.561.172-1")
    assert "TLS" in safe_error(exc.value).detail
    assert "Búsqueda por RUT" in safe_error(exc.value).detail

def test_worksite_geography_uses_confirmed_commune():
    from app.bne_worksite import region_map, location_hint
    assert len(region_map())==346
    assert location_hint("San Pedro de la Paz") == {"commune":"San Pedro de la Paz","region":"Biobío"}
    assert location_hint("Vilcún") == {"commune":"Vilcún","region":"La Araucanía"}
    assert location_hint("Concepción, Talcahuano") is None
    assert location_hint("Región del Maule") is None

def test_production_catalog_preview_does_not_allow_mutations(monkeypatch):
    class Reply:
        status=200
        def read(self,size): return b"[]"
    class Connection:
        def __init__(self,host,**kwargs): assert host=="api.bne.cl"
        def request(self,method,path,**kwargs):
            assert method=="GET"
            assert path==bne.CATALOGS["occupations"]
        def getresponse(self): return Reply()
        def close(self): pass
    monkeypatch.setattr(bne,"HTTPSConnection",Connection)
    monkeypatch.setattr(bne.time,"sleep",lambda _:None)
    assert bne._request("GET",bne.CATALOGS["occupations"],environment="PRODUCTION")[1]==[]
    with pytest.raises(bne.BneError):
        bne._request("PATCH",bne.O+"/ofertas/1/activar",{},environment="PRODUCTION")

def test_ambiguous_region_does_not_become_a_commune():
    from app.bne_worksite import location_hint
    assert location_hint("Los Lagos") is None
    assert location_hint("Comuna de Los Lagos")=={"commune":"Los Lagos","region":"Los Ríos"}

def test_explicit_requirement_conditions_and_manual_role():
    from types import SimpleNamespace
    from datetime import date
    from app.bne_defaults import requirement_conditions,manual_trade,managerial_level
    req=SimpleNamespace(description="Incorporación inmediata; contrato por obra o faena; 2 años de experiencia",title="Carpintería en interiores",specialty="Carpintería",start_date_pending=True,start_date=date(2026,12,9))
    result=requirement_conditions(req,date(2026,12,9))
    assert result["start"]=="2026-12-09"
    assert result["experience"]==2 and result["contract_kind"]=="obra"
    assert result["manual_trade"] and managerial_level("Ejecutivo")
    assert managerial_level("Administrativo")
    assert managerial_level("Personal administrativo")
    assert not managerial_level("Operario")
    assert not manual_trade("Carpintería","Supervisor de carpintería")
    req.description="Fecha por confirmar; no inicio inmediato; sin experiencia"
    result=requirement_conditions(req,date(2026,12,9))
    assert "start" not in result and result["experience"]==0
    req.start_date_pending=False
    req.start_date=date(2026,12,20)
    assert requirement_conditions(req)["start"]=="2026-12-20"

def test_ambiguous_conditions_do_not_guess():
    from types import SimpleNamespace
    from datetime import date
    from app.bne_defaults import requirement_conditions
    req=SimpleNamespace(description="Inicio 15/12/2026; inicio 20/12/2026; contrato indefinido; contrato plazo fijo; 2 años de experiencia; 3 años de experiencia",title="Pintor",specialty="Pintura",start_date_pending=True,start_date=date(2026,12,9))
    result=requirement_conditions(req,date(2026,12,9))
    assert not {"start","contract_kind","experience"}.intersection(result)

def test_bne_explicit_salary_and_experience_range():
    from types import SimpleNamespace
    from datetime import date
    from app.bne_defaults import requirement_conditions
    req=SimpleNamespace(description="Sueldo bruto mensual $650.000. 2 a 3 años de experiencia.\nInicio 15/12/2026.",title="Carpintero",specialty="Carpintería",start_date_pending=True,start_date=date(2026,12,9))
    result=requirement_conditions(req,date(2026,12,9))
    assert result["salary"]==650000
    assert result["start"]=="2026-12-15"
    assert "experience" not in result


def test_bne_employment_intent_is_required_and_internal():
    from datetime import date
    data=dict(version=1,draft_revision=0,confirmed=True,catalog_environment="PRODUCTION",
              salary_clp=600000,weekly_hours=42,tituloOferta="Carpintero",descripcionOferta="Carpintería en interiores",
              idOcupacion=1,idNivelCargo=1,experienciaRequerida=0,fechaInicioPublicacion=date(2026,12,11),
              idDiasPublicacion=1,idTipoContrato=1,idTipoJornada=1,codigoRangoSalarial="S02",
              fechaIncorporacion=date(2026,12,11),idRegion=1,idComuna=1,numeroPuestos=1)
    for invalid in (None,"contractor",""):
        with pytest.raises(ValidationError):
            Offer.model_validate({**data,**({"search_kind":invalid} if invalid is not None else {})})
    for kind in ("plant","direct_worksite"):
        offer=Offer.model_validate({**data,"search_kind":kind})
        assert "search_kind" not in offer.model_dump(exclude={"search_kind"})


def test_real_offer_transport_is_scoped(monkeypatch):
    calls=[]
    class Reply:
        status=201
        def read(self,size): return b'{"idOferta":12,"codigoOferta":"real"}'
    class Connection:
        def __init__(self,host,**kwargs): assert host=="api.bne.cl"
        def request(self,method,path,**kwargs): calls.append((method,path))
        def getresponse(self): return Reply()
        def close(self): pass
    monkeypatch.setattr(bne,"HTTPSConnection",Connection)
    monkeypatch.setattr(bne.time,"sleep",lambda _:None)
    assert bne._request("POST",bne.O+"/ofertas/v2",{},environment="PRODUCTION",production_operations=True)[0]==201
    with pytest.raises(bne.BneError):
        bne._request("POST",bne.O+"/ofertas/otro",{},environment="PRODUCTION",production_operations=True)
    assert calls==[("POST",bne.O+"/ofertas/v2")]

def test_historical_environment_never_inferred_from_current_connection():
    from types import SimpleNamespace
    from app.network_bne_api import offer_environment
    assert offer_environment(SimpleNamespace(draft_data=None))=="TEST"
    assert offer_environment(SimpleNamespace(draft_data={"catalog_environment":"TEST"}))=="TEST"
    assert offer_environment(SimpleNamespace(draft_data={"catalog_environment":"PRODUCTION"}))=="PRODUCTION"


def test_rc9_http_500_preserves_correlation_without_raw_message(monkeypatch):
    calls=[]
    class Reply:
        status=500
        def getheader(self,key,default=None):
            return {"Content-Type":"application/json","X-Correlation-Id":"BNE-CASE-123"}.get(key,default)
        def read(self,size):
            assert size==16385
            return b'{"errorCode":"internal.error","message":"private@example.com"}'
    class Connection:
        def __init__(self,host,**kwargs):
            assert host=="api.bne.cl"
        def request(self,method,path,**kwargs):
            calls.append((method,path))
        def getresponse(self): return Reply()
        def close(self): pass
    monkeypatch.setattr(bne,"HTTPSConnection",Connection)
    monkeypatch.setattr(bne.time,"sleep",lambda _:None)
    with pytest.raises(bne.BneError) as result:
        bne._request("POST",bne.O+"/ofertas/v2",{},environment="PRODUCTION",production_operations=True)
    assert result.value.status==500
    assert result.value.correlation=="BNE-CASE-123"
    assert result.value.error_code=="internal.error"
    assert "private@example.com" not in str(result.value)
    assert calls==[("POST",bne.O+"/ofertas/v2")]


def test_rc9_malformed_error_still_preserves_status(monkeypatch):
    class Reply:
        status=500
        def getheader(self,key,default=None):
            return {"Content-Type":"application/json","X-Correlation-Id":"invalid header!"}.get(key,default)
        def read(self,size): return b'not json'
    class Connection:
        def __init__(self,*args,**kwargs): pass
        def request(self,*args,**kwargs): pass
        def getresponse(self): return Reply()
        def close(self): pass
    monkeypatch.setattr(bne,"HTTPSConnection",Connection)
    monkeypatch.setattr(bne.time,"sleep",lambda _:None)
    with pytest.raises(bne.BneError) as result:
        bne._request("POST",bne.O+"/ofertas/v2",{},environment="PRODUCTION",production_operations=True)
    assert result.value.status==500
    assert result.value.error_code is None
    assert result.value.correlation!="invalid header!"


def test_rc9_invalidate_only_current_connection(monkeypatch):
    from collections import OrderedDict
    from types import SimpleNamespace
    from app import network_bne_connections as connections
    cache=OrderedDict({("a","catalog1"):(999,[]),("a","catalog2"):(999,[]),("b","catalog1"):(999,[])})
    monkeypatch.setattr(connections,"_catalogs",cache)
    connections.invalidate_catalogs(SimpleNamespace(cache_key="a"))
    assert list(cache)==[("b","catalog1")]


def test_rc9_recovery_requires_explicit_external_confirmation():
    from app.network_bne_api import RecoveryInput
    valid={"draft_revision":2,"confirmation":"BNE_CONFIRMED_NOT_CREATED","support_reference":"BNE-1234"}
    assert RecoveryInput.model_validate(valid).draft_revision==2
    for invalid in ({**valid,"confirmation":"RETRY"},{**valid,"support_reference":""},{**valid,"support_reference":"a b"},{**valid,"draft_revision":-1}):
        with pytest.raises(ValidationError):
            RecoveryInput.model_validate(invalid)


def test_rc9_recovery_blocks_confirmed_or_inflight_offer(monkeypatch):
    from types import SimpleNamespace
    from fastapi import HTTPException
    from app import network_bne_api as api
    req=SimpleNamespace(state="published",search_outcome=None)
    monkeypatch.setattr(api,"lock_org",lambda *_:None)
    monkeypatch.setattr(api,"scoped",lambda *_:req)
    body=api.RecoveryInput(draft_revision=2,confirmation="BNE_CONFIRMED_NOT_CREATED",support_reference="BNE-1234")
    for state,offer,rev in [("sending",None,2),("uncertain","123",2),("uncertain",None,3)]:
        row=SimpleNamespace(state=state,offer_id=offer,offer_code=None,draft_data={"catalog_environment":"PRODUCTION"},draft_revision=rev)
        monkeypatch.setattr(api,"record",lambda *_:row)
        with pytest.raises(HTTPException) as result:
            api.recover_publication("rid",body,user=object(),db=object())
        assert result.value.status_code==409


def test_rc9_confirmed_absence_restores_editable_draft_without_post(monkeypatch):
    from types import SimpleNamespace
    from app import network_bne_api as api
    req=SimpleNamespace(state="published",search_outcome=None)
    row=SimpleNamespace(state="uncertain",offer_id=None,offer_code=None,
        draft_data={"catalog_environment":"PRODUCTION","tituloOferta":"Carpintería"},
        draft_revision=2,draft_requirement_version=1,http_status=500,
        correlation_id="BNE-500",updated_at=None,actor_id="previous")
    calls=[]
    class Client:
        def call(self,*args,**kwargs): raise AssertionError("Recovery must never send to BNE")
    client=Client()
    monkeypatch.setattr(api,"lock_org",lambda *_:None)
    monkeypatch.setattr(api,"scoped",lambda *_:req)
    monkeypatch.setattr(api,"record",lambda *_:row)
    monkeypatch.setattr(api,"ready",lambda *_:(client,123))
    monkeypatch.setattr(api.connections,"invalidate_catalogs",lambda c:calls.append(("invalidate",c)))
    monkeypatch.setattr(api,"event",lambda *args:calls.append(("audit",args[-2])))
    db=SimpleNamespace(commit=lambda:calls.append(("commit",)))
    user=SimpleNamespace(id="admin")
    body=api.RecoveryInput(draft_revision=2,confirmation="BNE_CONFIRMED_NOT_CREATED",support_reference="BNE-1234")
    result=api.recover_publication("rid",body,user=user,db=db)
    assert result["state"]=="rejected" and result["draft_revision"]==3
    assert result["correlation_id"]=="BNE-500"
    assert result["draft_data"]["tituloOferta"]=="Carpintería"
    assert calls[0]==("invalidate",client)
    assert calls[1][1]["previous_correlation_id"]=="BNE-500"
    assert calls[1][1]["support_reference"]=="BNE-1234"
    assert calls[2]==("commit",)


def test_rc10_diagnostic_checks_exact_submitted_ids_without_post():
    from app.network_bne_api import submitted_catalog_checks
    class Client:
        def catalog(self, key, region):
            if key == "communes":
                assert region == 13
                return [{"id": 13101, "nombre": "Santiago"}]
            if key == "occupations":
                return [{"id": 20, "nombre": "Carpintería"}]
            if key == "salary":
                return [{"codigo": "S03", "nombre": "Tramo"}]
            if key == "levels":
                raise bne.BneError(500)
            if key == "contracts":
                return [{"id": 3, "nombre": "A"}, {"id": 3, "nombre": "B"}]
            return [{"id": 13, "nombre": "Región"}]
        def call(self, *args, **kwargs):
            raise AssertionError("Diagnostic must not send a publication")
    draft = {"idRegion":"13", "idComuna":"13101", "idOcupacion":"99",
             "idNivelCargo":"1", "codigoRangoSalarial":"S03", "idTipoContrato":"3"}
    original = dict(draft)
    checks = {c["field"]:c for c in submitted_catalog_checks(Client(),draft)}
    assert len(checks) == 8
    assert checks["idOcupacion"]["status"] == "not_found"
    assert checks["idOcupacion"]["value"] == "99"
    assert checks["idNivelCargo"]["status"] == "unverified"
    assert checks["idTipoContrato"]["status"] == "ambiguous"
    assert checks["idDiasPublicacion"]["status"] == "missing"
    assert checks["idComuna"]["status"] == "valid"
    assert checks["codigoRangoSalarial"]["status"] == "valid"
    assert draft == original


def test_rc10_diagnostic_invalid_region_does_not_query_communes():
    from app.network_bne_api import submitted_catalog_checks
    class Client:
        def catalog(self, key, region):
            assert key != "communes"
            return []
    checks = {c["field"]:c for c in submitted_catalog_checks(Client(),{"idComuna":"1","idRegion":"bad"})}
    assert checks["idComuna"]["status"] == "unverified"


def test_rc12_payload_same_day_has_future_time_and_matches_incorporation():
    from datetime import date, datetime
    from types import SimpleNamespace
    from app.network_bne_payload import build_offer_payload, payload_metadata, ZONE
    from app.network_bne_api import Offer
    body = Offer(version=1,draft_revision=0,catalog_environment="PRODUCTION",search_kind="plant",
        salary_clp=553553,weekly_hours=42,confirmed=True,tituloOferta=" Carpintero ",
        descripcionOferta="Carpintería en obra",idOcupacion=8034,idNivelCargo=5,
        experienciaRequerida=1,fechaInicioPublicacion=date(2026,12,15),idDiasPublicacion=5,
        idTipoContrato=1,idTipoJornada=9,codigoRangoSalarial="S02",
        fechaIncorporacion=date(2026,12,15),idRegion=384,idComuna=1326,numeroPuestos=2)
    now=datetime(2026,12,15,10,30,45,tzinfo=ZONE)
    payload=build_offer_payload(body,123,now)
    assert payload["fechaInicioPublicacion"]=="2026-12-15T10:32:00-03:00"
    assert datetime.fromisoformat(payload["fechaInicioPublicacion"]) > now
    assert payload["fechaInicioPublicacion"] == payload["fechaIncorporacion"]
    assert payload["idOcupacion"]==8034 and payload["idComuna"]==1326
    assert payload["numeroInvitaciones"]==20 and payload["mostrarSalario"] is True
    assert payload["tituloOferta"]=="Carpintero"
    assert "salary_clp" not in payload and "confirmed" not in payload
    assert payload["titulaciones"] == [] and "aceptaDiscapacidad" not in payload
    assert "descripcionOferta" not in payload_metadata(payload)
    assert payload_metadata(payload)["schema"]=="v2-rc12"
    with pytest.raises(ValueError):
        build_offer_payload(body,123,datetime(2026,12,15,23,59,tzinfo=ZONE))
    future=body.model_copy(update={"fechaInicioPublicacion":date(2026,12,16),"fechaIncorporacion":date(2026,12,17)})
    later=build_offer_payload(future,123,now)
    assert later["fechaInicioPublicacion"]=="2026-12-16T09:00:00-03:00"
    assert later["fechaIncorporacion"]=="2026-12-17T09:00:00-03:00"
