"""Company PTS scope and backward-compatible personal receipts."""
from types import SimpleNamespace

from app.javiera_studio import required_fields
from app.javiera_studio_api import linked_pts_fields, PERSON_IDENTITY
from test_control_api import env, login
from test_javiera_v166 import setup_dossier, BASE
from test_platform import rut

ROOT = "/api/v1/javiera/studio"


def test_company_pts_does_not_require_person():
    assert "worker.name" not in required_fields("pts")
    assert "worker.rut" not in required_fields("pts")
    assert {"worker.name", "worker.rut"} <= set(required_fields("pts_receipt"))


def test_company_pts_link_is_independent_of_person_but_not_company_site_role():
    company = {"employer.name": "Empresa QA", "employer.rut": rut(10000111),
               "site.name": "Obra QA", "role": "CARPINTERO"}
    issue = SimpleNamespace(snapshot={"content": {"title": "PTS QA", "values": {
        **company, "event.pts_code": "PTS-QA", "event.pts_version": "1", "event.date": "2026-12-25"}}})
    receipt = {**company, "worker.name": "Persona QA", "worker.rut": rut(10000112)}
    assert linked_pts_fields(issue, receipt, company_scope=True)["event.pts_code"] == "PTS-QA"
    assert linked_pts_fields(issue, receipt) is None
    for key in (*PERSON_IDENTITY[:3], "role"):
        assert linked_pts_fields(issue, {**receipt, key: "OTRO"}, company_scope=True) is None


def test_company_pts_draft_uses_company_dossier(env):
    client, _ = env
    headers = login(client, "a@example.cl")
    firm, _, worker, payload = setup_dossier(client, headers)
    create = client.post(BASE + "/dossiers", headers=headers, json={
        "site_id": payload["site_id"], "company_id": firm["id"],
        "relationship": "contractor", "selected_codes": ["pts"]})
    assert create.status_code == 200, create.text
    dossier = create.json()
    assert not dossier["person_id"]
    path = ROOT + "/dossiers/" + dossier["id"] + "/drafts"
    assert client.post(path, headers=headers, json={"code": "irl"}).status_code == 422
    assert client.post(path, headers=headers, json={"code": "pts", "activity": "Corte"}).status_code == 422
    response = client.post(path, headers=headers, json={"code": "pts", "activity": "Corte",
                           "role": "CARPINTERO", "guided": True, "include_reference": True})
    assert response.status_code == 200, response.text
    draft = response.json()
    assert not draft["content"]["values"].get("worker.name")
    assert not draft["content"]["values"].get("worker.rut")
    assert "worker.name" not in draft["status"]["missing_fields"]
    assert "worker.rut" not in draft["status"]["missing_fields"]
    assert draft["content"]["values"]["event.pts_code"]
    assert draft["content"]["values"]["event.pts_version"]
    assert client.get(ROOT + "/dossiers/" + worker["id"] + "/drafts", headers=headers).json() == []
