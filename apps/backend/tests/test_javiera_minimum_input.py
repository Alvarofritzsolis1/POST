"""Regression: digitized references and handwritten signatures are not blockers."""
from app.javiera_studio import document_fields, required_fields


def test_irl_references_and_instructor_remain_available_but_not_required():
    optional = {"event.risk_matrix", "event.preventive_program", "event.instructor",
                "event.effective_start_date", "event.work_front", "event.emergency_plan",
                "event.hds_reference"}
    assert optional <= set(document_fields("irl"))
    assert not optional & set(required_fields("irl"))
    assert {"worker.name", "worker.rut", "role"} <= set(required_fields("irl"))


def test_receipt_can_be_printed_for_physical_signature_without_instructor_or_galant_folio():
    optional = {"event.instructor", "event.pts_folio"}
    assert optional <= set(document_fields("pts_receipt"))
    assert not optional & set(required_fields("pts_receipt"))
    assert {"worker.name", "worker.rut"} <= set(required_fields("pts_receipt"))
