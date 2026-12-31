from unicodedata import normalize

import fitz

from app.javiera_formats import initial
from app.javiera_pts_profiles import apply_profile, profiles, technical_profile
from app.javiera_studio import render_draft, studio_role
from app.javiera_studio_catalog import catalog_reference


def compact(text):
    return "".join(normalize("NFKC", text).split())


def test_every_catalog_role_has_distinct_verified_printable_stages(tmp_path):
    roles = list(dict.fromkeys(
        studio_role(row["cargo"]) for row in catalog_reference()["matrices"] if row["kind"] == "IRL"
    ))
    assert len(roles) == 25 and set(roles) == set(profiles())
    assert len({tuple(tuple(stage) for stage in profile["stages"]) for profile in profiles().values()}) == 25
    for number, role in enumerate(roles, 1):
        profile = technical_profile(role)
        content = initial("pts", {
            "role": role,
            "site": {"name": "Obra Mirador del Sur"},
            "employer": {"name": "Constructora Bosque Sur SpA", "rut": "10.000.111-K"},
            "event": {
                "date": "2026-12-01", "pts_code": f"PTS-QA-{number:02}", "pts_version": "1",
                "technical_owner": "Jefatura de terreno ficticia",
                "work_front": "Frente demostrativo",
                "risk_matrix": f"MIPER-QA-{number:02}, rev. 1",
                "pts_scope": profile["scope"],
                "control_references": "Caso ilustrativo. Individualizar planos, permisos y controles vigentes antes de ejecutar.",
                "emergency_plan": "Caso ilustrativo. Completar alarma, ruta y contacto del frente.",
                "stop_conditions": "Caso ilustrativo. La supervisión documenta la corrección antes de autorizar la reanudación.",
                "work_closeout": profile["stages"][-1][-1],
            },
        }, profile["stages"][0][0] + " y etapas siguientes")
        content.header = "MUESTRA TÉCNICA · DATOS FICTICIOS · PENDIENTE DE VALIDACIÓN EN OBRA"
        apply_profile(content, profile)
        pdf = render_draft("pts", content)
        path = tmp_path / f"{number:02}-{role.replace('/', '-')}.pdf"
        path.write_bytes(pdf)
        with fitz.open(stream=pdf, filetype="pdf") as proof:
            pages = [compact(page.get_text()) for page in proof]
            assert all(compact(f"PTS-QA-{number:02}") in page for page in pages), role
            assert 2 <= len(pages) <= 6, role
            assert "Verificaciónalcierre" in pages[-1] and "Responsabletécnico" in pages[-1], role
            for step, hazards, controls, evidence in profile["stages"]:
                assert any(all(compact(value) in page for value in (step, hazards, controls, evidence))
                           for page in pages), (role, step)
            assert compact(profile["resources"]) in "".join(pages), role


def test_aliases_resolve_to_the_intended_profiles():
    assert technical_profile("Maestro albañil") is technical_profile("ALBAÑIL")
    assert technical_profile("Carpintería en terminaciones") is not technical_profile("Carpintero")
    assert technical_profile("ELETRICO") is technical_profile("Eléctrico")
    assert technical_profile("Cargo personalizado") is None


def test_pts_receipt_preserves_complete_source_folio():
    folio = "3ca8abfc-5a8d-561a-8538-e072f6c7830d"
    content = initial("pts_receipt", {
        "role": "GASFITER",
        "site": {"name": "Obra de prueba"},
        "employer": {"name": "Empresa de prueba", "rut": "10.000.111-K"},
        "worker": {"name": "Trabajador de prueba", "rut": "11.111.111-1"},
        "event": {"date": "2026-12-01", "pts_folio": folio, "pts_code": "PTS-QA-01",
                  "pts_version": "1", "pts_title": "Procedimiento de trabajo seguro"},
    })
    pdf = render_draft("pts_receipt", content)
    with fitz.open(stream=pdf, filetype="pdf") as proof:
        assert len(proof) == 1
        assert folio in proof[0].get_text()


def test_catalog_53_activity_methods_are_independent():
    from app.javiera_pts_activities import activity_catalog, activity_profile, EXTRA
    from app.javiera_pts_methods import METHODS, CONDITIONS
    catalog = activity_catalog()
    assert len(catalog) == 25 and sum(map(len, catalog.values())) == 53
    assert set(METHODS) == set(CONDITIONS) == {
        activity for role, names in catalog.items() for activity in names if activity not in EXTRA.get(role, {})
    }
    profiles_by_activity = [activity_profile(role, name) for role, names in catalog.items() for name in names]
    for key in ("scope", "resources", "prerequisites", "stop"):
        assert len({profile[key] for profile in profiles_by_activity}) == 53
    assert len({tuple(map(tuple, profile["stages"])) for profile in profiles_by_activity}) == 53
    for profile in profiles_by_activity:
        assert len(profile["stages"]) >= 3
        assert all(len(stage) == 4 and all(str(value).strip() for value in stage) for stage in profile["stages"])
    chamber = activity_profile("CAMARERO", "Evaluación previa de ingreso a cámara")
    assert "no habilita ingreso" in chamber["stages"][-1][2]
