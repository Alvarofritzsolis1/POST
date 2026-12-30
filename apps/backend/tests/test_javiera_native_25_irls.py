"""Exercise every bundled IRL, without claiming real-world validation."""
import fitz
import pytest

from app.javiera_studio_catalog import catalog_reference
from app.javiera_studio import import_reference, render_document, status, SECTIONS, studio_role, _references
from app.javiera_formats import initial, integrate
from app.javiera_irl_dpr import components, PRODUCT, _key
from app.javiera_irl_corrective_drafts import CARPINTERO_ROW40_DRAFT

SOURCE = catalog_reference()
ROLES = sorted({studio_role(r["cargo"]) for r in SOURCE["matrices"] if r["kind"] == "IRL"})


def test_irl_catalog_size():
    assert len(ROLES) == 25


@pytest.mark.parametrize("role", ROLES)
def test_each_irl_renders_every_risk(role):
    form = initial("irl", {
        "role": role, "worker": {"name": "Persona QA", "rut": "10000112-8"},
        "employer": {"name": "Empresa QA", "rut": "10000111-K"}, "site": {"name": "Obra QA"},
        "event": {"date": "2026-12-23", "effective_start_date": "2026-12-24",
                  "risk_matrix": "MIPER QA rev 1", "preventive_program": "Programa QA rev 1",
                  "work_front": "Frente QA", "emergency_plan": "Plan QA",
                  "hds_reference": "HDS QA", "instructor": "Instructor QA"},
    })
    integrate(form, "irl", import_reference("irl", role, SOURCE))
    hds = next(b for b in form.blocks if b.section == SECTIONS["irl"][3])
    records, _ = _references("irl", role, SOURCE)
    chemicals = [r["sections"] for r in records if r["kind"] == "SUSTANCIAS"]
    if chemicals:
        assert len(chemicals) == 1
        hds.text = "\n\n".join(f"{label}:\n{value}" for label, value in zip(PRODUCT, chemicals[0]))
    else:
        assert role == "PAISAJISTA"
        hds.text = "Sin productos ni sustancias aplicables: Caso de prueba sintético sin productos."
    for block in form.blocks:
        if block.kind == "table":
            for row in block.rows[1:]:
                if not row[2].strip() and not row[3].strip():
                    assert role == "CARPINTERO"
                    row[2] = CARPINTERO_ROW40_DRAFT["risk_suggestion"]
                    row[3] = CARPINTERO_ROW40_DRAFT["controls_suggestion"]
    assert status("irl", form)["can_issue"]
    _, _, rows, _ = components(form)
    assert len(rows) == sum(r["kind"] == "IRL" for r in records)
    with fitz.open(stream=render_document("irl", form, folio="QA"), filetype="pdf") as pdf:
        alltext = _key("".join(page.get_text() for page in pdf))
        assert all(_key(value) in alltext for row in rows for value in row)
        assert _key("Antecedentes de la faena") not in alltext
        assert _key("Plan QA") in alltext
        assert all(page.rect.width > 0 and page.rect.height > 0 for page in pdf)



@pytest.mark.parametrize("role", ROLES)
def test_each_pts_renders_all_technical_stages(role):
    from app.javiera_pts_profiles import profiles, apply_profile
    from app.javiera_studio import _glyphs
    assert set(profiles()) == set(ROLES)
    form = initial("pts", {
        "role": role, "worker": {"name": "Persona QA", "rut": "10000112-8"},
        "employer": {"name": "Empresa QA", "rut": "10000111-K"}, "site": {"name": "Obra QA"},
        "event": {"date": "2026-12-23", "pts_code": "PTS-QA", "pts_version": "1",
                  "technical_owner": "Instructor QA", "work_front": "Frente QA",
                  "risk_matrix": "MIPER QA", "control_references": "Planos QA",
                  "emergency_plan": "Plan de emergencia QA", "pts_scope": "Alcance sintético QA",
                  "stop_conditions": "Detener prueba QA", "work_closeout": "Cierre QA"},
    }, "Actividad QA")
    apply_profile(form, profiles()[role])
    assert status("pts", form)["can_issue"]
    with fitz.open(stream=render_document("pts", form, folio="QA"), filetype="pdf") as pdf:
        text = _glyphs("".join(page.get_text() for page in pdf))
        for step in profiles()[role]["stages"]:
            assert all(_glyphs(value) in text for value in step)
