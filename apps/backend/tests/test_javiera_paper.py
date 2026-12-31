import fitz
import pytest

from app.javiera_paper import A4, LETTER, letter_rect_to_a4, normalize_letter_pages


def test_letter_to_a4_preserves_text_and_editable_widget():
    with fitz.open() as doc:
        page = doc.new_page(width=LETTER[0], height=LETTER[1])
        page.insert_text((70, 100), "QA - prueba de impresión")
        widget = fitz.Widget()
        widget.field_name = "prueba"
        widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
        widget.rect = fitz.Rect(70, 160, 240, 190)
        page.add_widget(widget)
        raw = doc.tobytes()
    with fitz.open(stream=raw, filetype="pdf") as doc:
        old = doc[0].get_text()
        normalize_letter_pages(doc)
        normalize_letter_pages(doc)  # idempotent
        raw = doc.tobytes(garbage=4, deflate=True)
    with fitz.open(stream=raw, filetype="pdf") as doc:
        page = doc[0]
        assert abs(page.rect.width-A4[0]) < 1 and abs(page.rect.height-A4[1]) < 1
        assert page.get_text() == old
        actual = next(page.widgets())
        assert actual.field_name == "prueba"
        expected = letter_rect_to_a4(widget.rect)
        assert max(abs(a-b) for a,b in zip(actual.rect,expected)) < .02
        actual.field_value = "Dato QA"
        actual.update()
        assert next(page.widgets()).field_value == "Dato QA"


def test_unexpected_paper_size_is_rejected():
    with fitz.open() as doc:
        doc.new_page(width=500, height=500)
        with pytest.raises(ValueError, match="Formato"):
            normalize_letter_pages(doc)
