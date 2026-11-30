"""Regression: document preparation must never create operational personnel or companies."""
import fitz
from fastapi import HTTPException
from sqlalchemy import func, select, inspect
from app.javiera_models import JavieraTemplate
from app.javiera_v166_models import JavieraLocalCompany, JavieraLocalPerson, JavieraLocalIssue, JavieraLocalBatch
from app.models import User
from app.ops_models import Contractor, Worker, WorkerAssignment
from test_control_api import env, login, create_company
from test_platform import rut

BASE = "/api/v1/javiera/v166"


def setup_dossier(client, headers, company="Empresa documental de prueba"):
    site = client.get("/api/v1/ops/sites").json()[0]["id"]
    original = client.post(BASE + "/companies", headers=headers, json={
        "site_id": site, "origin": "new", "name": company, "rut": rut(10000111)})
    assert original.status_code == 200, original.text
    firm = original.json()
    employee = client.post(BASE + "/people", headers=headers, json={
        "company_id": firm["id"], "origin": "new", "name": "Persona Documental Sintética",
        "rut": rut(10000112)})
    assert employee.status_code == 200, employee.text
    person = employee.json()
    payload = {"site_id": site, "company_id": firm["id"], "person_id": person["id"],
               "relationship": "contractor", "selected_codes": [
                   "labor_contract", "transfer_addendum"],
               "shared": {"role": "CARPINTERO", "employment_type": "dependiente",
                          "contract": {"salary": "900000", "start": "2026-11-08",
                                       "hours": "42"}},
               "document_data": {"labor_contract": {"event": {"date": "2026-11-08"}},
                                 "transfer_addendum": {
                                     "contract": {"transfer_date": "2026-11-09"}}}}
    record = client.post(BASE + "/dossiers", headers=headers, json=payload)
    assert record.status_code == 200, record.text
    return firm, person, record.json(), payload


def test_documentary_identity_is_not_a_worker_or_contractor(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    with sessions() as db:
        previous = {cls.__name__: db.scalar(select(func.count(cls.id))) for cls in (
            Worker, Contractor, WorkerAssignment)}
    company, person, dossier, _ = setup_dossier(client, headers)
    with sessions() as db:
        after = {cls.__name__: db.scalar(select(func.count(cls.id))) for cls in (
            Worker, Contractor, WorkerAssignment)}
        assert db.get(JavieraLocalCompany, company["id"])
        assert db.get(JavieraLocalPerson, person["id"])
    assert previous == after
    assert dossier["person_name"] == "Persona Documental Sintética"
    assert client.get(BASE + "/dossiers/" + dossier["id"]).status_code == 200

    login(client, "outside@example.cl")
    assert client.get(BASE + "/dossiers/" + dossier["id"]).status_code == 404
    assert client.get(BASE + "/sources?company_id=" + company["id"]).status_code == 404


def test_documentary_multi_issue_packet_reuse_and_immutable_reissue(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    company, person, doc, payload = setup_dossier(client, headers)
    with sessions.begin() as db:
        user = db.scalar(select(User).where(User.email == "a@example.cl"))
        for code, event, text in [
            ("labor_contract", "ingreso", "Contrato sintético de prueba"),
            ("transfer_addendum", "traslado", "Anexo sintético de prueba"),
        ]:
            db.add(JavieraTemplate(
                org_id=user.org_id, code=code, area="Zona Subcontratos",
                title=text, body=text + " de {{worker.name}} para {{employer.name}} en {{site.name}}.",
                fields=["worker.name", "employer.name", "site.name"], published_version=1))
    check = client.get(BASE + "/dossiers/" + doc["id"] + "/eligibility")
    assert check.status_code == 200, check.text
    assert all(x["can_issue"] for x in check.json()["documents"]), check.json()
    result = client.post(BASE + "/issue/batch", headers=headers,
                         json={"dossier_id": doc["id"], "codes": payload["selected_codes"]})
    assert result.status_code == 200, result.text
    assert result.json()["issued"] == 2
    pdf = client.get(result.json()["pdf_url"])
    assert pdf.status_code == 200
    with fitz.open(stream=pdf.content, filetype="pdf") as file:
        text = " ".join(page.get_text() for page in file)
        assert len(file) >= 2
        assert "Contrato sintético" in text and "Anexo sintético" in text
    from pathlib import Path
    with sessions() as db:
        batch = db.get(JavieraLocalBatch, result.json()["id"])
        assert any(r.get("package_sha256") for r in batch.results)
        package_path = Path(batch.storage_path)
    package_path.write_bytes(package_path.read_bytes() + b"\n% altered package fixture")
    assert client.get(result.json()["pdf_url"]).status_code == 409
    initial_ids = [r["id"] for r in result.json()["results"]]
    repeat = client.post(BASE + "/issue/batch", headers=headers,
                         json={"dossier_id": doc["id"], "codes": payload["selected_codes"]})
    assert repeat.status_code == 200
    assert all(x["reused"] for x in repeat.json()["results"])
    assert [r["id"] for r in repeat.json()["results"]] == initial_ids
    edited = {**payload, "dossier_id": doc["id"], "expected_revision": doc["revision"],
              "shared": {**payload["shared"], "contract": {
                  **payload["shared"]["contract"], "salary": "910000"}}}
    revised = client.post(BASE + "/dossiers", headers=headers, json=edited)
    assert revised.status_code == 200, revised.text
    # Una corrección de datos reales no exige aprobar otra vez el documento.
    # Su nuevo hash crea un PDF inmutable y registra un motivo técnico.
    correction = client.post(BASE + "/issue/batch", headers=headers,
                                 json={"dossier_id": doc["id"], "codes": ["labor_contract"]})
    assert correction.status_code == 200, correction.text
    assert correction.json()["issued"] == 1
    assert correction.json()["results"][0]["id"] not in initial_ids
    repeat_reissue = client.post(BASE + "/issue/batch", headers=headers,
        json={"dossier_id": doc["id"], "codes": ["labor_contract"]})
    assert repeat_reissue.json()["results"][0]["reused"] is True
    assert repeat_reissue.json()["results"][0]["id"] == correction.json()["results"][0]["id"]
    assert client.get(BASE + "/issues/" + initial_ids[0] + "/pdf").status_code == 200
    with sessions() as db:
        assert db.scalar(select(func.count(JavieraLocalIssue.id))) == 3


def test_single_download_reuses_issue_and_preflight_blocks_bad_pdf(env, monkeypatch):
    from app import javiera_v166_api as api
    client, sessions = env
    headers = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, headers)
    with sessions.begin() as db:
        user = db.scalar(select(User).where(User.email == "a@example.cl"))
        db.add(JavieraTemplate(
            org_id=user.org_id, code="labor_contract", area="Zona Subcontratos",
            title="Contrato sintético aprobado",
            body="Contrato sintético aprobado de {{worker.name}} para {{employer.name}}.",
            fields=["worker.name", "employer.name"], published_version=1))
    path = BASE + "/dossiers/" + dossier["id"] + "/preflight"
    checked = client.post(path, headers=headers)
    assert checked.status_code == 200, checked.text
    assert checked.json()["documents"][0]["can_issue"] is True
    action = {"dossier_id": dossier["id"], "code": "labor_contract"}
    first = client.post(BASE + "/issue", headers=headers, json=action)
    second = client.post(BASE + "/issue", headers=headers, json=action)
    assert first.status_code == second.status_code == 200
    assert second.json()["reused"] is True
    assert second.json()["id"] == first.json()["id"]
    assert client.get(BASE + "/issues/" + first.json()["id"] + "/pdf").content.startswith(b"%PDF-")
    with sessions() as db:
        assert db.scalar(select(func.count(JavieraLocalIssue.id))) == 1
    original = api._build_pdf
    def broken_pdf(db, user, record, code, data, preview=False, metrics=None):
        if code == "labor_contract":
            raise HTTPException(409, {"reason": "La plantilla de prueba no convierte"})
        return original(db, user, record, code, data, preview, metrics=metrics)
    monkeypatch.setattr(api, "_build_pdf", broken_pdf)
    blocked = client.post(path, headers=headers).json()["documents"][0]
    assert blocked["status"] == "BLOQUEADO_PLANTILLA"
    assert blocked["can_issue"] is False and blocked["can_preview"] is False
    assert "no convierte" in blocked["reason"]
    from pathlib import Path
    with sessions() as db:
        path = Path(db.get(JavieraLocalIssue, first.json()["id"]).storage_path)
    path.write_bytes(path.read_bytes() + b"\n% altered synthetic fixture")
    response = client.get(BASE + "/issues/" + first.json()["id"] + "/pdf", headers=headers)
    assert response.status_code == 409


def test_declaration_is_company_only_and_requires_real_confirmation(env):
    client, _ = env
    headers = login(client, "a@example.cl")
    firm, person, doc, payload = setup_dossier(client, headers)
    impossible = client.post(BASE + "/dossiers", headers=headers, json={
        **payload, "selected_codes": ["sworn_declaration"],
        "person_id": person["id"]})
    assert impossible.status_code == 422
    only_company = client.post(BASE + "/dossiers", headers=headers, json={
        **payload, "selected_codes": ["sworn_declaration"], "person_id": None})
    assert only_company.status_code == 200
    outcome = client.get(BASE + "/dossiers/" + only_company.json()["id"] + "/eligibility")
    status = outcome.json()["documents"][0]
    assert not status["can_issue"]
    assert "ausencia de trabajadores" in status["reason"]


def test_operational_sources_are_read_only_documentary_copies(env):
    client, sessions = env
    admin = login(client, "a@example.cl")
    site = client.get("/api/v1/ops/sites").json()[0]["id"]
    original = create_company(client, admin, site, "CT", "Empresa Operativa Inmutable")
    created = client.post("/api/v1/ops/workers", headers=admin, json={
        "site_id": site, "contractor_id": original["contractor_id"],
        "name": "Trabajador Operativo Inmutable", "rut": rut(11999888)})
    assert created.status_code == 201, created.text
    source = client.post(BASE + "/companies", headers=admin, json={
        "site_id": site, "origin": "operational", "source_id": original["contractor_id"]})
    assert source.status_code == 200, source.text
    company = source.json()
    person = client.post(BASE + "/people", headers=admin, json={
        "company_id": company["id"], "origin": "operational",
        "source_id": created.json()["worker_id"]})
    assert person.status_code == 200, person.text
    copied = person.json()
    changed_company = client.patch(BASE + "/companies/" + company["id"],
        headers=admin, json={"name": "Razón social solo documental", "rut": rut(76009999)})
    changed_person = client.patch(BASE + "/people/" + copied["id"],
        headers=admin, json={"name": "Identidad solo documental", "rut": rut(11999777)})
    assert changed_company.status_code == 200, changed_company.text
    assert changed_person.status_code == 200, changed_person.text
    with sessions() as db:
        assert db.get(Contractor, original["contractor_id"]).name == "Empresa Operativa Inmutable"
        assert db.get(Worker, created.json()["worker_id"]).name == "Trabajador Operativo Inmutable"
        assert db.scalar(select(func.count(WorkerAssignment.id))) == 1
        assert db.get(JavieraLocalCompany, company["id"]).name == "Razón social solo documental"
        assert db.get(JavieraLocalPerson, copied["id"]).name == "Identidad solo documental"


def test_issuance_partial_success_preserves_eligible_pdf(env):
    client, sessions = env
    admin = login(client, "a@example.cl")
    firm, person, record, payload = setup_dossier(client, admin)
    with sessions.begin() as db:
        user = db.scalar(select(User).where(User.email == "a@example.cl"))
        db.add(JavieraTemplate(
            org_id=user.org_id, code="labor_contract", area="Zona Subcontratos",
            title="Contrato sintético aprobado",
            body="Contrato sintético aprobado: {{worker.name}} en {{site.name}}.",
            fields=["worker.name", "site.name"], published_version=1))
    response = client.post(BASE + "/issue/batch", headers=admin, json={
        "dossier_id": record["id"],
        "codes": ["labor_contract", "transfer_addendum"]})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["issued"] == 1, result
    assert result["failed"] == 1
    assert result["results"][0]["ok"] is True
    assert result["results"][1]["ok"] is False
    assert client.get(BASE + "/issues/" + result["results"][0]["id"] + "/pdf").status_code == 200
    assert client.get(result["pdf_url"]).status_code == 200


def test_print_does_not_require_delivery_or_signature_to_have_occurred(env):
    client, _ = env
    admin = login(client, "a@example.cl")
    firm, person, record, payload = setup_dossier(client, admin)
    changed = client.post(BASE + "/dossiers", headers=admin, json={
        "site_id": payload["site_id"], "company_id": firm["id"],
        "person_id": person["id"], "relationship": "contractor",
        "selected_codes": ["ppe_delivery"],
        "shared": {"role": "CARPINTERO"},
        "document_data": {"ppe_delivery": {
            "event": {"date": "2026-11-09", "epp_items": "Casco y guantes"}}}})
    assert changed.status_code == 200, changed.text
    check = client.get(BASE + "/dossiers/" + changed.json()["id"] + "/eligibility")
    assert check.status_code == 200, check.text
    state = check.json()["documents"][0]
    assert not state["can_issue"]
    # La elegibilidad puede seguir bloqueada por una plantilla no publicada,
    # pero jamás por exigir una entrega o firma ANTES de imprimir.
    assert "evento realmente ocurrió" not in state["reason"]
    assert "entrega ocurrieron" not in state["reason"]


def test_local_source_references_do_not_block_operational_lifecycle(env):
    client, sessions = env
    with sessions() as db:
        schema = inspect(db.get_bind())
        contractor_refs = schema.get_foreign_keys("javiera_local_companies")
        worker_refs = schema.get_foreign_keys("javiera_local_people")
        assert not any("contractors" == fk.get("referred_table") for fk in contractor_refs)
        assert not any("workers" == fk.get("referred_table") for fk in worker_refs)


def test_library_reports_all_ten_links_and_requires_real_approval(env):
    client, _ = env
    admin = login(client, "a@example.cl")
    response = client.get(BASE + "/templates/status", headers=admin)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert len(payload["documents"]) == 10
    mapping = {entry["code"]: entry for entry in payload["documents"]}
    assert mapping["internal_rules_receipt"]["sheet"] == "REGLAMENTO INTERNO"
    assert mapping["pts_receipt"]["sheet"] == "ENTREGA PTS"
    assert all(entry["linked"] for entry in payload["documents"])
    assert all(entry["state"] == "not_imported" for entry in payload["documents"])
    assert all(not entry["ready"] for entry in payload["documents"])


def test_document_specific_fields_survive_empty_ui_patch_and_stale_actions(env):
    client, _ = env
    headers = login(client, "a@example.cl")
    _, _, record, payload = setup_dossier(client, headers)
    edited = {**payload, "dossier_id": record["id"], "expected_revision": record["revision"],
              "shared": {**payload["shared"], "contract": {"salary": "950000"}},
              "document_data": {"labor_contract": {}, "transfer_addendum": {"event": {"date": "2026-11-29"}}}}
    response = client.post(BASE + "/dossiers", headers=headers, json=edited)
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved["document_data"]["labor_contract"]["event"]["date"] == "2026-11-08"
    assert saved["document_data"]["transfer_addendum"]["contract"]["transfer_date"] == "2026-11-09"
    assert saved["document_data"]["transfer_addendum"]["event"]["date"] == "2026-11-29"
    assert saved["revision"] > record["revision"]
    assert client.post(BASE + "/dossiers", headers=headers, json=edited).status_code == 409
    action = {"dossier_id": record["id"], "code": "labor_contract", "expected_revision": record["revision"]}
    assert client.post(BASE + "/dossiers/" + record["id"] + "/preflight", headers=headers,
                       params={"expected_revision": record["revision"]}).status_code == 409
    assert client.post(BASE + "/preview", headers=headers, json=action).status_code == 409
    assert client.post(BASE + "/issue", headers=headers, json=action).status_code == 409
    batch = {"dossier_id": record["id"], "codes": ["labor_contract"], "expected_revision": record["revision"]}
    assert client.post(BASE + "/issue/batch", headers=headers, json=batch).status_code == 409


def test_quality_checks_keep_history_and_scope_rechecks_to_selected_documents(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, headers)
    path = BASE + "/dossiers/" + dossier["id"]
    assert client.post(path + "/preflight?code=induction", headers=headers).status_code == 422
    checked = client.post(path + "/preflight?code=labor_contract", headers=headers)
    assert checked.status_code == 200, checked.text
    result = checked.json()
    assert len(result["documents"]) == 1
    assert result["documents"][0]["elapsed_ms"] >= 0
    history = client.get(path + "/quality-history").json()["checks"]
    assert len(history) == 1
    from datetime import datetime, timedelta
    assert datetime.fromisoformat(history[0]["created_at"]).utcoffset() == timedelta(0)
    assert history[0]["id"] == result["check_id"]
    assert history[0]["documents"] == result["documents"]
    assert history[0]["revision"] == dossier["revision"]
    assert client.get(path + "/quality-history?limit=101").status_code == 422
    assert client.get(path + "/quality-history?offset=-1").status_code == 422
    login(client, "b@example.cl")
    assert client.get(path + "/quality-history").json()["checks"] == history
    login(client, "outside@example.cl")
    assert client.get(path + "/quality-history").status_code == 404


def test_quality_check_migration_is_additive_and_repeatable(env):
    from app.migrations.javiera_quality_checks import upgrade
    from app.javiera_v166_models import JavieraQualityCheck
    client, sessions = env
    headers = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, headers)
    client.post(BASE + "/dossiers/" + dossier["id"] + "/preflight", headers=headers)
    with sessions.begin() as db:
        before = db.scalar(select(func.count(JavieraQualityCheck.id)))
        upgrade(db.connection())
        upgrade(db.connection())
        assert db.scalar(select(func.count(JavieraQualityCheck.id))) == before == 1
        assert db.scalar(select(func.count(JavieraLocalCompany.id))) >= 1


def test_historical_irl_requires_readable_pdf_and_keeps_original(env):
    from app.config import settings
    import hashlib
    client, sessions = env
    headers = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, headers)
    with fitz.open() as document:
        page = document.new_page(width=612, height=792)
        page.insert_text((40, 140), "Antecedente preventivo sintetico ilegible", fontsize=5.4)
        raw = document.tobytes()
    with sessions.begin() as db:
        user = db.scalar(select(User).where(User.email == "a@example.cl"))
        folder = settings().document_dir / user.org_id / "javiera-v166"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "historical-irl-synthetic.pdf"
        path.write_bytes(raw)
        issue = JavieraLocalIssue(org_id=user.org_id, dossier_id=dossier["id"], code="irl",
            dossier_revision=1, template_revision=1, snapshot={},
            sha256=hashlib.sha256(raw).hexdigest(), storage_path=str(path), issued_by=user.id)
        db.add(issue)
        db.flush()
        ident = issue.id
    response = client.get(BASE + "/issues/" + ident + "/pdf", headers=headers)
    assert response.status_code == 409
    assert "necesita regenerarse" in response.text
    assert path.read_bytes() == raw
    with sessions() as db:
        assert db.get(JavieraLocalIssue, ident) is not None
    login(client, "outside@example.cl")
    assert client.get(BASE + "/issues/" + ident + "/pdf").status_code == 404
