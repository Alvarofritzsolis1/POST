"""Registered flow must use operational identities, not local history."""
from sqlalchemy import select
from app.ops_models import ContractorWorksite, Worker, WorkerAssignment
from test_control_api import env, login, create_company
from test_javiera_v166 import setup_dossier

BASE = "/api/v1/javiera/v166"
STUDIO = "/api/v1/javiera/studio"


def test_registered_flow_only_active_operational_roster(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    sites = client.get("/api/v1/ops/sites").json()
    site = sites[0]["id"]
    active = create_company(client, headers, site, "ACT", "Empresa activa")
    inactive = create_company(client, headers, site, "INA", "Empresa inactiva")
    setup_dossier(client, headers, "Empresa solo documental")
    with sessions.begin() as db:
        active_link = db.get(ContractorWorksite, active["id"])
        inactive_link = db.get(ContractorWorksite, inactive["id"])
        inactive_link.contract_status = "inactive"
        worker = Worker(org_id=active_link.org_id, name="Persona activa")
        excluded = Worker(org_id=active_link.org_id, name="Persona inactiva")
        db.add_all([worker, excluded])
        db.flush()
        worker_id, excluded_id, contractor_id = worker.id, excluded.id, active_link.contractor_id
        db.add_all([WorkerAssignment(org_id=active_link.org_id, worksite_id=site,
                                     contractor_id=contractor_id, worker_id=ident, active=valid)
                    for ident, valid in ((worker_id, True), (excluded_id, False))])
    result = client.get(BASE + "/sources", params={"site_id": site, "active_only": True})
    assert result.status_code == 200, result.text
    assert result.json()["companies"] == []
    assert [c["id"] for c in result.json()["operational_companies"]] == [contractor_id]
    firm = client.post(BASE + "/companies", headers=headers, json={
        "site_id": site, "active_only": True, "origin": "operational", "source_id": contractor_id})
    assert firm.status_code == 200, firm.text
    company = firm.json()["id"]
    result = client.get(BASE + "/sources", params={"site_id": site, "company_id": company, "active_only": True})
    assert result.status_code == 200, result.text
    assert result.json()["people"] == []
    assert [w["id"] for w in result.json()["operational_people"]] == [worker_id]
    assert client.post(BASE + "/people", headers=headers, json={
        "company_id": company, "active_only": True, "origin": "operational", "source_id": excluded_id}).status_code == 422
    copied = client.post(BASE + "/people", headers=headers, json={
        "company_id": company, "active_only": True, "origin": "operational", "source_id": worker_id})
    assert copied.status_code == 200, copied.text
    person = copied.json()["id"]
    dossier = client.post(BASE + "/dossiers", headers=headers, json={
        "site_id": site, "company_id": company, "person_id": person, "relationship": "contractor",
        "selected_codes": ["irl"], "shared": {"role": "CARPINTERO"}})
    assert dossier.status_code == 200, dossier.text
    result = client.get(BASE + "/sources", params={"site_id": site, "company_id": company, "active_only": True}).json()
    assert result["operational_people"][0]["role"] == "CARPINTERO"
    login(client, "outside@example.cl")
    assert client.get(BASE + "/sources", params={"site_id": site, "company_id": company, "active_only": True}).status_code == 404


def test_catalog_exposes_25_irl_roles_without_custom_formats(env):
    client, _ = env
    login(client, "a@example.cl")
    response = client.get(STUDIO + "/catalog")
    assert response.status_code == 200, response.text
    irl = next(x for x in response.json() if x["code"] == "irl")
    assert len(irl["roles"]) == len(set(irl["roles"])) == 25
    assert {"CARPINTERO", "ELECTRICO", "PAISAJISTA"} <= set(irl["roles"])


def test_prevention_context_reuse_is_explicit_and_does_not_copy_event_facts(env):
    client, _ = env
    headers = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, headers)
    path = STUDIO + "/dossiers/" + dossier["id"] + "/drafts"
    first = client.post(path, headers=headers, json={"code": "irl", "guided": True})
    assert first.status_code == 200, first.text
    draft = first.json()
    content = draft["content"]
    for key, value in {"event.risk_matrix": "MIPER QA r1",
                       "event.preventive_program": "Programa QA r1",
                       "event.work_front": "Frente QA",
                       "event.emergency_plan": "Plan QA",
                       "event.hds_reference": "HDS QA",
                       "event.instructor": "Instructor QA",
                       "event.effective_start_date": "2031-01-01"}.items():
        content["values"][key] = value
    url = STUDIO + "/drafts/" + draft["id"]
    updated = client.put(url, headers=headers, json={"expected_revision": draft["revision"], "content": content})
    assert updated.status_code == 200, updated.text
    saved = client.post(url + "/prevention-context", headers=headers,
                        json={"expected_revision": updated.json()["revision"]})
    assert saved.status_code == 200, saved.text
    assert saved.json()["saved"] == 5
    next_draft = client.post(path, headers=headers, json={"code": "irl", "guided": True}).json()
    values = next_draft["content"]["values"]
    assert values["event.risk_matrix"] == "MIPER QA r1"
    assert values["event.hds_reference"] == "HDS QA"
    assert not values["event.instructor"]
    assert not values["event.effective_start_date"]
