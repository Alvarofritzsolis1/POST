import unittest
from types import SimpleNamespace

from fastapi import HTTPException
from app.account_permissions import effective_permissions, request_permission
from app.login_guard import LoginGuard
from app import network_accounts
from unittest.mock import patch


class TestCyberShieldPermissions(unittest.TestCase):
    def test_candidate_mutations_require_configured_permission(self):
        prefix = "/api/v1/network/requirements/r/candidates/l/"
        cases = [("PUT", prefix + "interest"), ("PUT", prefix + "follow-up"),
                 ("POST", prefix + "chat"),
                 ("PUT", "/api/v1/network/contractors-directory/l/interest"),
                 ("POST", "/api/v1/network/contractors-directory/l/chat")]
        disabled = effective_permissions("resident", SimpleNamespace(permissions=[]))
        for method, path in cases:
            with self.subTest(path=path):
                permission = request_permission("resident", path, method)
                self.assertEqual(permission, "candidates_write")
                self.assertNotIn(permission, disabled)

    def test_read_routes_unchanged(self):
        self.assertIsNone(request_permission("resident",
            "/api/v1/network/contractors-directory/l/chat", "GET"))

    def test_admin_remains_governed_by_endpoint_policy(self):
        self.assertIsNone(request_permission("admin",
            "/api/v1/network/contractors-directory/l/interest", "PUT"))

    def test_password_admission_separates_purposes_and_bounds_keys(self):
        request = SimpleNamespace(client=SimpleNamespace(host="synthetic"))
        with patch.object(network_accounts, "attempts", LoginGuard(limit=1, max_keys=2)):
            network_accounts.throttle(request, "forgot")
            network_accounts.throttle(request, "password")
            with self.assertRaises(HTTPException) as caught:
                network_accounts.throttle(request, "forgot")
            self.assertEqual(caught.exception.status_code, 429)
            self.assertEqual(caught.exception.headers["Retry-After"], "600")
            with self.assertRaises(HTTPException):
                network_accounts.throttle(SimpleNamespace(client=SimpleNamespace(host="other")), "forgot")
