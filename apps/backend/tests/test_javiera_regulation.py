from collections import Counter
import re
import fitz
import pytest
from app.javiera_regulation import (SOURCE, PAGE_COUNT, FIELDS, BODY_REFERENCE, INLINE_REFERENCE, render_regulation, source_fingerprint, CONTACT_PAGE, CONTACT_MARKER)
from app.javiera_paper import A4, SCALE, letter_rect_to_a4

VALUES = {"name": "Constructora Modelo SpA", "rut": "10.000.111-K",
          "specialty": "Carpintería", "address": "Avenida Modelo 145, Concepción",
          "email": "empresa@example.invalid", "administrator": "Organismo de ejemplo", "other_measures": "Canal confidencial de consulta QA",
          "complaint_contact": "Persona Designada de Prueba"}


def words(text):
    return Counter(re.findall(r"\w+", text.lower()))


LONG_VALUES = {**VALUES,
    "name": ("CONSTRUCTORA SERVICIOS INTEGRALES DE INGENIERÍA Y MONTAJES INDUSTRIALES DEL SUR LIMITADA "*3)[:240].strip(),
    "specialty": ("INSTALACIONES ELÉCTRICAS Y SISTEMAS DE BAJA TENSIÓN "*5)[:240].strip(),
    "address": ("AVENIDA LIBERTADOR BERNARDO O'HIGGINS 1234 OFICINA 1204 CONCEPCIÓN REGIÓN DEL BIOBÍO "*3)[:240].strip()}


def compact(text):
    return "".join(text.split())


@pytest.mark.parametrize("values",[VALUES,LONG_VALUES],ids=["normal","long"])
def test_regulation_preserves_every_body_page(values):
    assert source_fingerprint() == "1f89f3904e1bb9e85828c33106d20b688df603ff1e9bcba41b41a11b649c0fec"
    data = render_regulation(values, fewer_than_ten=True)
    with fitz.open(SOURCE) as source, fitz.open(stream=data, filetype="pdf") as rendered:
        assert len(source) == len(rendered) == PAGE_COUNT
        for key, value in values.items():
            if key not in ("other_measures", "complaint_contact"):
                assert compact(value) in compact(rendered[0].get_text()), key
        for index, (before, after) in enumerate(zip(source, rendered)):
            text = after.get_text()
            assert not any(token in text for token in FIELDS)
            assert CONTACT_MARKER not in text
            assert abs(after.rect.width-A4[0]) < 1 and abs(after.rect.height-A4[1]) < 1
            assert "XXXXX" not in text
            assert compact(values["name"]) in compact(text),index+1
            assert compact(values["name"]) in compact(after.get_textbox(letter_rect_to_a4(fitz.Rect(0, 18, before.rect.width, 90)))), index+1
            if index:
                area = fitz.Rect(0, 90, before.rect.width, before.rect.height)
                expected = before.get_textbox(area).replace("[RAZON SOCIAL]", "")
                expected = re.sub(r"EMPRESA\s+CONTRATISTA\s+XXXXX", "", expected)
                actual = after.get_textbox(letter_rect_to_a4(area)).replace(values["name"], "").replace(BODY_REFERENCE, "").replace(INLINE_REFERENCE, "")
                if index == 74:
                    assert "Especificar aquí" not in text
                    assert values["other_measures"] in text
                    expected = expected.replace("Especificar aquí", "")
                    actual = actual.replace(values["other_measures"], "")
                if index == CONTACT_PAGE:
                    assert text.count(values["complaint_contact"]) == 2
                    expected = expected.replace(CONTACT_MARKER, "")
                    actual = actual.replace(values["complaint_contact"], "")
                assert words(expected) == words(actual), index + 1
            else:
                # Cover's six value rows have no intersections with their
                # neighboring labels, even for 240-character strings.
                previous = fitz.TOOLS.set_small_glyph_heights()
                try:
                    fitz.TOOLS.set_small_glyph_heights(True)
                    spans = [span for block in after.get_text("dict")["blocks"]
                             for line in block.get("lines",[]) for span in line["spans"]]
                finally:
                    fitz.TOOLS.set_small_glyph_heights(previous)
                for i,span in enumerate(spans):
                    for other in spans[i+1:]:
                        assert not (fitz.Rect(span["bbox"]) & fitz.Rect(other["bbox"])).get_area() > 2, (span["text"], other["text"])
                assert min(span["size"] for span in spans) >= 9 * SCALE - .02


def test_regulation_fails_closed():
    for measure in ("", "Especificar aquí", "W"*60, "línea\nsegunda"):
        with pytest.raises(ValueError, match="medidas"):
            render_regulation({**VALUES,"other_measures":measure}, fewer_than_ten=True)
    for contact in ("", "Pendiente", "no aplica", "A"*120):
        with pytest.raises(ValueError, match="persona designada|responsable"):
            render_regulation({**VALUES, "complaint_contact": contact}, fewer_than_ten=True)
    with pytest.raises(ValueError, match="menos de diez"):
        render_regulation(VALUES, fewer_than_ten=False)
    with pytest.raises(ValueError):
        render_regulation({**VALUES, "email": ""}, fewer_than_ten=True)

