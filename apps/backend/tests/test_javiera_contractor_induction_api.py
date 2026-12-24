"""Exercise the real HTTP wizard contract and organization/worksite isolation."""
from datetime import datetime
from zoneinfo import ZoneInfo

import fitz
from app.ops_models import Contractor, ContractorWorksite
from app.platform_models import ContractorDetails
from test_control_api import env, login, create_company

ROOT = "/api/v1/javiera/studio/contractor-induction"


def test_new_and_registered_induction(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    sites = client.get("/api/v1/ops/sites").json()
    site = sites[0]["id"]
    linked = create_company(client, headers, site, "CT", "Empresa de prueba")
    with sessions.begin() as db:
        link = db.get(ContractorWorksite, linked["id"])
        company = db.get(Contractor, link.contractor_id)
        company.rut = "12345678-5"
        contractor_id = company.id
        db.add(ContractorDetails(contractor_id=company.id, values={
            "legal_representative": "Juan Pérez", "legal_representative_rut": "12345678-5",
            "address": "Av. Ejemplo 120", "email": "qa@example.cl",
            "phone": "+56 9 1234 5678", "specialty": "Carpintería"}))
    response = client.get(ROOT + "/sources", params={"site_id": site})
    assert response.status_code == 200, response.text
    assert contractor_id in [row["id"] for row in response.json()["contractors"]]
    response = client.get(ROOT + "/defaults", params={"site_id": site, "contractor_id": contractor_id})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["name"] == "Empresa de prueba"
    assert data["representative_name"] == "Juan Pérez"
    assert data["specialty"] == "Carpintería"
    registered = client.post(ROOT + "/pdf", headers=headers,
                             json={"site_id": site, "contractor_id": contractor_id, **data})
    assert registered.status_code == 200, registered.text[:500]
    assert registered.headers["content-type"].startswith("application/pdf")
    with fitz.open(stream=registered.content, filetype="pdf") as doc:
        assert len(doc) == 13
        values = {w.field_name: w.field_value for w in doc[0].widgets()}
        assert values["empresa_nombre"] == "Empresa de prueba"
        assert values["contrato_fecha_inicio"] == datetime.now(ZoneInfo("America/Santiago")).strftime("%d-%m-%Y")
        assert values["empresa_mutualidad"] == values["empresa_numero_trabajadores"] == ""
        today = values["contrato_fecha_inicio"]
        day, month, year = today.split("-")
        for index, kind in [(2, "reglamento"), (4, "programa"), (5, "evaluacion")]:
            fields = {w.field_name: w.field_value for w in doc[index].widgets()}
            assert fields["fecha_recepcion_" + kind] == today
        for i in range(1, 6):
            prefix = f"pts_{i:02d}_"
            fields = {w.field_name: w.field_value for w in doc[i + 5].widgets()}
            assert fields[prefix + "trabajador_nombre"] == data["representative_name"]
            assert fields[prefix + "trabajador_rut"] == data["representative_rut"]
            assert fields[prefix + "especialidad"] == data["specialty"]
            assert (fields[prefix + "fecha_dia"], fields[prefix + "fecha_mes"],
                    fields[prefix + "fecha_anio_ultimo_digito"]) == (day, month, year[-1])
            assert fields[prefix + "procedimiento_manual"] == ""
        assessment = {w.field_name: w.field_value for w in doc[11].widgets()}
        assert assessment["test_nombre"] == data["representative_name"]
        assert assessment["test_rut"] == data["representative_rut"]
        assert assessment["test_fecha"] == today
        assert assessment["test_puntaje_manual"] == ""
        assert all(not value for key, value in assessment.items() if key.endswith("_manual"))
        last = {w.field_name: w.field_value for w in doc[12].widgets()}
        assert last["test_nombre"] == data["representative_name"]
        assert all(not value for key, value in last.items() if key.endswith("_manual"))
    new = client.post(ROOT + "/pdf", headers=headers,
                      json={"site_id": site, **data, "name": "Empresa nueva",
                            "representative_name": "Nueva Persona", "representative_rut": "11111111-1"})
    assert new.status_code == 200, new.text[:500]
    with fitz.open(stream=new.content, filetype="pdf") as doc:
        assert next(w.field_value for w in doc[0].widgets() if w.field_name=="empresa_nombre") == "Empresa nueva"
        fields = {w.field_name: w.field_value for w in doc[6].widgets()}
        assert fields["pts_01_trabajador_nombre"] == "Nueva Persona"
        assert fields["pts_01_trabajador_rut"] == "11111111-1"
        assert next(w.field_value for w in doc[12].widgets() if w.field_name == "test_nombre") == "Nueva Persona"
    assert client.post(ROOT + "/pdf", headers=headers,
                       json={"site_id": site,"contractor_id": contractor_id,**data,"name":"Otra empresa"}).status_code == 409
    assert client.post(ROOT + "/pdf", headers=headers,
                       json={"site_id": site, **data, "rut": "12345678-0"}).status_code == 422
    other_site = sites[1]["id"]
    assert client.get(ROOT + "/defaults", params={"site_id":other_site,"contractor_id":contractor_id}).status_code == 404
    outside = login(client, "outside@example.cl")
    assert client.get(ROOT + "/sources", params={"site_id":site}).status_code == 404
    assert client.post(ROOT + "/pdf", headers=outside, json={"site_id":site, **data}).status_code == 404


def test_worksite_defaults_configured_once_and_reused(env):
    from test_javiera_v166 import setup_dossier
    client, _ = env
    headers = login(client, "a@example.cl")
    # The fixture starts without worksites, just like a fresh organization.
    # Initialize the canonical operational catalog, then verify JAVIERA reads exactly it.
    operational = client.get("/api/v1/ops/sites")
    assert operational.status_code == 200, operational.text
    settings = client.get(ROOT + "/worksites")
    assert settings.status_code == 200, settings.text
    sites = settings.json()
    assert len(sites) >= 2
    assert {(row["id"], row["name"]) for row in sites} == {
        (row["id"], row["name"]) for row in operational.json()
    }
    site_id, other_site = sites[0]["id"], sites[1]["id"]
    values = {"address":"Calle de prueba 123, Comuna Ejemplo", "principal_company":"Mandante de prueba",
              "principal_rut":"12345678-5", "expected_revision":0}
    saved = client.put(ROOT+"/worksites/"+site_id, headers=headers, json=values)
    assert saved.status_code == 200, saved.text
    assert saved.json()["revision"] == 1
    assert client.get(ROOT+"/sources",params={"site_id":site_id}).json()["site_address"] == values["address"]
    assert client.get(ROOT+"/sources",params={"site_id":other_site}).json()["site_address"] == ""
    assert client.put(ROOT+"/worksites/"+site_id,headers=headers,json=values).status_code == 409
    assert client.put(ROOT+"/worksites/"+other_site,headers=headers,
                      json={**values,"principal_rut":"12345678-0"}).status_code == 422
    data = dict(name="Empresa prueba",rut="12345678-5",representative_name="Representante QA",
                representative_rut="12345678-5",address="Av. Empresa 123",email="qa@example.cl",
                phone="+56 9 1234 5678",specialty="Carpintería")
    response = client.post(ROOT+"/pdf",headers=headers,json={"site_id":site_id,**data})
    assert response.status_code == 200, response.text[:500]
    with fitz.open(stream=response.content,filetype="pdf") as doc:
        assert next(w.field_value for w in doc[0].widgets() if w.field_name=="obra_direccion") == values["address"]
    firm, person, dossier, _ = setup_dossier(client, headers)
    actual_site = client.get("/api/v1/ops/sites").json()[0]["id"]
    if actual_site != site_id:
        result = client.put(ROOT+"/worksites/"+actual_site,headers=headers,json=values)
        assert result.status_code == 200,result.text
    draft=client.post("/api/v1/javiera/studio/dossiers/"+dossier["id"]+"/drafts",
                      headers=headers,json={"code":"transfer_addendum","guided":True})
    assert draft.status_code == 200,draft.text
    fields=draft.json()["content"]["values"]
    assert fields["extra.site_address"] == values["address"]
    assert fields["extra.principal_company"] == values["principal_company"]
    # Documents use the canonical Chilean RUT format, independently of the input spelling.
    assert fields["extra.principal_rut"] == "12.345.678-5"
    outside = login(client,"outside@example.cl")
    assert client.put(ROOT+"/worksites/"+site_id,headers=outside,
                      json={**values,"expected_revision":1}).status_code == 404


def test_worksite_migration_id_fits_schema_and_upgrade_is_idempotent(env):
    from sqlalchemy import inspect
    from app.migrations import javiera_worksite_settings
    from app.platform_models import SchemaVersion
    _, sessions = env
    column = SchemaVersion.__table__.c.version
    assert len(javiera_worksite_settings.MIGRATION_ID) <= column.type.length
    with sessions.begin() as db:
        javiera_worksite_settings.upgrade(db.connection())
        javiera_worksite_settings.upgrade(db.connection())
        assert inspect(db.connection()).has_table("javiera_worksite_settings")
