"""Original-format preview only applies linked fields to an isolated data copy."""
from types import SimpleNamespace

import fitz

from app import javiera_studio_original as original
from app.javiera_v166_models import JavieraLocalDossier
from javiera_compat import env
from test_control_api import login
from test_javiera_v166 import setup_dossier

ROOT = "/api/v1/javiera/studio"


def _draft(client, headers):
    _, _, dossier, _ = setup_dossier(client, headers)
    created = client.post(ROOT + "/dossiers/" + dossier["id"] + "/drafts", headers=headers,
                          json={"code": "transfer_addendum"})
    assert created.status_code == 200, created.text
    draft = created.json()
    url = ROOT + "/drafts/" + draft["id"]
    draft["content"]["values"].update({
        "worker.name": "Persona del borrador", "event.date": "2026-11-08",
        "extra.employer_city": "Coronel", "extra.site_address": "Calle Uno",
        "extra.representative_name": "Representante de prueba",
        "contract.transfer_date": "2026-11-17",
    })
    conflict = client.put(url, headers=headers, json={"expected_revision": 1, "content": draft["content"]})
    assert conflict.status_code == 409
    draft["content"]["values"]["worker.name"] = "Persona Documental Sintética"
    saved = client.put(url, headers=headers, json={"expected_revision": 1, "content": draft["content"]})
    assert saved.status_code == 200, saved.text
    return dossier, url + "/original-pdf"


def test_original_requires_revision_publication_and_organization(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    dossier, url = _draft(client, headers)
    payload = {"expected_revision": 2}
    assert client.post(url, headers=headers, json={"expected_revision": 1}).status_code == 409
    assert client.post(url, headers=headers, json={**payload, "values": {}}).status_code == 422
    unpublished = client.post(url, headers=headers, json=payload)
    assert unpublished.status_code == 409 and "publicado" in unpublished.text
    with sessions.begin() as db:
        db.get(JavieraLocalDossier, dossier["id"]).revision += 1
    stale = client.post(url, headers=headers, json=payload)
    assert stale.status_code == 409 and "expediente" in stale.text
    other = login(client, "outside@example.cl")
    assert client.post(url, headers=other, json=payload).status_code == 404
    denied = login(client, "c@example.cl")
    assert client.post(url, headers=denied, json=payload).status_code == 403


def test_original_preview_projection_hash_and_redaction(env, monkeypatch, tmp_path):
    monkeypatch.setattr(original, "root_for", lambda org: tmp_path)
    client, _ = env
    headers = login(client, "a@example.cl")
    dossier, url = _draft(client, headers)
    payload = {"expected_revision": 2}
    book = SimpleNamespace(revision=9, sha256="a" * 64)
    base = {"worker": {"name": "Nombre del expediente"}, "role": "CARPINTERO",
            "contract": {"transfer_date": "2026-11-09"}}
    item = {"can_issue": False}
    monkeypatch.setattr(original, "_publication", lambda *a: book)
    monkeypatch.setattr(original, "_status", lambda *a: (item, base, None))
    monkeypatch.setattr(original, "raw_for", lambda *a: b"published")
    monkeypatch.setattr(original, "original_for", lambda *a: b"source")
    assert client.post(url, headers=headers, json=payload).status_code == 409
    item["can_issue"] = True
    with fitz.open() as doc:
        doc.new_page().insert_text((20, 20), "BORRADOR")
        binary = doc.tobytes()
    report = {"sha256": original.digest(binary), "preview_source_sha256": "b" * 64}

    def render(raw, code, data, org, cache, **kwargs):
        assert raw == b"published" and code == "transfer_addendum"
        assert kwargs == {"preview": True, "reference": b"source", "dossier_id": dossier["id"],
                          "template_revision": 9}
        assert data["worker"]["name"] == "Persona Documental Sintética"
        assert data["contract"]["transfer_date"] == "2026-11-09"
        assert "blocks" not in data
        return binary, report

    monkeypatch.setattr(original, "cached_pdf", render)
    response = client.post(url, headers=headers, json=payload)
    assert response.status_code == 200 and response.content == binary
    assert response.headers["X-Javiera-Workbook-SHA256"] == book.sha256
    assert "no-store" in response.headers["Cache-Control"]
    assert base["worker"]["name"] == "Nombre del expediente"
    report["sha256"] = "0" * 64
    assert client.post(url, headers=headers, json=payload).status_code == 409

    def fail(*args, **kwargs):
        raise original.LayoutError("sensitive-private-source-value")

    monkeypatch.setattr(original, "cached_pdf", fail)
    error = client.post(url, headers=headers, json=payload)
    assert error.status_code == 422 and "sensitive-private-source-value" not in error.text
