"""End-to-end authorization and revision coverage for the native pilot."""
from copy import deepcopy

import fitz

from test_control_api import env, login
from test_javiera_v166 import setup_dossier

ROOT = "/api/v1/javiera/studio"


def test_native_drafts_and_formats_are_isolated_and_revisioned(env):
    client, _ = env
    headers = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, headers)
    path = ROOT + "/formats/pts"
    original = client.get(path + "?role=Carpintero&activity=corte")
    assert original.status_code == 200, original.text
    design = original.json()
    design["content"]["title"] = "PTS corte - diseño sintético"
    design["content"]["extra_fields"] = [{"key":"custom.herramienta", "label":"Herramienta",
                                          "type":"text", "required":True}]
    change = {"role":"Carpintero","activity":"corte","expected_revision":0,"content":design["content"]}
    saved = client.put(path, headers=headers, json=change)
    assert saved.status_code == 200, saved.text
    assert saved.json()["revision"] == 1
    assert client.put(path, headers=headers, json=change).status_code == 409

    base = client.get(path + "?role=Carpintero&activity=corte&base=true").json()
    assert base["revision"] == 1
    assert base["content"]["title"] == "Procedimiento de trabajo seguro"
    assert client.get(path + "?role=Carpintero&activity=corte").json()["content"]["title"] == design["content"]["title"]

    drafts = ROOT + "/dossiers/" + dossier["id"] + "/drafts"
    first = client.post(drafts, headers=headers, json={"code":"pts","activity":"Corte"})
    assert first.status_code == 200, first.text
    a = first.json()
    assert a["content"]["title"] == "PTS corte - diseño sintético"
    assert "custom.herramienta" in a["status"]["missing_fields"]
    second = client.post(drafts, headers=headers, json={"code":"pts","activity":"Moldaje"})
    assert second.status_code == 200, second.text
    b = second.json()
    assert a["id"] != b["id"]
    assert b["content"]["title"] != a["content"]["title"]

    url = ROOT+"/drafts/"+a["id"]
    for key, value in [("role", "Soldador"), ("extra.activity", "Izaje"),
                       ("worker.name", "Otra persona"), ("employer.name", "Otra empleadora")]:
        incompatible = deepcopy(a["content"])
        incompatible["values"][key] = value
        result = client.put(url, headers=headers, json={"content": incompatible, "expected_revision": 1})
        assert result.status_code == 409, result.text
    edited = deepcopy(a["content"])
    edited["values"]["custom.herramienta"] = "Valor de prueba"
    payload = {"content":edited,"expected_revision":a["revision"]}
    changed = client.put(url, headers=headers, json=payload)
    assert changed.status_code == 200, changed.text
    assert "custom.herramienta" not in changed.json()["status"]["missing_fields"]
    assert client.put(url, headers=headers, json=payload).status_code == 409
    stale = client.get(url + "/pdf?expected_revision=1")
    assert stale.status_code == 409, stale.text
    assert client.get(url + "/pdf?expected_revision=0").status_code == 422
    pdf = client.get(url + "/pdf?expected_revision=2")
    assert pdf.status_code == 200, pdf.text
    with fitz.open(stream=pdf.content, filetype="pdf") as result:
        assert "BORRADOR" in result[0].get_text()
    assert client.get(url + "/pdf").status_code == 200, "Preserve old preview callers"
    old = client.get("/api/v1/javiera/v166/dossiers/"+dossier["id"]).json()
    assert old["person_name"] == dossier["person_name"]
    assert old["revision"] == dossier["revision"]

    login(client, "outside@example.cl")
    assert client.get(drafts).status_code == 404
    assert client.get(url+"/pdf").status_code == 404
    assert client.get(url+"/pdf?expected_revision=1").status_code == 404
    assert client.get(path+"?role=Carpintero&activity=corte").json()["revision"] == 0


def test_native_format_ignores_unused_historical_body(env):
    from sqlalchemy import select
    from app.javiera_models import JavieraTemplate
    from app.models import User

    client, sessions = env
    headers = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, headers)
    path = ROOT + "/formats/pts"
    design = client.get(path + "?role=Carpintero&activity=corte").json()["content"]
    design["title"] = "Formato nativo independiente"
    saved = client.put(path, headers=headers, json={
        "role": "Carpintero", "activity": "corte", "expected_revision": 0, "content": design})
    assert saved.status_code == 200, saved.text
    # Emulate imported/recovered data larger than today's editor input limit.
    with sessions.begin() as db:
        user = db.scalar(select(User).where(User.email == "a@example.cl"))
        db.add(JavieraTemplate(org_id=user.org_id, code="pts", title="Anterior", area="Prevención",
                               fields=["worker.name"], body="x" * 360_000, published_version=1))
    drafts = ROOT + "/dossiers/" + dossier["id"] + "/drafts"
    native = client.post(drafts, headers=headers, json={"code":"pts","activity":"Corte"})
    assert native.status_code == 200, native.text
    assert native.json()["content"]["title"] == "Formato nativo independiente"
    assert native.json()["provenance"]["historical_template_revision"] is None
    fallback = client.post(drafts, headers=headers, json={"code":"pts","activity":"Moldaje"})
    assert fallback.status_code == 200


def test_induction_supports_native_layout_and_pdf(env):
    client, _ = env
    headers = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, headers)
    path = ROOT+"/dossiers/"+dossier["id"]+"/drafts"
    result = client.post(path, headers=headers, json={"code":"induction"})
    assert result.status_code == 200, result.text
    draft = result.json()
    url = ROOT+"/drafts/"+draft["id"]
    content = deepcopy(draft["content"])
    content["values"]["event.date"] = "2026-12-20"
    assert client.put(url, headers=headers, json={"expected_revision":1,"content":content}).status_code == 200
    content["header"] = "Formato diferente"
    assert client.put(url, headers=headers, json={"expected_revision":2,"content":content}).status_code == 200
    assert client.get(url+"/pdf").status_code == 200
    default = client.get(ROOT+"/formats/induction").json()
    assert client.put(ROOT+"/formats/induction", headers=headers,
                      json={"expected_revision":0,"content":default["content"]}).status_code == 200


def test_reference_cannot_follow_another_role_or_preview_a_stale_draft(env):
    from app.javiera_studio_models import JavieraStudioDraft

    client, sessions = env
    headers = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, headers)
    path = ROOT + "/dossiers/" + dossier["id"] + "/drafts"
    created = client.post(path, headers=headers, json={
        "code": "pts", "activity": "Corte", "include_reference": True,
    })
    assert created.status_code == 200, created.text
    draft = created.json()
    assert draft["provenance"]["reference"]["role"] == "CARPINTERO"
    url = ROOT + "/drafts/" + draft["id"]
    content = deepcopy(draft["content"])
    content["values"]["role"] = "Soldador"
    result = client.put(url, headers=headers, json={"expected_revision": 1, "content": content})
    assert result.status_code == 409, result.text
    assert client.get(path).json()[0]["content"]["values"]["role"] == "CARPINTERO"
    # Simulate a previously saved mismatch. Reading it must not authorize printing.
    with sessions.begin() as db:
        db.get(JavieraStudioDraft, draft["id"]).content = content
    assert any("cargo difiere" in msg for msg in client.get(path).json()[0]["status"]["errors"])
    assert client.get(url + "/pdf").status_code == 409


def test_page_boundaries_and_fixed_epp_messages(env):
    from app.javiera_studio_models import JavieraStudioDraft

    client, sessions = env
    headers = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, headers)
    path = ROOT + "/dossiers/" + dossier["id"] + "/drafts"
    created = client.post(path, headers=headers, json={"code": "ppe_delivery"})
    assert created.status_code == 200, created.text
    draft = created.json()
    url = ROOT + "/drafts/" + draft["id"]
    content = draft["content"]
    content["values"]["invisible"] = "campo ajeno"
    assert client.put(url, headers=headers, json={"expected_revision": 1, "content": content}).status_code == 422
    del content["values"]["invisible"]
    content["values"]["event.epp_items"] = "valor-sintetico-privado"
    saved = client.put(url, headers=headers, json={"expected_revision": 1, "content": content})
    assert saved.status_code == 200, saved.text
    errors = saved.json()["status"]["errors"]
    assert any(msg.startswith("event.epp_items:") for msg in errors)
    assert not any("valor-sintetico-privado" in msg for msg in errors)
    # Identical timestamps exercise the secondary sort key.
    with sessions.begin() as db:
        original = db.get(JavieraStudioDraft, draft["id"])
        for _ in range(100):
            db.add(JavieraStudioDraft(
                org_id=original.org_id, dossier_id=original.dossier_id, code=original.code,
                content=original.content, updated_by=original.updated_by, updated_at=original.updated_at,
            ))
    page_one = client.get(path).json()
    page_two = client.get(path + "?offset=100&limit=100").json()
    assert len(page_one) == 100 and len(page_two) == 1
    ids = [item["id"] for item in page_one + page_two]
    assert len(set(ids)) == 101 and ids == sorted(ids, reverse=True)
    assert client.get(path + "?offset=-1").status_code == 422
    assert client.get(path + "?limit=101").status_code == 422


def test_subcontractor_preserves_mandante_and_direct_contractor(env):
    from test_platform import rut

    client, _ = env
    headers = login(client, "a@example.cl")
    firm, _, _, payload = setup_dossier(client, headers)
    result = client.post("/api/v1/javiera/v166/dossiers", headers=headers, json={
        "site_id": payload["site_id"], "company_id": firm["id"],
        "relationship": "subcontractor", "parent_name": "Contratista intermedia",
        "selected_codes": ["sworn_declaration"],
        "shared": {"extra": {"principal_company": "Dueña de obra de prueba",
                              "principal_rut": rut(10000114), "direct_contractor_rut": rut(10000115)}},
    })
    assert result.status_code == 200, result.text
    path = ROOT + "/dossiers/" + result.json()["id"]
    draft = client.post(path + "/drafts", headers=headers, json={"code": "sworn_declaration"}).json()
    values = draft["content"]["values"]
    assert values["employer.name"] == firm["name"]
    assert values["extra.principal_company"] == "Dueña de obra de prueba"
    assert values["extra.direct_contractor"] == "Contratista intermedia"
    values["extra.direct_contractor_rut"] = values["extra.principal_rut"]
    result = client.put(ROOT + "/drafts/" + draft["id"], headers=headers,
                        json={"expected_revision": 1, "content": draft["content"]})
    assert result.status_code == 200, result.text
    assert any("tres empresas" in error for error in result.json()["status"]["errors"])


def test_guided_reuse_separates_company_and_worker_data(env):
    from test_platform import rut
    client, _ = env
    headers = login(client, "a@example.cl")
    firm, _, first, payload = setup_dossier(client, headers)

    def create(dossier):
        response = client.post(ROOT + "/dossiers/" + dossier["id"] + "/drafts",
                               headers=headers, json={"code": "labor_contract", "guided": True})
        assert response.status_code == 200, response.text
        return response.json()

    original = create(first)
    content = original["content"]
    content["values"].update({"extra.employer_city": "Santiago", "extra.worker_address": "Calle Uno 11"})
    saved = client.put(ROOT + "/drafts/" + original["id"], headers=headers,
                       json={"expected_revision": 1, "content": content})
    assert saved.status_code == 200, saved.text
    assert create(first)["content"]["values"]["extra.worker_address"] == "Calle Uno 11"
    base = "/api/v1/javiera/v166"
    second = client.post(base + "/people", headers=headers, json={
        "company_id": firm["id"], "origin": "new", "name": "Otra Persona", "rut": rut(10000122)})
    payload["person_id"] = second.json()["id"]
    other = client.post(base + "/dossiers", headers=headers, json=payload)
    values = create(other.json())["content"]["values"]
    assert values["extra.employer_city"] == "Santiago"
    assert not values["extra.worker_address"]


def test_role_designs_for_every_document_and_guided_equipment(env):
    client, _ = env
    headers = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, headers)
    catalog = client.get(ROOT + "/catalog").json()
    assert len(catalog) == 10
    for doc in catalog:
        code = doc["code"]
        path = ROOT + "/formats/" + code
        assert doc["wording"]["signature.0"]
        assert any(f["key"] == "role" for f in doc["fields"])
        general = client.get(path).json()["content"]
        general["header"] = "Obra centro"
        client.put(path, headers=headers, json={"expected_revision": 0, "content": general}).raise_for_status()
        copy = client.get(path + "?role=Carpintero").json()
        assert copy["inherited"] == "General" and copy["revision"] == 0
        assert copy["content"]["header"] == "Obra centro"
        design = copy["content"]
        design["header"] = "Solo carpintería"
        if code == "ppe_delivery":
            design["equipment"] = ["Guantes de cuero", "Lentes claros"]
            design["wording"] = {"column.0": ["Protección"], "signature.0": ["Firma de recepción"]}
        saved = client.put(path, headers=headers, json={
            "role": "Carpintero", "expected_revision": 0, "content": design})
        assert saved.status_code == 200, saved.text
        assert client.get(path + "?role=Soldador").json()["content"]["header"] == "Obra centro"
        assert client.get(path).json()["content"]["header"] == "Obra centro"
        if code == "sworn_declaration":
            continue
        draft = client.post(ROOT + "/dossiers/" + dossier["id"] + "/drafts", headers=headers,
                            json={"code": code, "guided": True, "activity": "Corte" if code == "pts" else ""})
        assert draft.status_code == 200, draft.text
        data = draft.json()
        assert data["content"]["header"] == "Solo carpintería"
        assert data["content"]["values"]["role"] == "CARPINTERO"
        if code == "ppe_delivery":
            assert data["content"]["values"]["event.epp_items"] == "[ ] Guantes de cuero\n[ ] Lentes claros"
            response = client.get(ROOT + "/drafts/" + data["id"] + "/pdf?expected_revision=1")
            response.raise_for_status()
            with fitz.open(stream=response.content, filetype="pdf") as pdf:
                text = " ".join(page.get_text() for page in pdf)
                assert "Protección" in text and "Firma de recepción" in text
                assert "Lentes claros" in text
    for item in client.get(ROOT + "/catalog").json():
        assert "CARPINTERO" in item["roles"]
        if item["code"] in {"irl", "pts"}:
            assert len(item["roles"]) >= 25
        else:
            assert item["roles"] == ["CARPINTERO"]


def test_edit_contract_preserves_automatic_values(env):
    client, _ = env
    headers = login(client, "a@example.cl")
    path = ROOT + "/formats/labor_contract"
    content = client.get(path).json()["content"]
    content["wording"] = {"hours": ["Sin jornada"]}
    payload = {"expected_revision": 0, "content": content}
    assert client.put(path, headers=headers, json=payload).status_code == 422
    content["wording"] = {"hours": ["Jornada de ", " horas. Distribución ", "."],
                          "safety_title": ["Sexta. Protección del equipo"]}
    client.put(path, headers=headers, json=payload).raise_for_status()
    from app.javiera_studio import Content, render_draft
    design = Content.model_validate(client.get(path).json()["content"])
    design.values.update({"contract.hours": "40", "contract.schedule": "Lunes a viernes"})
    with fitz.open(stream=render_draft("labor_contract", design), filetype="pdf") as pdf:
        text = " ".join(" ".join(page.get_text() for page in pdf).split())
        assert "Jornada de 40 horas. Distribución Lunes a viernes." in text
        assert "Sexta. Protección del equipo" in text


def test_preview_before_save_and_role_override(env):
    client, _ = env
    headers = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, headers)
    path = ROOT + "/formats/ppe_delivery"
    design = client.get(path + "?role=Soldador").json()
    content = design["content"]
    content["style"] = {"size": 11, "align": "center", "family": "serif", "accent": "#164773"}
    content["equipment"] = design["suggestions"]
    content["wording"] = {"manual": ["Marcar al recibir"]}
    result = client.post(path + "/preview", headers=headers, json=content)
    result.raise_for_status()
    with fitz.open(stream=result.content, filetype="pdf") as pdf:
        text = " ".join(page.get_text() for page in pdf)
        assert "Marcar al recibir" in text and "Máscara de soldar" in text and "BORRADOR" in text
    assert client.get(path + "?role=Soldador").json()["revision"] == 0
    client.put(path, headers=headers, json={"expected_revision": 0, "role": "Soldador",
                                            "content": content}).raise_for_status()
    drafts = ROOT + "/dossiers/" + dossier["id"] + "/drafts"
    for role, expected in (("Soldador", "Soldador"), ("", "CARPINTERO")):
        draft = client.post(drafts, headers=headers, json={"code": "ppe_delivery", "role": role, "guided": True}).json()
        assert draft["content"]["values"]["role"] == expected
        assert bool(draft["provenance"]["format"]) == bool(role)
    content["style"]["accent"] = "red;background:url(x)"
    assert client.post(path + "/preview", headers=headers, json=content).status_code == 422


def test_irl_automated_context_and_documentary_delete(env):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from sqlalchemy import select
    from app.javiera_studio import SECTIONS
    from app.javiera_v166_models import JavieraLocalPerson
    from app.ops_models import Worker, WorkerAssignment
    from test_platform import rut

    client, sessions = env
    headers = login(client, "a@example.cl")
    firm, person, dossier, payload = setup_dossier(client, headers)
    base = "/api/v1/javiera/v166"
    path = ROOT + "/dossiers/" + dossier["id"] + "/drafts"
    draft = client.post(path, headers=headers, json={"code": "irl", "guided": True}).json()
    values = draft["content"]["values"]
    today = datetime.now(ZoneInfo("America/Santiago")).date().isoformat()
    assert values["event.date"] == today
    assert not values["event.effective_start_date"]
    assert "event.effective_start_date" not in draft["status"]["missing_fields"]
    assert values["event.work_front"] == dossier["site_name"]
    # No false compliance or invented instructor when configuration is absent.
    for field in ("event.risk_matrix", "event.preventive_program", "event.instructor",
                  "event.emergency_plan", "event.hds_reference"):
        assert not values[field]
    assert not draft["status"]["can_issue"], draft["status"]
    assert any(error.startswith("event.hds_reference:") for error in draft["status"]["errors"])
    values.update({
        "event.instructor": "Persona QA, supervisión",
        "event.risk_matrix": "MIPER QA rev. 1",
        "event.preventive_program": "Programa QA rev. 2",
        "event.emergency_plan": "Plan QA, alarma A, ruta A, punto A, contacto QA",
        "event.hds_reference": f"Acta: QA-01 | Responsable: Persona QA | Fecha: {today} | Frente: {dossier['site_name']}",
    })
    section = next(b for b in draft["content"]["blocks"] if b["section"] == SECTIONS["irl"][3])
    section["text"] = "Sin productos ni sustancias aplicables: confirmado para tareas sintéticas QA."
    saved = client.put(ROOT + "/drafts/" + draft["id"], headers=headers,
                       json={"expected_revision": draft["revision"], "content": draft["content"]})
    assert saved.status_code == 200, saved.text
    saved = saved.json()
    assert saved["status"]["can_issue"], saved["status"]
    config = client.post(ROOT + "/drafts/" + draft["id"] + "/prevention-context",
                         headers=headers, json={"expected_revision": saved["revision"]})
    assert config.status_code == 200, config.text
    assert config.json()["saved"] == 6
    second = client.post(base + "/people", headers=headers, json={
        "company_id": firm["id"], "origin": "new", "name": "Otra Persona QA", "rut": rut(10000123)})
    assert second.status_code == 200, second.text
    second = second.json()
    payload["person_id"] = second["id"]
    other = client.post(base + "/dossiers", headers=headers, json=payload)
    assert other.status_code == 200, other.text
    other = other.json()
    other_path = ROOT + "/dossiers/" + other["id"]
    added = client.post(other_path + "/drafts", headers=headers, json={"code": "irl", "guided": True})
    assert added.status_code == 200, added.text
    added = added.json()
    for field in ("event.instructor", "event.work_front", "event.risk_matrix", "event.preventive_program",
                  "event.emergency_plan", "event.hds_reference"):
        assert added["content"]["values"][field] == values[field]
    assert added["content"]["values"]["worker.name"] == second["name"]
    assert not added["status"]["missing_fields"], added["status"]
    assert any(b["text"] == section["text"] for b in added["content"]["blocks"] if b["kind"] == "text")
    assert client.delete(ROOT + "/drafts/" + added["id"] + "?expected_revision=999", headers=headers).status_code == 409
    outside = login(client, "outside@example.cl")
    assert client.delete(other_path + "?expected_revision=1", headers=outside).status_code == 404
    headers = login(client, "a@example.cl")
    with sessions() as db:
        counts = [len(db.scalars(select(x)).all()) for x in (Worker, WorkerAssignment)]
    assert client.delete(ROOT + "/drafts/" + added["id"] + "?expected_revision=1", headers=headers).status_code == 200
    assert client.get(other_path + "/drafts", headers=headers).json() == []
    assert client.delete(other_path + "?expected_revision=1", headers=headers).status_code == 200
    assert client.get(base + "/dossiers/" + other["id"], headers=headers).status_code == 404
    with sessions() as db:
        assert db.get(JavieraLocalPerson, second["id"]) is None
        assert db.get(JavieraLocalPerson, person["id"]) is not None
        assert [len(db.scalars(select(x)).all()) for x in (Worker, WorkerAssignment)] == counts

def test_legacy_irl_blank_product_and_obsolete_metadata_are_recovered(env):
    from app.javiera_studio_models import JavieraStudioDraft
    from app.javiera_irl_dpr import PRODUCT
    from app.javiera_studio import SECTIONS
    client, sessions = env
    headers = login(client, "a@example.cl")
    _, _, dossier, _ = setup_dossier(client, headers)
    path = ROOT + "/dossiers/" + dossier["id"]
    created = client.post(path + "/drafts", headers=headers, json={"code": "irl", "guided": True})
    assert created.status_code == 200, created.text
    draft = created.json()
    with sessions.begin() as db:
        row = db.get(JavieraStudioDraft, draft["id"])
        data = dict(row.content)
        data["values"] = {**data["values"], "event.hds_reference": "", "event.emergency_plan": "no existe"}
        data["blocks"] = [{**b, "text": "\n\n".join(label+":\n" for label in PRODUCT)}
                          if b["section"] == SECTIONS["irl"][3] else b for b in data["blocks"]]
        row.content = data
    listed = client.get(path + "/drafts", headers=headers).json()[0]
    assert not listed["status"]["can_issue"], listed["status"]
    assert any(error.startswith("event.hds_reference:") for error in listed["status"]["errors"])
    assert not listed["content"]["values"]["event.hds_reference"]
    preview = client.get(ROOT + "/drafts/" + draft["id"] + "/pdf", headers=headers)
    assert preview.status_code == 200, preview.text
    import fitz
    with fitz.open(stream=preview.content, filetype="pdf") as pdf:
        text = " ".join(" ".join(page.get_text().split()) for page in pdf)
        assert "Antecedentes de la faena" not in text
        assert "no existe" not in text
    fields = next(x for x in client.get(ROOT + "/catalog", headers=headers).json() if x["code"] == "irl")["fields"]
    assert "event.hds_reference" in {f["key"] for f in fields}
    assert not {f["key"] for f in fields}.intersection({"event.emergency_plan","event.work_front","event.risk_matrix","event.preventive_program","event.effective_start_date","event.instructor"})

