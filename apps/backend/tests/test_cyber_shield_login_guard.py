import unittest
from concurrent.futures import ThreadPoolExecutor

from app.login_guard import LoginGuard


class TestLoginGuard(unittest.TestCase):
    def test_limits_and_expiry(self):
        now = [0]
        guard = LoginGuard(limit=2, window=10, clock=lambda: now[0])
        self.assertIsNotNone(guard.reserve("a"))
        self.assertIsNotNone(guard.reserve("a"))
        self.assertIsNone(guard.reserve("a"))
        self.assertIsNotNone(guard.reserve("b"))
        now[0] = 10
        self.assertIsNotNone(guard.reserve("a"))

    def test_capacity_and_reclamation(self):
        now = [0]
        guard = LoginGuard(window=10, max_keys=2, clock=lambda: now[0])
        guard.reserve("a")
        guard.reserve("b")
        self.assertIsNone(guard.reserve("c"))
        now[0] = 10
        self.assertIsNotNone(guard.reserve("c"))

    def test_success_does_not_clear_failures(self):
        guard = LoginGuard(limit=2)
        guard.reserve("a")
        success = guard.reserve("a")
        guard.release_success("a", success)
        self.assertIsNotNone(guard.reserve("a"))
        self.assertIsNone(guard.reserve("a"))

    def test_concurrent_reservations(self):
        guard = LoginGuard(limit=8)
        with ThreadPoolExecutor(max_workers=16) as pool:
            results = list(pool.map(guard.reserve, ["a"] * 64))
        self.assertEqual(sum(x is not None for x in results), 8)

    def test_release_reclaims_capacity(self):
        guard = LoginGuard(max_keys=1)
        token = guard.reserve("a")
        guard.release_success("a", token)
        self.assertIsNotNone(guard.reserve("b"))
