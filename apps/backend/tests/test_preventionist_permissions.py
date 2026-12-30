"""Preventionist is restricted to explicit JAVIERA operations, never general administration."""
from types import SimpleNamespace

import unittest
from fastapi import HTTPException

from app.account_permissions import (
    ROLE_PERMISSIONS, effective_permissions, request_permission, validate_permissions,
)

ROLE = "preventionist"
VIEW, ISSUE, FORMATS = "javiera_view", "javiera_issue", "javiera_formats"


ROUTES = [
    ("GET", "/api/v1/javiera/studio/catalog", VIEW),
    ("GET", "/api/v1/javiera/v166/history", VIEW),
    ("GET", "/api/v1/javiera/v166/issues/id/pdf", VIEW),
    ("POST", "/api/v1/javiera/v166/issues/download", VIEW),
    ("DELETE", "/api/v1/javiera/v166/issues/download", "__denied__"),
    ("GET", "/api/v1/javiera/v166/batches/id/pdf", VIEW),
    ("GET", "/api/v1/javiera/issued/id/pdf", VIEW),
    ("GET", "/api/v1/javiera/v166/sources", ISSUE),
    ("GET", "/api/v1/javiera/v166/dossiers/lookup", ISSUE),
    ("POST", "/api/v1/javiera/v166/companies", ISSUE),
    ("POST", "/api/v1/javiera/v166/people", ISSUE),
    ("POST", "/api/v1/javiera/v166/dossiers", ISSUE),
    ("POST", "/api/v1/javiera/studio/dossiers/id/drafts", ISSUE),
    ("PUT", "/api/v1/javiera/studio/drafts/id", ISSUE),
    ("POST", "/api/v1/javiera/studio/dossiers/id/issue", ISSUE),
    ("POST", "/api/v1/javiera/studio/contractor-induction/pdf", ISSUE),
    ("POST", "/api/v1/javiera/studio/contractor-induction/regulation/pdf", ISSUE),
    ("GET", "/api/v1/javiera/studio/formats/irl", FORMATS),
    ("PUT", "/api/v1/javiera/studio/formats/irl", FORMATS),
    ("POST", "/api/v1/javiera/studio/formats/irl/preview", FORMATS),
    ("POST", "/api/v1/javiera/studio/formats/bulk-design", FORMATS),
    ("GET", "/api/v1/javiera/v194/master-matrices", FORMATS),
    ("POST", "/api/v1/javiera/v194/master-matrices", FORMATS),
    ("PUT", "/api/v1/javiera/studio/contractor-induction/worksites/id", FORMATS),
    ("POST", "/api/v1/javiera/studio/contractor-induction/worksites", "__denied__"),
    ("DELETE", "/api/v1/javiera/v166/issues/id/pdf", "__denied__"),
    ("GET", "/api/v1/javiera/admin/history", "__denied__"),
    ("POST", "/api/v1/javiera/v194/corrective-draft", "__denied__"),
    ("GET", "/api/v1/network/users", "__denied__"),
    ("POST", "/api/v1/network/users", "__denied__"),
    ("GET", "/api/v1/ops/sites", "__denied__"),
    ("GET", "/api/v1/ine/history", "__denied__"),
    ("GET", "/api/v1/admin/profile", "__denied__"),
    ("GET", "/api/v1/documents", "__denied__"),
    ("GET", "/api/v1/auth/me", None),
    ("POST", "/api/v1/auth/logout", None),
]


SETS = [
    ([], []), ([VIEW], [VIEW]), ([VIEW, ISSUE], sorted([VIEW, ISSUE])),
    ([VIEW, FORMATS], sorted([VIEW, FORMATS])),
    ([VIEW, ISSUE, FORMATS], sorted([VIEW, ISSUE, FORMATS])),
    ([ISSUE], []), ([FORMATS], []), ([VIEW, "__denied__"], [VIEW]),
]


class TestPreventionistPermissions(unittest.TestCase):
    def test_route_classification(self):
        for method, path, expected in ROUTES:
            with self.subTest(method=method, path=path):
                self.assertEqual(request_permission(ROLE, path, method), expected)

    def test_effective_permission_sets(self):
        for selected, expected in SETS:
            with self.subTest(selected=selected):
                self.assertEqual(effective_permissions(ROLE, SimpleNamespace(permissions=selected)), expected)

    def test_invalid_grants_rejected(self):
        for selected in ([ISSUE], [FORMATS], [VIEW, "__denied__"], [VIEW, VIEW]):
            with self.subTest(selected=selected):
                with self.assertRaises(HTTPException) as error:
                    validate_permissions(ROLE, selected)
                self.assertEqual(error.exception.status_code, 422)

    def test_default_and_admin_unchanged(self):
        self.assertEqual(set(effective_permissions(ROLE, None)), {VIEW, ISSUE, FORMATS})
        self.assertEqual(ROLE_PERMISSIONS["admin"], {})
        validate_permissions(ROLE, [])
        validate_permissions(ROLE, [VIEW, ISSUE, FORMATS])
