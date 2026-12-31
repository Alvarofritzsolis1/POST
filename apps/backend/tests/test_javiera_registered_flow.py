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
    from datetime import datetime
    from zoneinfo import ZoneInfo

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
                       "event.effective_start_date": "2031-01-01",
                       "event.date": "2030-12-31"}.items():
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
    assert values["event.preventive_program"] == "Programa QA r1"
    assert values["event.work_front"] == "Frente QA"
    assert values["event.emergency_plan"] == "Plan QA"
    # A reference label alone is not valid HDS evidence. The catalog supplies
    # preparatory content without pretending it was verified for the site.
    assert not values["event.hds_reference"]
    assert not next_draft["status"]["can_issue"], next_draft["status"]
    assert any(error.startswith("event.hds_reference:") for error in next_draft["status"]["errors"])
    assert "event.hds_reference" not in next_draft["status"]["missing_fields"]
    # Explicitly saved instructor is a reusable proposed identity, not
    # a recorded act of instruction. Dates always start fresh in Chile.
    assert values["event.instructor"] == "Instructor QA"
    today = datetime.now(ZoneInfo("America/Santiago")).date().isoformat()
    assert values["event.date"] == today
    assert not values["event.effective_start_date"]  # No inventar el inicio efectivo de las labores.
    assert "event.effective_start_date" not in next_draft["status"]["missing_fields"]



def test_correction_and_hds_are_visible_without_claiming_verification(env):
    client, _ = env
    headers = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, headers)
    path = STUDIO + "/dossiers/" + dossier["id"] + "/drafts"
    response = client.post(path, headers=headers, json={"code": "irl", "guided": True})
    assert response.status_code == 200, response.text
    draft = response.json()
    assert not draft["status"].get("corrective_suggestion")
    assert any("propuesta técnica" in warning for warning in draft["status"]["warnings"])
    assert all(all(cell.strip() for cell in row) for b in draft["content"]["blocks"] if b["kind"] == "table" for row in b["rows"][1:])
    assert not draft["content"]["values"]["event.hds_reference"]
    assert any("no acreditación" in w for w in draft["status"]["warnings"])
    assert not draft["status"]["can_issue"], draft["status"]
    assert any(error.startswith("event.hds_reference:") for error in draft["status"]["errors"])
    response = client.post(path, headers=headers, json={"code": "irl", "guided": True, "role": "PAISAJISTA"})
    assert response.status_code == 200, response.text
    assert not response.json()["status"].get("hds_suggestion")
    assert not response.json()["status"]["can_issue"], response.json()["status"]
    assert not response.json()["content"]["values"]["event.hds_reference"]


def test_bulk_document_defaults_are_scoped_and_revision_checked(env):
    client, _ = env
    headers = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, headers)
    path = STUDIO + "/dossiers/" + dossier["id"] + "/drafts"
    source_response = client.post(path, headers=headers, json={"code": "labor_contract", "guided": True})
    target_response = client.post(path, headers=headers, json={"code": "extension_addendum", "guided": True})
    assert source_response.status_code == target_response.status_code == 200
    source, target = source_response.json(), target_response.json()
    source["content"]["values"]["extra.representative_name"] = "Representante QA"
    target_event = target["content"]["values"]["event.date"]
    url = STUDIO + "/drafts/" + source["id"]
    saved = client.put(url, headers=headers, json={"expected_revision": source["revision"], "content": source["content"]})
    assert saved.status_code == 200, saved.text
    source = saved.json()
    data = {"source": {"id": source["id"], "revision": source["revision"]},
            "targets": [{"id": target["id"], "revision": target["revision"]}], "overwrite": True}
    copied = client.post(path + "/bulk-common", headers=headers, json=data)
    assert copied.status_code == 200, copied.text
    assert copied.json()["changed_fields"] >= 1
    values = copied.json()["drafts"][0]["content"]["values"]
    assert values["extra.representative_name"] == "Representante QA"
    assert values["event.date"] == target_event
    assert client.post(path + "/bulk-common", headers=headers, json=data).status_code == 409
    defaults = client.post(url + "/document-defaults", headers=headers,
                           json={"expected_revision": source["revision"]})
    assert defaults.status_code == 200, defaults.text
    fresh = client.post(path, headers=headers, json={"code": "extension_addendum", "guided": True})
    assert fresh.status_code == 200, fresh.text
    assert fresh.json()["content"]["values"]["extra.representative_name"] == "Representante QA"


def test_native_drafts_do_not_need_excel(env, monkeypatch):
    from app import javiera_studio_sources
    def unavailable(*args, **kwargs):
        raise AssertionError("Native drafts must not read a workbook")
    monkeypatch.setattr(javiera_studio_sources, "reference_source", unavailable)
    monkeypatch.setattr(javiera_studio_sources, "workbook_matrices", unavailable)
    client, _ = env
    headers = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, headers)
    path = STUDIO + "/dossiers/" + dossier["id"] + "/drafts"
    for code in ("irl", "pts"):
        response = client.post(path, headers=headers, json={"code": code, "guided": True})
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["provenance"]["reference"]["source"] in {"javiera_native_catalog", "javiera_pts_por_cargo"}
        assert result["content"]["blocks"]

