"""Public validation is structured and never serializes unexpected exceptions."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from app.javiera_irl_dpr import COLUMNS, PRODUCT, WORK, components, components_result
from app.javiera_studio import SECTIONS, seed_content, status


def block(title, text="", kind="text", rows=None):
    return SimpleNamespace(section=title, title=title, text=text, kind=kind, rows=rows or [])


def irl_sample(rows, work_text=None):
    work, _, _, products, _ = SECTIONS["irl"]
    return SimpleNamespace(blocks=[
        block(work, work_text if work_text is not None else "\n".join(
            x + ":\nAntecedente sintético QA" for x in WORK)),
        block(products, "\n".join(x + ":\nAntecedente sintético QA" for x in PRODUCT)),
        block("Matriz IRL · riesgos y medidas", kind="table", rows=[COLUMNS, *rows]),
    ])


class PublicValidationTests(TestCase):
    def test_irl_preserves_specific_validation(self):
        draft = irl_sample([["Actividad QA", "Peligro QA", "", ""]])
        result, message = components_result(draft)
        self.assertIsNone(result)
        self.assertEqual(message, "Fila 1 de la matriz. Falta completar Riesgo y Medida preventiva.")
        with self.assertRaisesRegex(ValueError, "Fila 1"):
            components(draft)

    def test_irl_wrapper_and_structured_result_agree(self):
        draft = irl_sample([["Actividad QA", "Peligro QA", "Riesgo QA", "Control QA"]])
        result, message = components_result(draft)
        self.assertIsNone(message)
        self.assertEqual(result, components(draft))
        _, error = components_result(irl_sample([["a","b","c","d"]],work_text="Incompleto QA"))
        self.assertIn("Completa los apartados en orden", error)

    def test_epp_internal_exception_not_exposed(self):
        content = seed_content("ppe_delivery", {})
        content.values["event.epp_items"] = "1 casco"
        sentinel = "PRIVATE_STACK_TRACE_QA"
        with patch("app.javiera_studio.native_delivery_items", side_effect=ValueError(sentinel)):
            errors = status("ppe_delivery",content)["errors"]
        self.assertTrue(any(error.startswith("event.epp_items:") for error in errors))
        self.assertFalse(any(sentinel in error for error in errors))
