import unittest
from datetime import date
from unittest.mock import patch

from scripts.check_backend_audit import check


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("builtins.print"))
        self.today = date(2026, 12, 22)
        self.issue = {"id": "GHSA-rr9w-vmjp-9cg9", "fix_versions": []}
        self.dep = {"name": "pillow", "version": "13.0.0", "vulns": [self.issue]}

    @patch("scripts.check_backend_audit.subprocess.run")
    def test_requires_successful_runtime_proof(self, run):
        check([self.dep], 1, self.today)
        self.assertEqual([call.args[0][:2] for call in run.call_args_list],
                         [["docker", "build"], ["docker", "run"]])
        self.assertTrue(all(call.kwargs["check"] for call in run.call_args_list))
        run.side_effect = RuntimeError("build failed")
        with self.assertRaises(RuntimeError):
            check([self.dep], 1, self.today)

    @patch("scripts.check_backend_audit.subprocess.run")
    def test_fail_closed(self, run):
        clean = dict(self.dep, vulns=[])
        check({"dependencies": [clean]}, 0, self.today)
        for deps, status in [
            ([], 0), ([clean], 1), ([dict(clean, skip_reason="unknown")], 0),
            ([self.dep], 2), ([self.dep], 0), ([self.dep, self.dep], 1),
            ([dict(self.dep, name="other")], 1), ([dict(self.dep, version="13.0.1")], 1),
            ([dict(self.dep, vulns=[dict(self.issue, id="other")])], 1),
            ([dict(self.dep, vulns=[dict(self.issue, fix_versions=["13.0.1"])])], 1),
        ]:
            with self.subTest(deps=deps, status=status), self.assertRaises(SystemExit):
                check(deps, status, self.today)
        with self.assertRaises(SystemExit):
            check([self.dep], 1, date(2027, 1, 22))
        run.assert_not_called()
