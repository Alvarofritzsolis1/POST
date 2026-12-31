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
    configured = client.put(ROOT + "/worksites/" + site, headers=headers, json={"address":"Calle QA 100","principal_company":"Constructora Pehuenche Limitada","expected_revision":0})
    assert configured.status_code == 200, configured.text
    linked = create_company(client, headers, site, "CT", "Empresa de prueba")
    with sessions.begin() as db:
        link = db.get(ContractorWorksite, linked["id"])
        company = db.get(Contractor, link.contractor_id)
        company.rut = "12345678-5"
        contractor_id = company.id
        db.add(ContractorDetails(contractor_id=company.id, values={
            "legal_representative": "Juan Pérez", "legal_representative_rut": "12345678-5",
            "address": "Av. Ejemplo 120", "email": "qa@example.cl",
            "phone": "+56 9 1234 5678", "specialty": "Carpintería",
            "worksites": {site: {"contract_start_date":"2026-10-01",
                                  "special_representative_name":"María González",
                                  "special_representative_rut":"11111111-1"}}}))
    response = client.get(ROOT + "/sources", params={"site_id": site})
    assert response.status_code == 200, response.text
    assert contractor_id in [row["id"] for row in response.json()["contractors"]]
    response = client.get(ROOT + "/defaults", params={"site_id": site, "contractor_id": contractor_id})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["name"] == "Empresa de prueba"
    assert data["representative_name"] == "Juan Pérez"
    assert data["specialty"] == "Carpintería"
    assert data["contract_start_date"] == "2026-10-01"
    assert data["special_name"] == "María González"
    registered = client.post(ROOT + "/pdf", headers=headers,
                             json={"site_id": site, "contractor_id": contractor_id, **data, "special_representative":"same"})
    assert registered.status_code == 200, registered.text[:500]
    assert registered.headers["content-type"].startswith("application/pdf")
    with fitz.open(stream=registered.content, filetype="pdf") as doc:
        assert len(doc) == 13
        assert all(abs(p.rect.width-595.28)<1 and abs(p.rect.height-841.89)<1 for p in doc)
        values = {w.field_name: w.field_value or "" for w in doc[0].widgets()}
        today = datetime.now(ZoneInfo("America/Santiago")).strftime("%d-%m-%Y")
        assert "Empresa de prueba" in doc[0].get_text()
        assert "01-10-2026" in doc[0].get_text()
        assert today not in doc[0].get_text()
        assert values["empresa_mutualidad"] == values["empresa_numero_trabajadores"] == ""
        for index in (2, 4, 5):
            assert today in doc[index].get_text()
        for i in range(1, 6):
            prefix = f"pts_{i:02d}_"
            page = doc[i + 5]
            assert all(x in page.get_text() for x in (data["representative_name"],data["representative_rut"],data["specialty"],today))
            assert {w.field_name: w.field_value or "" for w in page.widgets()} == {prefix + "procedimiento_manual":""}
        assert data["representative_name"] in doc[11].get_text()
        assert data["representative_rut"] in doc[11].get_text()
        assert today in doc[11].get_text()
        assessment = {w.field_name: w.field_value or "" for w in doc[11].widgets()}
        assert assessment["test_puntaje_manual"] == ""
        assert all(name.endswith("_manual") and not value for name, value in assessment.items())
        assert data["representative_name"] in doc[12].get_text()
        assert all(w.field_name.endswith("_manual") and not w.field_value for w in doc[12].widgets())
        assert not list(doc[3].widgets()) # explicit same representative; no manual designations remain
    new = client.post(ROOT + "/pdf", headers=headers,
                      json={"site_id": site, **data, "name": "Empresa nueva",
                            "representative_name": "Nueva Persona", "representative_rut": "11111111-1",
                            "contract_start_date":None,"special_representative":"manual","special_name":"","special_rut":""})
    assert new.status_code == 200, new.text[:500]
    with fitz.open(stream=new.content, filetype="pdf") as doc:
        assert "Empresa nueva" in doc[0].get_text()
        assert not next(w.field_value for w in doc[0].widgets() if w.field_name=="contrato_fecha_inicio")
        assert "Nueva Persona" in doc[6].get_text()
        assert "11111111-1" in doc[6].get_text()
        assert "Nueva Persona" in doc[12].get_text()
        assert {w.field_name for w in doc[3].widgets()} == {"representante_especial_nombre","representante_especial_rut"}
    assert client.post(ROOT + "/pdf", headers=headers,
                       json={"site_id": site,"contractor_id": contractor_id,**data,"name":"Otra empresa"}).status_code == 409
    assert client.post(ROOT + "/pdf", headers=headers,
                       json={"site_id": site, **data, "rut": "12345678-0"}).status_code == 422
    long_name="CONSTRUCTORA SERVICIOS INTEGRALES DE INGENIERÍA Y MONTAJES INDUSTRIALES DEL SUR LIMITADA"
    long_rep="MARÍA DEL CARMEN DE LOS ÁNGELES GONZÁLEZ FERNÁNDEZ"
    long_specialty="INSTALACIONES ELÉCTRICAS Y SISTEMAS DE BAJA TENSIÓN"
    long_pdf=client.post(ROOT+"/pdf",headers=headers,json={"site_id":site,**data,
        "name":long_name,"representative_name":long_rep,"specialty":long_specialty,
        "special_representative":"same","contract_start_date":None})
    assert long_pdf.status_code==200,long_pdf.text[:500]
    with fitz.open(stream=long_pdf.content,filetype="pdf") as doc:
        compact=lambda x:"".join(x.split())
        for i in (0,1,2,3,5): assert compact(long_name) in compact(doc[i].get_text()),i
        for i in range(13): assert compact(long_rep) in compact(doc[i].get_text()),i
        for i in range(6,11): assert compact(long_specialty) in compact(doc[i].get_text()),i
    other_site = sites[1]["id"]
    assert client.post(ROOT + "/pdf", headers=headers, json={"site_id":other_site,**data}).status_code == 422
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
    initial = client.get(ROOT+"/sources",params={"site_id":site_id}).json()["worksite_settings"]
    assert initial["id"] == site_id and initial["revision"] == 0
    assert client.get(ROOT+"/sources").json()["worksite_settings"] is None
    values = {"address":"Calle de prueba 123, Comuna Ejemplo", "principal_company":"Constructora Pehuenche Limitada",
              "principal_rut":"12345678-5", "expected_revision":0}
    saved = client.put(ROOT+"/worksites/"+site_id, headers=headers, json=values)
    assert saved.status_code == 200, saved.text
    assert saved.json()["revision"] == 1
    source = client.get(ROOT+"/sources",params={"site_id":site_id}).json()
    assert source["site_address"] == values["address"]
    assert source["worksite_settings"] == saved.json()
    assert not source["induction_issue"]
    other_source = client.get(ROOT+"/sources",params={"site_id":other_site}).json()
    assert other_source["site_address"] == ""
    assert other_source["worksite_settings"]["revision"] == 0
    assert client.put(ROOT+"/worksites/"+site_id,headers=headers,json=values).status_code == 409
    assert client.put(ROOT+"/worksites/"+other_site,headers=headers,
                      json={**values,"principal_rut":"12345678-0"}).status_code == 422
    data = dict(name="Empresa prueba",rut="12345678-5",representative_name="Representante QA",
                representative_rut="12345678-5",address="Av. Empresa 123",email="qa@example.cl",
                phone="+56 9 1234 5678",specialty="Carpintería")
    response = client.post(ROOT+"/pdf",headers=headers,json={"site_id":site_id,**data})
    assert response.status_code == 200, response.text[:500]
    with fitz.open(stream=response.content,filetype="pdf") as doc:
        assert values["address"] in doc[0].get_text()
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


def test_create_worksite_and_reuse_across_entire_document_catalog(env):
    from sqlalchemy import select
    from app.models import User
    from app.javiera_logic import DOCUMENTS
    from app.javiera_studio import document_fields, seed_content
    from app.javiera_studio_api import snapshot
    from app.javiera_v166_models import JavieraLocalDossier, JavieraLocalCompany

    client, sessions = env
    headers = login(client,"a@example.cl")
    client.get("/api/v1/ops/sites")
    new_settings = {"name":"Obra documental futura", "address":"Calle Nueva 321, Comuna Ejemplo",
                    "principal_company":"Constructora Pehuenche Limitada", "principal_rut":"12345678-5"}
    created = client.post(ROOT+"/worksites",headers=headers,json=new_settings)
    assert created.status_code == 201, created.text
    site_id = created.json()["id"]
    assert {r["id"]:r["name"] for r in client.get("/api/v1/ops/sites").json()}[site_id] == new_settings["name"]
    assert client.post(ROOT+"/worksites",headers=headers,json={**new_settings,"name":"OBRA DOCUMENTAL FUTURA"}).status_code == 409
    expected = {"site_address":new_settings["address"], "principal_company":new_settings["principal_company"],
                "principal_rut":new_settings["principal_rut"]}
    assert client.get(ROOT+"/sources",params={"site_id":site_id}).json()["site_context"] == expected
    assert client.get("/api/v1/javiera/v166/sources",params={"site_id":site_id}).json()["site_context"] == expected

    # Create a documentary dossier explicitly tied to the newly configured canonical site.
    base="/api/v1/javiera/v166"
    company=client.post(base+"/companies",headers=headers,json={"site_id":site_id,"origin":"new",
                         "name":"Empresa futura","rut":"11111111-1"}).json()
    person=client.post(base+"/people",headers=headers,json={"company_id":company["id"],"origin":"new",
                        "name":"Persona futura","rut":"12345678-5"}).json()
    record=client.post(base+"/dossiers",headers=headers,json={"site_id":site_id,"company_id":company["id"],
                       "person_id":person["id"],"relationship":"contractor","selected_codes":["labor_contract","transfer_addendum"],
                       "shared":{"role":"CARPINTERO"},"document_data":{}})
    assert record.status_code == 200,record.text
    with sessions.begin() as db:
        user=db.scalar(select(User).where(User.email=="a@example.cl"))
        dossier=db.get(JavieraLocalDossier,record.json()["id"])
        # An old company-level cached address must not replace the current central profile.
        firm_record=db.get(JavieraLocalCompany,company["id"])
        firm_record.details={**(firm_record.details or {}),"site_address":"Dirección antigua"}
        for code, *_ in DOCUMENTS:
            data=snapshot(db,user,dossier,code)
            assert data["site"]["name"] == new_settings["name"], code
            assert {k:data["extra"][k] for k in expected} == expected, code
            content=seed_content(code,data,activity="Montaje de moldajes")
            for key,value in {"site.name":new_settings["name"],"extra.site_address":new_settings["address"],
                              "extra.principal_company":new_settings["principal_company"],"extra.principal_rut":"12.345.678-5"}.items():
                if key in document_fields(code):
                    assert content.values[key] == value, (code,key,content.values[key])
        # A deliberate dossier-specific exception is not overwritten.
        dossier.shared={**(dossier.shared or {}),"extra":{"site_address":"Dirección específica autorizada"}}
        assert snapshot(db,user,dossier,"transfer_addendum")["extra"]["site_address"] == "Dirección específica autorizada"
    data=dict(name="Empresa futura",rut="11111111-1",representative_name="Persona futura",
              representative_rut="12345678-5",address="Av. Empresa 123",email="qa@example.cl",
              phone="+56 9 1234 5678",specialty="Carpintería")
    pdf=client.post(ROOT+"/pdf",headers=headers,json={"site_id":site_id,**data,"special_representative":"same"})
    assert pdf.status_code==200,pdf.text[:500]
    with fitz.open(stream=pdf.content,filetype="pdf") as doc:
        assert new_settings["name"] in doc[0].get_text()
        assert new_settings["address"] in doc[0].get_text()
    incompatible=client.put(ROOT+"/worksites/"+site_id,headers=headers,json={
        "address":new_settings["address"],"principal_company":"Otro mandante","expected_revision":1})
    assert incompatible.status_code==200,incompatible.text
    assert client.post(ROOT+"/pdf",headers=headers,json={"site_id":site_id,**data}).status_code==422
    cleared=client.put(ROOT+"/worksites/"+site_id,headers=headers,json={
        "address":"","principal_company":"","principal_rut":"","expected_revision":2})
    assert cleared.status_code==200,cleared.text
    assert client.post(ROOT+"/pdf",headers=headers,json={"site_id":site_id,**data}).status_code==422
    with sessions.begin() as db:
        user=db.scalar(select(User).where(User.email=="a@example.cl"))
        dossier=db.get(JavieraLocalDossier,record.json()["id"])
        dossier.shared={"role":"CARPINTERO"}
        firm_record=db.get(JavieraLocalCompany,company["id"])
        firm_record.details={"site_address":"Dirección antigua","principal_company":"Mandante antiguo"}
        for code,*_ in DOCUMENTS:
            ctx=snapshot(db,user,dossier,code)["extra"]
            assert ctx["site_address"]==ctx["principal_company"]==ctx["principal_rut"]=="",code
    address_only=client.put(ROOT+"/worksites/"+site_id,headers=headers,json={
        "address":new_settings["address"],"principal_company":"","expected_revision":3})
    assert address_only.status_code==200,address_only.text
    assert client.post(ROOT+"/pdf",headers=headers,json={"site_id":site_id,**data}).status_code==422
    assert client.get(ROOT+"/sources",params={"site_id":site_id}).json()["induction_issue"]
    login(client,"outside@example.cl")
    assert client.get(ROOT+"/sources",params={"site_id":site_id}).status_code==404
    assert client.get(base+"/sources",params={"site_id":site_id}).status_code==404
    assert all(row["id"] != site_id for row in client.get(ROOT+"/worksites").json())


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



def test_full_regulation_from_contractor_without_worker(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    site = client.get("/api/v1/ops/sites").json()[0]["id"]
    linked = create_company(client, headers, site, "CT", "Empresa QA Reglamento")
    with sessions.begin() as db:
        link = db.get(ContractorWorksite, linked["id"])
        company = db.get(Contractor, link.contractor_id)
        company.rut = "12345678-5"
        contractor_id = company.id
    payload = {"site_id": site, "contractor_id": contractor_id,
               "name": "Empresa QA Reglamento", "rut": "12.345.678-5",
               "specialty": "Carpintería", "address": "Calle Modelo 123",
               "email": "qa@example.cl", "administrator": "Organismo QA", "complaint_contact":"Persona designada QA",
               "other_measures":"Canal confidencial QA", "fewer_than_ten": True}
    route = ROOT + "/regulation/pdf"
    assert client.post(route, headers=headers, json={**payload, "fewer_than_ten":False}).status_code == 422
    assert client.post(route, headers=headers, json={**payload, "name":"Otra empresa"}).status_code == 409
    assert client.post(route, headers=headers, json={**payload, "site_id":"no-existe"}).status_code == 404
    assert client.post(route, headers=headers, json={**payload, "complaint_contact":""}).status_code == 422
    response = client.post(route, headers=headers, json=payload)
    assert response.status_code == 200, response.text[:500]
    from urllib.parse import unquote
    assert unquote(response.headers["content-disposition"]).endswith("Reglamento interno - Empresa QA Reglamento.pdf")
    with fitz.open(stream=response.content,filetype="pdf") as doc:
        assert len(doc)==109
        assert all(payload["name"] in p.get_text() for p in doc)
        assert payload["administrator"] in doc[0].get_text()
        assert doc[71].get_text().count(payload["complaint_contact"]) == 2
        assert all(abs(p.rect.width-595.28)<1 and abs(p.rect.height-841.89)<1 for p in doc)
    response = client.post(route, headers=headers, json={**payload, "contractor_id":None})
    assert response.status_code==200



def test_explicit_company_documents_are_archived_and_immutable(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    site = client.get("/api/v1/ops/sites").json()[0]["id"]
    configured = client.put(ROOT + "/worksites/" + site, headers=headers, json={
        "address":"Calle QA 100","principal_company":"Constructora Pehuenche Limitada","expected_revision":0})
    assert configured.status_code == 200, configured.text
    company = {"name":"Empresa documental QA","rut":"12345678-5"}
    selected = client.post("/api/v1/javiera/v166/companies", headers=headers, json={
        "site_id":site,"origin":"new",**company})
    assert selected.status_code == 200, selected.text
    company_id = selected.json()["id"]
    common = {"site_id":site,"documentary_company_id":company_id,**company,
              "specialty":"Carpintería","address":"Av. QA 123","email":"qa@example.cl"}
    generated = [
        client.post(ROOT+"/pdf",headers=headers,json={**common,"representative_name":"Juan Pérez",
                    "representative_rut":"11111111-1","phone":"+56 9 1234 5678"}),
        client.post(ROOT+"/regulation/pdf",headers=headers,json={**common,
                    "administrator":"Organismo QA","complaint_contact":"Persona designada QA","other_measures":"Canal confidencial QA","fewer_than_ten":True}),
    ]
    for response in generated:
        assert response.status_code==200,response.text[:500]
        ident=response.headers["X-Javiera-Issue-Id"]
        original=client.get("/api/v1/javiera/v166/issues/"+ident+"/pdf")
        assert original.status_code==200
        assert original.content==response.content
    history=client.get("/api/v1/javiera/v166/history").json()["issues"]
    saved={r["code"]:r for r in history if r["company_name"]==company["name"]}
    assert set(saved)=={"contractor_induction","company_regulation"}
    assert all(r["company_rut"]==company["rut"] and not r["person_name"] for r in saved.values())
    defaults = client.get(ROOT+"/defaults", headers=headers, params={"site_id":site,"documentary_company_id":company_id})
    assert defaults.status_code == 200, defaults.text
    assert defaults.json()["administrator"] == "Organismo QA"
    assert defaults.json()["complaint_contact"] == "Persona designada QA"
    assert defaults.json()["representative_name"] == "Juan Pérez"
    person = client.post("/api/v1/javiera/v166/people", headers=headers, json={
        "company_id":company_id,"origin":"new","name":"Persona de prueba","rut":"11111111-1"})
    assert person.status_code == 200, person.text
    dossier = client.post("/api/v1/javiera/v166/dossiers", headers=headers, json={
        "site_id":site,"company_id":company_id,"person_id":person.json()["id"],"relationship":"contractor",
        "selected_codes":["internal_rules_receipt"]})
    assert dossier.status_code == 200, dossier.text
    receipt = client.post("/api/v1/javiera/studio/dossiers/"+dossier.json()["id"]+"/drafts",
                          headers=headers,json={"code":"internal_rules_receipt","guided":True})
    assert receipt.status_code == 200, receipt.text
    values = receipt.json()["content"]["values"]
    assert values["extra.regulation_type"] == "RIHS"
    assert values["extra.regulation_reference"] == "Folio " + generated[1].headers["X-Javiera-Issue-Id"]
    assert not values["extra.regulation_effective_date"]  # do not invent a validity date
    assert client.post(ROOT+"/regulation/pdf",headers=headers,json={**common,
        "name":"Otra empresa","administrator":"Organismo QA","complaint_contact":"Persona designada QA","other_measures":"Canal confidencial QA","fewer_than_ten":True}).status_code==409
    login(client,"outside@example.cl")
    assert client.get("/api/v1/javiera/v166/issues/"+generated[0].headers["X-Javiera-Issue-Id"]+"/pdf").status_code==404
