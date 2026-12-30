"""Minimize manual input only where the source is exact and verified."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.javiera_v166_models import JavieraLocalCompany, JavieraLocalIssue
from app.models import User
from test_control_api import env, login
from test_javiera_v166 import setup_dossier

STUDIO = "/api/v1/javiera/studio"
BASE = "/api/v1/javiera/v166"


def test_emergency_reused_between_roles_only_same_front(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    firm, _, dossier, _ = setup_dossier(client, headers)
    with sessions.begin() as db:
        company = db.get(JavieraLocalCompany, firm["id"])
        company.details = {"javiera_prevention_profiles": {"CARPINTERO": {
            "event.work_front": dossier["site_name"],
            "event.emergency_plan": "Plan de prueba, ruta y punto de encuentro confirmados",
            "event.hds_reference": "HDS exclusiva de carpintería",
        }}}
    path = STUDIO + "/dossiers/" + dossier["id"] + "/drafts"
    irl = client.post(path, headers=headers, json={"code": "irl", "role": "ELECTRICO", "guided": True}).json()
    assert irl["content"]["values"]["event.emergency_plan"].startswith("Plan de prueba")
    assert "event.emergency_plan" not in irl["status"]["missing_fields"]
    # Optional does not mean verified: do not borrow HDS data from another role.
    assert not irl["content"]["values"].get("event.hds_reference")
    assert "event.hds_reference" not in irl["status"]["missing_fields"]
    assert any("no acreditación de verificación" in w for w in irl["status"]["warnings"])
    with sessions.begin() as db:
        company = db.get(JavieraLocalCompany, firm["id"])
        company.details = {"javiera_prevention_profiles": {
            "CARPINTERO": {"event.work_front": dossier["site_name"], "event.emergency_plan": "Plan A"},
            "CERAMISTA": {"event.work_front": dossier["site_name"], "event.emergency_plan": "Plan B"},
        }}
    irl = client.post(path, headers=headers, json={"code": "irl", "role": "ELECTRICO", "guided": True}).json()
    # Conflicting plans cannot be reused and do not block preparation of a paper IRL.
    assert not irl["content"]["values"].get("event.emergency_plan")
    assert "event.emergency_plan" not in irl["status"]["missing_fields"]


def test_annex_uses_only_unique_exact_archived_contract(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    firm, person, dossier, payload = setup_dossier(client, headers)
    today = datetime.now(ZoneInfo("America/Santiago")).date()
    end = (today + timedelta(days=30)).isoformat()
    start = (today - timedelta(days=10)).isoformat()
    with sessions.begin() as db:
        user = db.scalar(select(User).where(User.email == "a@example.cl"))
        issue = JavieraLocalIssue(org_id=user.org_id, dossier_id=dossier["id"], code="labor_contract",
            dossier_revision=1, template_revision=1, snapshot={"content":{"values":{
                "employer.rut":"10.000.111-2", "worker.rut":"10.000.112-0",
                "event.date":start, "contract.start":start, "contract.end":end,
                "contract.kind":"plazo_fijo", "site.name":dossier["site_name"],
                "extra.site_address":"Dirección de origen QA",
            }}}, sha256="a"*64, storage_path="test-only", issued_by=user.id)
        # Read the real formatted fixture RUT rather than hardcoding its DV.
        from app.rut_format import format_rut
        issue.snapshot["content"]["values"].update({"employer.rut":format_rut(firm["rut"]), "worker.rut":format_rut(person["rut"])})
        db.add(issue)
        db.flush()
        folio = issue.id
    path = STUDIO + "/dossiers/" + dossier["id"] + "/drafts"
    extension = client.post(path, headers=headers, json={"code":"extension_addendum", "guided":True}).json()
    values = extension["content"]["values"]
    assert values["contract.original_ref"].endswith(folio)
    assert values["contract.end"] == end
    assert "contract.renewal_count" in extension["status"]["missing_fields"]  # no signed renewal history
    # New documentary company and person on another site; RUTs are unchanged.
    site = next(s["id"] for s in client.get("/api/v1/ops/sites").json() if s["id"] != payload["site_id"])
    target_firm = client.post(BASE+"/companies", headers=headers, json={
        "site_id":site,"origin":"new","name":firm["name"],"rut":firm["rut"]}).json()
    target_person = client.post(BASE+"/people", headers=headers, json={
        "company_id":target_firm["id"],"origin":"new","name":person["name"],"rut":person["rut"]}).json()
    target = client.post(BASE+"/dossiers",headers=headers,json={"site_id":site,"company_id":target_firm["id"],
        "person_id":target_person["id"],"relationship":"contractor","selected_codes":["transfer_addendum"],"shared":{"role":"CARPINTERO"}}).json()
    transfer = client.post(STUDIO+"/dossiers/"+target["id"]+"/drafts",headers=headers,json={"code":"transfer_addendum","guided":True}).json()
    values = transfer["content"]["values"]
    assert values["contract.original_ref"].endswith(folio)
    assert values["contract.origin"] == dossier["site_name"]+" · Dirección de origen QA"
    assert values["contract.transfer_date"] == today.isoformat()


def test_declaration_prefills_purpose_not_period_or_evidence(env):
    client, _ = env
    headers = login(client, "a@example.cl")
    firm, _, _, payload = setup_dossier(client, headers)
    target = client.post(BASE+"/dossiers",headers=headers,json={
        "site_id":payload["site_id"],"company_id":firm["id"],
        "relationship":"contractor","selected_codes":["sworn_declaration"]}).json()
    draft = client.post(STUDIO+"/dossiers/"+target["id"]+"/drafts",headers=headers,
                        json={"code":"sworn_declaration","guided":True}).json()
    assert draft["content"]["values"]["contract.declaration_reason"]
    assert {"extra.declaration_period","event.declaration_evidence"} <= set(draft["status"]["missing_fields"])
    assert not draft["status"]["can_issue"]


def test_contract_profile_never_uses_other_workers_terms_without_opt_in(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    firm, _, _, payload = setup_dossier(client, headers)
    with sessions.begin() as db:
        company = db.get(JavieraLocalCompany, firm["id"])
        company.details = {"javiera_contract_profiles": {"CARPINTERO": {
            "contract.kind": "indefinido", "contract.salary": "820000",
            "contract.hours": "42", "contract.service": "Funciones de carpintería acordadas",
            "contract.schedule": "Distribución de jornada acordada",
            "contract.payment_method": "Transferencia", "extra.payment_frequency": "Mensual",
            "contract.start": "2024-01-01", "extra.worker_address": "Dirección ajena",
        }}}
    from test_platform import rut
    person = client.post(BASE+"/people",headers=headers,json={"company_id":firm["id"],
        "origin":"new","name":"Segundo trabajador QA","rut":rut(10000115)}).json()
    record = client.post(BASE+"/dossiers",headers=headers,json={"site_id":payload["site_id"],
        "company_id":firm["id"],"person_id":person["id"],"relationship":"contractor",
        "selected_codes":["labor_contract"],"shared":{"role":"CARPINTERO","contract":{"salary":"900000"}}}).json()
    path=STUDIO+"/dossiers/"+record["id"]+"/drafts"
    plain=client.post(path,headers=headers,json={"code":"labor_contract","guided":True}).json()
    assert not plain["content"]["values"]["contract.service"]
    applied=client.post(path,headers=headers,json={"code":"labor_contract","guided":True,"use_contract_profile":True}).json()
    values=applied["content"]["values"]
    assert values["contract.service"] == "Funciones de carpintería acordadas"
    assert values["contract.salary"] == "900000"  # explicit personal agreement wins
    assert not values["contract.start"] and not values["extra.worker_address"]


def test_complete_contract_can_explicitly_save_role_profile(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    firm, _, dossier, _ = setup_dossier(client, headers)
    path=STUDIO+"/dossiers/"+dossier["id"]+"/drafts"
    draft=client.post(path,headers=headers,json={"code":"labor_contract","guided":True}).json()
    url=STUDIO+"/drafts/"+draft["id"]
    assert client.post(url+"/document-defaults",headers=headers,json={
        "expected_revision":draft["revision"],"save_role_profile":True}).status_code == 422
    values=draft["content"]["values"]
    from test_platform import rut
    values.update({
        "contract.kind":"indefinido","contract.service":"Instalación de estructuras de madera según planos.",
        "contract.schedule":"Lunes a viernes, distribución acordada de 42 horas semanales.",
        "contract.payment_method":"Transferencia","extra.payment_frequency":"Mensual",
        "extra.contract_city":"Concepción","extra.employer_address":"Calle QA 100",
        "extra.employer_commune":"Concepción","extra.site_address":"Obra QA 10",
        "extra.representative_name":"Representante sintético","extra.representative_rut":rut(10000117),
        "extra.worker_nationality":"Chilena","extra.worker_birthdate":"1990-01-01",
        "extra.worker_address":"Calle trabajador 10","extra.worker_commune":"Concepción",
    })
    saved=client.put(url,headers=headers,json={"expected_revision":draft["revision"],"content":draft["content"]}).json()
    assert saved["status"]["can_issue"],saved["status"]
    response=client.post(url+"/document-defaults",headers=headers,json={
        "expected_revision":saved["revision"],"save_role_profile":True})
    assert response.status_code==200,response.text
    with sessions() as db:
        profile=db.get(JavieraLocalCompany,firm["id"]).details["javiera_contract_profiles"]["CARPINTERO"]
        assert profile["contract.salary"]=="900000"
        assert not any(k in profile for k in ("contract.start","contract.end","extra.worker_address","worker.rut"))
