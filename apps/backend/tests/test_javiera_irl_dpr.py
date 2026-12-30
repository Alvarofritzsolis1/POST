import json
import re

import fitz
import pytest

from app.javiera_formats import initial, integrate
from app.javiera_irl_dpr import BASE, PRODUCT, _key, components
from app.javiera_studio import SECTIONS, import_reference, render_document, render_draft
from app.javiera_studio_catalog import catalog_reference


def form(role):
    data = {
        "role": role,
        "event": {"date": "2026-11-15"},
        "worker": {"name": "Persona de prueba", "rut": "10.000.112-8"},
        "employer": {"name": "Empresa de prueba", "rut": "10.000.111-K"},
        "site": {"name": "Obra de prueba"},
    }
    irl = initial("irl", data)
    integrate(irl, "irl", import_reference("irl", role, catalog_reference()))
    product = next(block for block in irl.blocks if block.section == SECTIONS["irl"][3])
    product.text = "\n".join(f"{label}:\nDato de prueba" for label in PRODUCT)
    return irl


def test_private_values_are_not_in_the_master():
    source = BASE.read_text(encoding="utf-8")
    data = json.loads(source)
    assert not re.search(r"\d{1,2}\.\d{3}\.\d{3}-[0-9K]|\d{2}/\d{2}/\d{4}", source)
    assert len(data["rules"]) == 13
    assert "Grupo Sanguíneo" not in source
    assert not BASE.with_suffix(".pdf").exists()


def test_dpr_sections_and_dynamic_text_survive():
    irl = form("ESTRUCTURERO METÁLICO")
    work, hds, rows, _ = components(irl)
    assert (len(work), len(hds), len(rows)) == (5, 12, 13)
    for raw, marker in [
        (render_document("irl", irl, folio="QA"), "Folio QA"),
        (render_draft("irl", irl), "BORRADOR"),
    ]:
        with fitz.open(stream=raw, filetype="pdf") as pdf:
            pages = [p.get_text() for p in pdf]
            assert len(pages) == 11
            for i, page in enumerate(pages, 1):
                assert (
                    "DPR-IRL-03" in page and marker in page and f"Página: {i} " in page
                )
            assert "15/11/2026" in pages[0]
            assert "Artículo 15" in pages[0]
            assert "Obra de prueba" in pages[1]
            for i, row in enumerate(rows):
                for value in row:
                    assert _key(value) in _key(pages[2 + min(i // 3, 3)])
            data = json.loads(BASE.read_text(encoding="utf-8"))
            for value in work:
                assert _key(value) in _key(pages[1])
            for group in data["rules"]:
                for value in group:
                    assert _key(value) in _key("".join(pages[7:10]))
            for value in [*data["duties"], data["declaration"]]:
                assert _key(value) in _key(pages[-1])
            for value in hds:
                assert "".join(value.split()) in "".join(pages[6].split())
            assert all("Antecedentes de la faena" not in page for page in pages)
            rules = "".join(pages[7:]).split("NORMAS GENERALES DE SEGURIDAD", 1)[1]
            assert set(re.findall(r"(?m)^(\d+)\.-", rules)) == {
                str(i) for i in range(1, 14)
            }
            assert "Obligaciones preventivas del trabajador" in pages[-1]
            assert (
                "Persona de prueba" in pages[-1]
                and "ESTRUCTURERO METÁLICO" in pages[-1]
            )


def test_extra_rows_expand_the_form_and_do_not_displace_signature():
    irl = form("GASFITER")
    assert len(components(irl)[2]) == 26
    with fitz.open(
        stream=render_document("irl", irl, folio="QA"), filetype="pdf"
    ) as pdf:
        assert len(pdf) == 14
        assert "FIRMA TRABAJADOR" in pdf[-1].get_text()
        assert "Página: 14" in pdf[-1].get_text()


def test_no_compact_issuance_if_a_component_is_missing():
    irl = form("ESTRUCTURERO METÁLICO")
    next(b for b in irl.blocks if b.section == SECTIONS["irl"][3]).text = "Incompleto"
    with pytest.raises(ValueError):
        render_document("irl", irl, folio="QA")


def test_deployment_native_pdf_probe():
    from app.deploy_verify import verify_native_pdf

    verify_native_pdf()


def test_irl_custom_wording_stays_in_this_copy():
    irl = form("ESTRUCTURERO METÁLICO")
    irl.wording = {"rule.0.0": ["Control de riesgos locales"], "signature.0": ["Firma de la persona"],
                   "declaration": ["Constancia de prueba"]}
    irl.style.accent = "#123456"
    with fitz.open(stream=render_draft("irl", irl), filetype="pdf") as pdf:
        text = " ".join(page.get_text() for page in pdf)
        assert "Control de riesgos locales" in text
        assert "Firma de la persona" in text
        assert "Constancia de prueba" in text
    assert not form("ESTRUCTURERO METÁLICO").wording
