from collections import Counter
import re
import fitz
import pytest
from app.javiera_regulation import SOURCE, PAGE_COUNT, FIELDS, render_regulation

VALUES = {"name": "Constructora Modelo SpA", "rut": "10.000.111-K",
          "specialty": "Carpintería", "address": "Avenida Modelo 145, Concepción",
          "email": "empresa@example.invalid", "administrator": "Organismo de ejemplo"}


def words(text):
    return Counter(re.findall(r"\w+", text.lower()))


def test_regulation_preserves_every_body_page():
    data = render_regulation(VALUES, fewer_than_ten=True)
    with fitz.open(SOURCE) as source, fitz.open(stream=data, filetype="pdf") as rendered:
        assert len(source) == len(rendered) == PAGE_COUNT
        for key, value in VALUES.items():
            assert value in rendered[0].get_text(), key
        for index, (before, after) in enumerate(zip(source, rendered)):
            text = after.get_text()
            assert not any(token in text for token in FIELDS)
            assert "XXXXX" not in text
            assert VALUES["name"] in text
            if index:
                area = fitz.Rect(0, 90, before.rect.width, before.rect.height)
                expected = before.get_textbox(area).replace("[RAZON SOCIAL]", "")
                expected = re.sub(r"EMPRESA\s+CONTRATISTA\s+XXXXX", "", expected)
                actual = after.get_textbox(area).replace(VALUES["name"], "")
                assert words(expected) == words(actual), index + 1


def test_regulation_fails_closed():
    with pytest.raises(ValueError, match="menos de diez"):
        render_regulation(VALUES, fewer_than_ten=False)
    with pytest.raises(ValueError):
        render_regulation({**VALUES, "email": ""}, fewer_than_ten=True)
