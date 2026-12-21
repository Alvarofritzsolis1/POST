"""Verify the path guard against real Git trees without accessing the VPS."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

import check_javiera_release


class ReleaseScopeTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.git("init", "-q")
        self.git("config", "user.email", "qa@example.test")
        self.git("config", "user.name", "GALANT QA")
        self.previous = self.commit("Base")

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.root), *args], text=True,
        ).strip()

    def commit(self, message):
        self.git("add", ".")
        self.git("commit", "-qm", message, "--allow-empty")
        return self.git("rev-parse", "HEAD")

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def check(self):
        source = Path(check_javiera_release.__file__).resolve()
        return subprocess.run(
            ["python3", str(source), self.previous, self.commit("Candidate")],
            cwd=self.root, text=True, capture_output=True, check=False,
        )

    def test_javiera_and_deferred_worker_files_allow_independent_release(self):
        self.write("apps/backend/app/javiera_workbook.py", "test\n")
        self.write("apps/frontend/src/JavieraWorkbookAdmin.tsx", "test\n")
        self.write("tools/chilebot-local/portal.js", "test\n")
        self.write("tools/chiletrabajos-server/worker.mjs", "test\n")
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("JAVIERA_RELEASE_SCOPE=verified", result.stdout)

    def test_unrelated_application_and_new_shared_changes_block_release(self):
        self.write("apps/backend/app/javiera_workbook.py", "test\n")
        self.write("apps/backend/app/main.py", "unreviewed\n")
        self.write("apps/backend/app/network_service.py", "unrelated\n")
        result = self.check()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("apps/backend/app/main.py", result.stderr)
        self.assertIn("apps/backend/app/network_service.py", result.stderr)

    def test_removed_unrelated_files_are_checked(self):
        path = "apps/frontend/src/Network.tsx"
        self.write(path, "preserve\n")
        self.previous = self.commit("Installed with network UI")
        (self.root / path).unlink()
        result = self.check()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(path, result.stderr)


if __name__ == "__main__":
    unittest.main()
