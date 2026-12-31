"""GALANT 19.4: cinco catálogos técnicos reales del Excel fuente.

Las consultas muestran referencias, pero nunca aprueban controles preventivos,
emiten documentación laboral ni escriben empleados en módulos operativos.
"""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.javiera_api import _check_preventive_matrix_before_approval
from app.javiera_v194_api import (
    catalog, related_catalog, reference_matrices_for_kind, related_for_role,
)
from javiera_compat import env
from test_control_api import login

EXPECTED = {"IRL": 25, "PTS": 26, "PERFILES": 26, "PUESTOS": 27, "SUSTANCIAS": 27}
COLUMNS = {"IRL": 4, "PTS": 17, "PERFILES": 1, "PUESTOS": 4, "SUSTANCIAS": 12}
ROOT = "/api/v1/javiera/v194"


def test_five_original_sheets_are_available_without_manual_upload():
    assert len(catalog()["role_order"]) == 25
    assert len(catalog()["rows"]) == 338
    assert len(related_catalog()["matrices"]) == 106
    for kind, count in EXPECTED.items():
        rows = reference_matrices_for_kind(kind)
        assert len(rows) == count, kind
        if kind == "IRL":
            # Cada entrada es un CARGO con 13/26 riesgos, cada uno de
            # cuatro campos técnicos. No son cuatro riesgos por cargo.
            assert all(len(row["sections"]) in (13, 26) for row in rows)
            assert sum(len(row["sections"]) for row in rows) == 338
        else:
            assert all(len(row["sections"]) == COLUMNS[kind] for row in rows), kind
        assert all(row["status"] == "reference" for row in rows)
        assert all(row["revision"] == 0 for row in rows)
        assert all(row["source_approved"] is False for row in rows)
        assert len({row["id"] for row in rows}) == count
    irl = reference_matrices_for_kind("IRL")
    assert sum(len(row["sections"]) for row in irl) == 338
    assert len(next(row for row in irl if row["cargo"] == "GASFITER")["sections"]) == 26
    assert len(next(row for row in irl if row["cargo"] == "PINTOR")["sections"]) == 13


def test_duplicate_original_rows_are_preserved_without_silent_merge():
    gasfiter_pts = related_for_role("PTS", "GASFITER")
    assert len(gasfiter_pts) == 2
    assert gasfiter_pts[0]["source_row"] != gasfiter_pts[1]["source_row"]
    for row in gasfiter_pts:
        assert len(row["sections"]) == 17


def test_source_irl_incomplete_carpintero_must_remain_unapproved():
    row = next(r for r in catalog()["rows"] if r["excel_row"] == 40)
    assert row["cargo"] == "CARPINTERO"
    assert not row["riesgo"] and not row["medidas"]
    irl = next(r for r in reference_matrices_for_kind("IRL") if r["cargo"] == "CARPINTERO")
    assert len(irl["sections"]) == 13
    new_draft = SimpleNamespace(kind="IRL", cargo="CARPINTERO", source="Editor visual GALANT 19.4",
                                sections=irl["sections"])
    with pytest.raises(HTTPException) as exc:
        _check_preventive_matrix_before_approval(new_draft)
    assert exc.value.status_code == 422
    assert "riesgo" in exc.value.detail.casefold()


def test_source_matrices_are_displayed_by_type_and_do_not_require_upload(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    for kind, expected in EXPECTED.items():
        res = client.get(ROOT + "/reference-matrices", params={"kind": kind}, headers=headers)
        assert res.status_code == 200, (kind, res.text)
        response = res.json()
        assert response["source_rows"] == expected, kind
        assert len(response["columns"]) == COLUMNS[kind], kind
        assert len(response["rows"]) == expected
        assert response["historical_pdfs_unchanged"] is True
        assert response["source_status"] == "reference_only_pending_preventive_review"
    pts = client.get(ROOT + "/reference-matrices", params={"kind": "PTS"}, headers=headers)
    assert any(group["cargo"] == "GASFITER" and len(group["source_rows"]) == 2
               for group in pts.json()["variants"])
    invalid = client.get(ROOT + "/reference-matrices", params={"kind": "OTRA"}, headers=headers)
    assert invalid.status_code == 422
    client.cookies.clear()  # El login usa cookies de sesión, no bearer headers.
    anonymous = client.get(ROOT + "/reference-matrices", params={"kind": "IRL"})
    assert anonymous.status_code in (401, 403)


def test_role_includes_related_reference_contents_without_approval(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    result = client.get(ROOT + "/role", params={"cargo": "PINTOR"}, headers=headers)
    assert result.status_code == 200, result.text
    detail = result.json()
    assert detail["source_excel_available"] is True
    assert detail["reference_total"] == 13
    assert len(detail["reference_records"]) == 13
    for kind, count in (("PERFILES", 1), ("PUESTOS", 4), ("SUSTANCIAS", 12)):
        matrix = detail["additional_matrices"][kind]
        assert len(matrix["sections"]) == count
    if not detail["pts"]["approved"]:
        assert detail["pts"]["reference_only"] is True
        assert len(detail["pts"]["sections"]) == 17
    if not detail["irl"]["approved"]:
        assert detail["irl"]["reference_only"] is True
        assert detail["can_preview_irl"] is False

def test_v194_role_resolves_identical_sources_without_auto_approval(env):
    client, sessions = env
    headers = login(client, "a@example.cl")
    response = client.get(ROOT + "/role", params={"cargo": "GASFITER"}, headers=headers)
    assert response.status_code == 200, response.text
    detail = response.json()
    audit = detail["reference_audit"]
    assert audit["risk_count"] == 26
    assert audit["linked"]["PTS"]["ambiguous"] is False
    assert audit["linked"]["PERFILES"]["ambiguous"] is False
    assert audit["linked"]["PUESTOS"]["duplicate_identical"] is True
    assert audit["linked"]["SUSTANCIAS"]["duplicate_identical"] is True
    assert audit["display_risk_count"] == 13
    assert len(audit["collapsed_risk_groups"]) == 13
    assert detail["reference_total"] == 26
    assert detail["reference_display_total"] == 13
    assert len(detail["reference_records"]) == 26
    assert len(detail["irl"]["records"]) == 13
    assert detail["irl"]["reference_only"] is True
    assert audit["full_excel_parity_certified"] is False
    assert len(audit["original_visual_blocks"]) == 5
    if not detail["pts"]["approved"]:
        assert detail["pts"]["requires_disambiguation"] is False
        assert detail["pts"]["identical_reference_variants"] is True
        assert len(detail["pts"]["sections"]) == 17
    if not detail["additional_matrices"]["PERFILES"]["revision"]:
        perfil = detail["additional_matrices"]["PERFILES"]
        assert perfil["requires_disambiguation"] is False
        assert perfil["identical_reference_variants"] is True
        assert len(perfil["sections"]) == 1

