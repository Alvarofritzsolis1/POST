import re

import fitz
import pytest

from app.javiera_formats import initial, integrate
from app.javiera_irl_dpr import BASE, components
from app.javiera_studio import import_reference, render_document, render_draft, SECTIONS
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
    return irl


def test_private_values_are_not_in_the_master():
    with fitz.open(BASE) as pdf:
        assert len(pdf) == 14
        assert not pdf.metadata.get("author")
        for page in pdf:
            assert not re.search(
                r"\d{1,2}\.\d{3}\.\d{3}-[0-9K]|\d{2}/\d{2}/\d{4}", page.get_text()
            )
            assert not page.get_images() and not list(page.annots() or [])
        assert not pdf[0].get_text(clip=(17, 225, 570, 333)).strip()
        assert not pdf[-1].get_text(clip=(17, 635, 570, 685)).strip()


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
            assert len(pages) == 14
            for i, page in enumerate(pages, 1):
                assert (
                    "DPR-IRL-03" in page and marker in page and f"Página: {i}\n" in page
                )
            assert "15/11/2026" in pages[0]
            assert "articulo Nº 15" in pages[0]
            assert "Obra de prueba" in pages[1]
            for i, row in enumerate(rows):
                for value in row:
                    assert "".join(value.split()) in "".join(pages[2 + i // 4].split())
            for value in hds:
                assert "".join(value.split()) in "".join(pages[6].split())
            for num in range(8, 16):
                assert f"{num:02}" in pages[7] + pages[8]
            rules = "".join(pages[8:]).split("NORMAS GENERALES DE SEGURIDAD")[1]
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
        assert len(pdf) == 17
        assert "FIRMA TRABAJADOR" in pdf[-1].get_text()
        assert "Página: 17" in pdf[-1].get_text()


def test_no_compact_issuance_if_a_component_is_missing():
    irl = form("ESTRUCTURERO METÁLICO")
    next(b for b in irl.blocks if b.section == SECTIONS["irl"][3]).text = "Incompleto"
    with pytest.raises(ValueError):
        render_document("irl", irl, folio="QA")
