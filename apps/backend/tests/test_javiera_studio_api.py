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
    for key, value in [("role", "Soldador"), ("extra.activity", "Izaje")]:
        incompatible = deepcopy(a["content"])
        incompatible["values"][key] = value
        result = client.put(url, headers=headers, json={"content": incompatible, "expected_revision": 1})
        assert result.status_code == 409, result.text
    edited = deepcopy(a["content"])
    edited["values"]["custom.herramienta"] = "Valor de prueba"
    edited["values"]["worker.name"] = "Nombre editado en borrador"
    payload = {"content":edited,"expected_revision":a["revision"]}
    changed = client.put(url, headers=headers, json=payload)
    assert changed.status_code == 200, changed.text
    assert "custom.herramienta" not in changed.json()["status"]["missing_fields"]
    assert client.put(url, headers=headers, json=payload).status_code == 409
    pdf = client.get(url+"/pdf")
    assert pdf.status_code == 200, pdf.text
    with fitz.open(stream=pdf.content, filetype="pdf") as result:
        assert "BORRADOR" in result[0].get_text()
    old = client.get("/api/v1/javiera/v166/dossiers/"+dossier["id"]).json()
    assert old["person_name"] == dossier["person_name"]
    assert old["revision"] == dossier["revision"]

    login(client, "outside@example.cl")
    assert client.get(drafts).status_code == 404
    assert client.get(url+"/pdf").status_code == 404
    assert client.get(path+"?role=Carpintero&activity=corte").json()["revision"] == 0


def test_induction_allows_data_but_never_generic_layout_or_pdf(env):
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
    assert client.put(url, headers=headers, json={"expected_revision":2,"content":content}).status_code == 409
    assert client.get(url+"/pdf").status_code == 409
    default = client.get(ROOT+"/formats/induction").json()
    assert client.put(ROOT+"/formats/induction", headers=headers,
                      json={"expected_revision":0,"content":default["content"]}).status_code == 409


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
