"""Regression: digitized references and handwritten signatures are not blockers."""
from app.javiera_studio import document_fields, required_fields


def test_irl_references_and_instructor_remain_available_but_not_required():
    optional = {"event.risk_matrix", "event.preventive_program", "event.instructor"}
    assert optional <= set(document_fields("irl"))
    assert not optional & set(required_fields("irl"))
    assert {"worker.name", "worker.rut", "role", "event.emergency_plan",
            "event.hds_reference"} <= set(required_fields("irl"))


def test_receipt_can_be_printed_for_physical_signature_without_typing_instructor():
    assert "event.instructor" in document_fields("pts_receipt")
    assert "event.instructor" not in required_fields("pts_receipt")
    assert {"worker.name", "worker.rut", "event.pts_folio"} <= set(required_fields("pts_receipt"))
