"""Native format requirements must correspond to content, not historical Excel cells."""
from datetime import date
import fitz
from app.javiera_formats import initial
from test_control_api import env
from app.javiera_studio import catalog, required_fields, render_draft, status

REFS = {
    "labor_contract": {"extra.employer_city"},
    "transfer_addendum": {"extra.employer_city"},
    "sworn_declaration": {"extra.representative_nationality", "extra.employer_address", "extra.employer_city", "extra.specialty"},
    "internal_rules_receipt": {"extra.employer_commune", "extra.employer_city", "extra.regulation_version", "extra.regulation_type", "extra.regulation_reference"},
    "pts": {"extra.representative_name", "extra.representative_rut"},
    "pts_receipt": {"extra.representative_name", "extra.representative_rut"},
}


def test_native_simplifies_only_unused_legacy_cells():
    for code, unused in REFS.items():
        content = initial(code, {})
        assert not unused.intersection(required_fields(code))
        assert unused <= set(content.values)
        assert not unused.intersection(status(code, content)["missing_fields"])


def test_regulation_receipt_before_effective_date_is_not_falsely_blocked():
    content = initial("internal_rules_receipt", {})
    content.values.update({"event.date": "2026-11-01",
                           "extra.regulation_effective_date": "2026-12-01"})
    assert not any(error.startswith("event.date:") for error in status("internal_rules_receipt", content)["errors"])
    assert "reglamento vigente" not in content.blocks[0].text


def test_all_non_irl_document_previews_render():
    for document in catalog():
        code = document["code"]
        if code == "irl":
            continue
        content = initial(code, {})
        for f in document["fields"]:
            if f["required"]:
                content.values[f["key"]] = ("2026-12-01" if f["type"] == "date"
                    else "2026-11" if f["type"] == "month" else next(iter(f["options"]))
                    if f["type"] == "select" else "Ejemplo de control")
        if code == "ppe_delivery":
            content.values["event.epp_items"] = "[ ] Casco de seguridad\n[ ] Guantes de seguridad"
        for block in content.blocks:
            if not block.text:
                block.text = "Contenido sintético para prueba de impresión."
        with fitz.open(stream=render_draft(code, content), filetype="pdf") as pdf:
            assert pdf.page_count >= 1
            text = "".join(page.get_text() for page in pdf)
            assert "BORRADOR - NO VALIDADO" in text
            if code == "ppe_delivery":
                assert "Observaciones" in text and "Talla" in text
                assert "Casco de seguridad" in text


def test_bulk_format_only_updates_appearance_and_rejects_stale_selection(env):
    from test_control_api import login
    client, _ = env
    headers = login(client, "a@example.cl")
    path = "/api/v1/javiera/studio/formats/"
    original = client.get(path + "transfer_addendum").json()
    body = {"targets": [{"code": "transfer_addendum", "expected_revision": original["revision"]},
                        {"code": "labor_contract", "expected_revision": 0}],
            "style": {"accent": "#185c4e"}, "header": "Encabezado QA", "footer": ""}
    response = client.post(path + "bulk-design", headers=headers, json=body)
    assert response.status_code == 200, response.text
    assert response.json()["updated"] == 2
    updated = client.get(path + "transfer_addendum").json()
    assert updated["content"]["title"] == original["content"]["title"]
    assert updated["content"]["blocks"] == original["content"]["blocks"]
    assert updated["content"]["wording"] == original["content"]["wording"]
    assert updated["content"]["header"] == "Encabezado QA"
    assert updated["content"]["values"] == {}
    assert client.post(path + "bulk-design", headers=headers, json=body).status_code == 409

def test_regulation_receipt_without_registered_edition_can_be_prepared_for_signature():
    from unicodedata import normalize
    content = initial("internal_rules_receipt", {
        "worker": {"name": "Persona QA", "rut": "10000112-8"},
        "employer": {"name": "Empresa QA", "rut": "10000111-K"},
        "site": {"name": "Obra QA"}, "event": {"date": "2026-12-30"},
    })
    assert status("internal_rules_receipt", content)["can_issue"]
    with fitz.open(stream=render_draft("internal_rules_receipt", content), filetype="pdf") as pdf:
        text = normalize("NFKC", "".join(page.get_text() for page in pdf))
        assert "completar antes de firmar" in text
        assert "BORRADOR - NO VALIDADO" in text
