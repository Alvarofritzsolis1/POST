"""Regression: document preparation must never create operational personnel or companies."""
import fitz
from pathlib import Path
from sqlalchemy import func, select, inspect
from app.javiera_logic import DOCUMENT_BY_CODE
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


STUDIO = "/api/v1/javiera/studio"


def prepare_transfer(client, headers, doc, address):
    path = STUDIO + "/dossiers/" + doc["id"]
    draft = client.post(path+"/drafts", headers=headers, json={"code":"transfer_addendum"}).json()
    content = draft["content"]
    content["values"].update({"extra.site_address":address,"extra.employer_city":"Santiago",
                              "event.date":"2026-11-09", "contract.original_ref": "Contrato de prueba",
                              "contract.origin": "Obra anterior", "extra.representative_name": "Ana Ejemplo"})
    saved = client.put(STUDIO+"/drafts/"+draft["id"], headers=headers,
                       json={"expected_revision":1,"content":content}).json()
    assert saved["status"]["can_issue"], saved["status"]
    return {"id":draft["id"],"revision":saved["revision"]}


def test_documentary_multi_issue_packet_reuse_and_immutable_reissue(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    _, _, doc, payload = setup_dossier(client, headers)
    path = STUDIO + "/dossiers/" + doc["id"] + "/issue"
    items = [prepare_transfer(client,headers,doc,value) for value in ("Destino uno","Destino dos")]
    def emit():
        result = client.post(path, headers=headers, json={"documents":items})
        assert result.status_code == 200, result.text
        return result.json()
    first = emit()
    assert emit()["url"] == first["url"]
    with fitz.open(stream=client.get(first["url"]).content, filetype="pdf") as pdf:
        assert len(pdf)==2
        assert "Destino uno" in pdf[0].get_text() and "Destino dos" in pdf[1].get_text()
    with sessions() as db:
        batch = db.get(JavieraLocalBatch, first["url"].split("/")[-2])
        assert batch.results[0]["package_sha256"]
        package_path = Path(batch.storage_path)
    package_path.write_bytes(package_path.read_bytes() + b"altered")
    assert client.get(first["url"]).status_code == 409
    original = first["documents"][0]["id"]
    saved = client.get(STUDIO+"/dossiers/"+doc["id"]+"/drafts").json()
    content = next(d["content"] for d in saved if d["id"] == items[0]["id"])
    content["values"]["extra.site_address"] = "Destino actualizado"
    update = client.put(STUDIO+"/drafts/"+items[0]["id"],headers=headers,
                        json={"expected_revision":2,"content":content})
    assert update.status_code==200
    assert client.post(path,headers=headers,json={"documents":items}).status_code==409
    items[0]["revision"] = 3
    changed = emit()
    assert changed["documents"][0]["id"] != original
    assert changed["documents"][1] == first["documents"][1]
    assert client.get(BASE+"/issues/"+original+"/pdf").status_code == 200
    with sessions() as db:
        assert db.scalar(select(func.count(JavieraLocalIssue.id))) == 3


def test_single_download_reuses_issue_and_preflight_blocks_bad_pdf(env, monkeypatch):
    from app import javiera_studio
    client, sessions = env
    headers = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, headers)
    item = prepare_transfer(client,headers,dossier,"Destino de ejemplo")
    path = BASE + "/dossiers/" + dossier["id"] + "/preflight?code=transfer_addendum"
    assert client.post(path, headers=headers).json()["documents"][0]["can_issue"]
    url = STUDIO + "/dossiers/" + dossier["id"] + "/issue"
    first = client.post(url,headers=headers,json={"documents":[item]}).json()
    assert client.post(url,headers=headers,json={"documents":[item]}).json()==first
    assert client.get(first["url"]).content.startswith(b"%PDF-")
    def broken_pdf(*args,**kwargs):
        raise ValueError("Error de paginación")
    monkeypatch.setattr(javiera_studio,"render_draft",broken_pdf)
    blocked = client.post(path, headers=headers).json()["documents"][0]
    assert not blocked["can_issue"] and not blocked["can_preview"]
    assert "imprimir" in blocked["reason"]
    with sessions() as db:
        assert db.scalar(select(func.count(JavieraLocalIssue.id))) == 1
        target = Path(db.get(JavieraLocalIssue,first["documents"][0]["id"]).storage_path)
    target.write_bytes(target.read_bytes()+b"altered")
    assert client.get(first["url"]).status_code == 409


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


def test_incomplete_packet_is_atomic_and_valid_documents_remain_available(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    _, _, record, _ = setup_dossier(client, headers)
    path = STUDIO+"/dossiers/"+record["id"]
    valid = prepare_transfer(client,headers,record,"Destino")
    draft = client.post(path+"/drafts",headers=headers,json={"code":"labor_contract"}).json()
    bad = {"id":draft["id"],"revision":1}
    result = client.post(path+"/issue",headers=headers,json={"documents":[valid,bad]})
    assert result.status_code==422
    with sessions() as db:
        assert db.scalar(select(func.count(JavieraLocalIssue.id))) == 0
        assert db.scalar(select(func.count(JavieraLocalBatch.id))) == 0
    result = client.post(path+"/issue",headers=headers,json={"documents":[valid]})
    assert client.get(result.json()["url"]).status_code == 200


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


def test_library_reports_ten_native_formats_without_sheet_publication(env):
    client, _ = env
    login(client,"a@example.cl")
    catalog = client.get(STUDIO+"/catalog").json()
    assert {row["code"] for row in catalog} == set(DOCUMENT_BY_CODE)
    assert len(catalog) == 10
    for row in catalog:
        design = client.get(STUDIO+"/formats/"+row["code"]).json()
        assert design["content"]["title"] == row["title"]
        assert not design["requires_review"]
    assert client.get(BASE+"/templates/status").status_code==404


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
    assert client.post(BASE + "/preview", headers=headers, json=action).status_code == 404
    assert client.post(BASE + "/issue", headers=headers, json=action).status_code == 404
    batch = {"dossier_id": record["id"], "codes": ["labor_contract"], "expected_revision": record["revision"]}
    assert client.post(BASE + "/issue/batch", headers=headers, json=batch).status_code == 404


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


def test_print_combined_real_issued_documents_preserves_order_and_integrity(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    _, _, doc, _ = setup_dossier(client, headers)
    items = [prepare_transfer(client, headers, doc, value) for value in ("Frente ALFA", "Frente BETA")]
    response = client.post(STUDIO + "/dossiers/" + doc["id"] + "/issue", headers=headers, json={"documents": items})
    assert response.status_code == 200, response.text
    ids = [d["id"] for d in response.json()["documents"]][::-1]
    originals = []
    for ident in ids:
        result = client.get(BASE + "/issues/" + ident + "/pdf", headers=headers)
        assert result.status_code == 200
        with fitz.open(stream=result.content, filetype="pdf") as pdf:
            originals.extend((page.rect, page.get_text(), page.get_pixmap(matrix=fitz.Matrix(.5,.5)).samples) for page in pdf)
    printed = client.post(BASE + "/issues/download", headers=headers, json={"ids": ids, "format": "pdf"})
    assert printed.status_code == 200 and printed.headers["content-type"] == "application/pdf"
    assert printed.headers["cache-control"] == "no-store"
    with fitz.open(stream=printed.content, filetype="pdf") as pdf:
        assert len(pdf) == len(originals)
        for page, (rect, content, raster) in zip(pdf, originals):
            assert page.rect == rect and page.get_text() == content
            assert page.get_pixmap(matrix=fitz.Matrix(.5,.5)).samples == raster
    assert client.post(BASE + "/issues/download", headers=headers, json={"ids": [ids[0]]*2, "format": "pdf"}).status_code == 422
    with sessions() as db:
        file = Path(db.get(JavieraLocalIssue, ids[0]).storage_path)
    file.write_bytes(file.read_bytes() + b"tampered")
    assert client.post(BASE + "/issues/download", headers=headers, json={"ids": ids, "format": "pdf"}).status_code == 409


def test_print_complete_master_sample_catalog(env, tmp_path, monkeypatch):
    """Mandatory proof: generate the full synthetic catalog if none is supplied."""
    import os
    import hashlib
    import subprocess
    import sys
    from app.config import settings
    root = os.environ.get("JAVIERA_QA_CATALOG_DIR")
    if root:
        root = Path(root)
    else:
        backend = Path(__file__).resolve().parents[1]
        generator = backend.parents[1] / "scripts" / "qa_javiera_master_catalog.py"
        root = tmp_path / "master_catalog"
        subprocess.run(
            [sys.executable, str(generator), str(root)],
            cwd=backend,
            env={**os.environ, "PYTHONPATH": str(backend)},
            check=True,
            timeout=600,
        )
    paths = sorted((root / "formatos").glob("*.pdf")) + sorted((root / "pts").glob("*.pdf"))
    assert len(paths) == 64
    monkeypatch.setenv("DOCUMENT_DIR", str(tmp_path))
    settings.cache_clear()
    client, sessions = env
    headers = login(client, "a@example.cl")
    _, _, doc, _ = setup_dossier(client, headers)
    ids, hashes = [], []
    def fingerprints(pdf):
        for page in pdf:
            yield (tuple(page.rect), hashlib.sha256(page.get_text().encode()).digest(),
                   hashlib.sha256(page.get_pixmap(matrix=fitz.Matrix(.5,.5), alpha=False).samples).digest())
    with sessions.begin() as db:
        user = db.scalar(select(User).where(User.email == "a@example.cl"))
        destination = tmp_path / user.org_id / "javiera-v166" / doc["id"]
        destination.mkdir(parents=True)
        for i, source in enumerate(paths):
            raw = source.read_bytes()
            path = destination / f"synthetic-{i}.pdf"
            path.write_bytes(raw)
            with fitz.open(stream=raw, filetype="pdf") as pdf:
                hashes.extend(fingerprints(pdf))
            code = source.stem if source.parent.name == "formatos" else "pts"
            record = JavieraLocalIssue(org_id=user.org_id, dossier_id=doc["id"], code=code,
                dossier_revision=1, template_revision=1, snapshot={"source":"native", "synthetic":True},
                sha256=hashlib.sha256(raw).hexdigest(), storage_path=str(path), issued_by=user.id)
            db.add(record); db.flush(); ids.append(record.id)
    result = client.post(BASE+"/issues/download", headers=headers, json={"ids":ids, "format":"pdf"})
    assert result.status_code == 200, result.text[:1000]
    with fitz.open(stream=result.content, filetype="pdf") as pdf:
        assert list(fingerprints(pdf)) == hashes
        assert len(pdf) == len(hashes)
    (root/"impresion_conjunta_QA.pdf").write_bytes(result.content)
    print(f"Impresión conjunta: {len(ids)} archivos, {len(hashes)} páginas con paridad de texto y raster.")
