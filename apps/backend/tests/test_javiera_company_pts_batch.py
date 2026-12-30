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


def test_company_pts_is_visible_to_two_workers_only_in_same_company(env):
    from sqlalchemy import select
    from app.javiera_v166_models import JavieraLocalDossier, JavieraLocalIssue
    from app.models import User

    client, sessions = env
    headers = login(client, "a@example.cl")
    firm, _, first, payload = setup_dossier(client, headers, "Empresa PTS lote")
    second_person = client.post(BASE + "/people", headers=headers, json={
        "company_id": firm["id"], "origin": "new", "name": "Persona QA dos", "rut": rut(10000113)}).json()
    second = client.post(BASE + "/dossiers", headers=headers, json={
        **payload, "person_id": second_person["id"]}).json()
    _, _, outside, _ = setup_dossier(client, headers, "Otra empresa PTS lote")
    company = client.post(BASE + "/dossiers", headers=headers, json={
        "site_id": payload["site_id"], "company_id": firm["id"],
        "relationship": "contractor", "selected_codes": ["pts"]}).json()
    with sessions.begin() as db:
        user = db.scalar(select(User).where(User.email == "a@example.cl"))
        record = db.get(JavieraLocalDossier, company["id"])
        issue = JavieraLocalIssue(
            org_id=record.org_id, dossier_id=record.id, code="pts",
            dossier_revision=record.revision, template_revision=1,
            snapshot={"content": {"title": "PTS QA", "values": {
                "employer.name": firm["name"], "employer.rut": firm["rut"],
                "site.name": company["site_name"], "role": "CARPINTERO",
                "event.pts_code": "PTS-QA", "event.pts_version": "1",
                "event.date": "2026-01-01", "extra.activity": "Corte QA"}}},
            sha256="0" * 64, storage_path="synthetic-test-only", issued_by=user.id)
        db.add(issue)
        db.flush()
        folio = issue.id
    for person in (first, second):
        path = ROOT + "/dossiers/" + person["id"]
        assert client.get(path + "/issued-pts", headers=headers).json() == [
            {"folio": folio, "label": "PTS-QA · rev. 1 · Corte QA"}]
        detailed = client.get(path + "/issued-pts?details=true", headers=headers).json()
        assert detailed[0]["role"] == "CARPINTERO"
        assert detailed[0]["activity"] == "Corte QA"
        response = client.post(path + "/drafts", headers=headers,
                               json={"code": "pts_receipt", "guided": True, "role": "CARPINTERO"})
        assert response.status_code == 200, response.text
        assert response.json()["content"]["values"]["event.pts_folio"] == folio
    assert client.get(ROOT + "/dossiers/" + outside["id"] + "/issued-pts", headers=headers).json() == []

def test_external_pts_receipt_without_any_galant_pts(env, tmp_path, monkeypatch):
    import fitz
    from app.javiera_studio_models import JavieraStudioDraft
    from app.config import settings
    from unicodedata import normalize
    monkeypatch.setattr(settings(), "document_dir", tmp_path)
    client, sessions = env
    headers = login(client, "a@example.cl")
    _, _, person, _ = setup_dossier(client, headers, "Empresa PTS externo QA")
    path = ROOT + "/dossiers/" + person["id"]
    assert client.get(path + "/issued-pts", headers=headers).json() == []
    response = client.post(path + "/drafts", headers=headers,
                           json={"code": "pts_receipt", "guided": True, "role": "CARPINTERO"})
    assert response.status_code == 200, response.text
    draft = response.json()
    assert draft["status"]["can_issue"], draft["status"]
    assert not draft["content"]["values"]["event.pts_folio"]
    # Existing blank receipt persisted before the repair must work too.
    with sessions.begin() as db:
        row = db.get(JavieraStudioDraft, draft["id"])
        content = dict(row.content)
        content["values"] = {**content["values"], "event.pts_code": "METADATO-ANTIGUO"}
        row.content = content
    preview = client.get(ROOT + "/drafts/" + draft["id"] + "/pdf", headers=headers)
    assert preview.status_code == 200, preview.text
    result = client.post(path + "/issue", headers=headers,
                         json={"documents": [{"id": draft["id"], "revision": draft["revision"]}]})
    assert result.status_code == 200, result.text
    raw = client.get(result.json()["url"], headers=headers)
    assert raw.status_code == 200
    with fitz.open(stream=raw.content, filetype="pdf") as pdf:
        text = normalize("NFKC", " ".join(" ".join(p.get_text().split()) for p in pdf))
        assert "Identifica los procedimientos entregados por el contratista antes de firmar" in text
        assert "METADATO-ANTIGUO" not in text
        assert "Por completar" not in text
