import base64
import json
import os
from pathlib import Path
import tempfile
import subprocess
import unittest
from unittest.mock import patch

from scripts import candidate_images as ci


class Promotion(unittest.TestCase):
    def setUp(self):
        self.sha = "c" * 40
        self.image = "sha256:" + "a" * 64
        self.digest = "sha256:" + "b" * 64
        self.images = {name: {"id": self.image, "digest": self.digest} for name in ci.SERVICES}

    def encode(self):
        return base64.b64encode(json.dumps({"sha": self.sha, "images": self.images}).encode()).decode()

    def test_incomplete_or_corrupt(self):
        with self.assertRaises(ValueError):
            ci.resolve(self.encode(), "d" * 40)
        self.images["backend"]["digest"] = "latest"
        with self.assertRaises(ValueError):
            ci.resolve(self.encode(), self.sha)
        del self.images["backend"]
        with self.assertRaises(ValueError):
            ci.resolve(self.encode(), self.sha)

    @staticmethod
    def package(name, visibility="private"):
        return {"visibility": visibility, "package_type": "container",
                "owner": {"login": ci.OWNER}, "name": "galant-" + name}

    @patch.object(ci, "run")
    def test_public_package(self, run):
        run.return_value = json.dumps([[self.package("backend", "public")]])
        with self.assertRaises(ValueError):
            ci.check_private("backend")
        with self.assertRaises(ValueError):
            ci.ensure_private_packages()
        self.assertTrue(all(call.args[0] == "gh" for call in run.call_args_list))

    @patch.object(ci, "run")
    def test_empty_registry_bootstrap_only_marker_then_verify_all(self, run):
        verified = {p["name"]: p for p in (self.package(n) for n in ci.SERVICES)}
        with patch.object(ci, "list_packages", side_effect=[{}, verified]):
            ci.ensure_private_packages()
        pushes = [call.args for call in run.call_args_list if call.args[:2] == ("docker", "push")]
        self.assertEqual(len(pushes), 4)
        self.assertTrue(all(push[2].endswith(":registry-bootstrap") for push in pushes))

    @patch.object(ci, "run")
    def test_existing_private_no_bootstrap(self, run):
        verified = {p["name"]: p for p in (self.package(n) for n in ci.SERVICES)}
        with patch.object(ci, "list_packages", return_value=verified):
            ci.ensure_private_packages()
        run.assert_not_called()

    @patch.object(ci, "time")
    @patch.object(ci, "run")
    def test_inaccessible_package_after_bootstrap_fails_closed(self, run, time):
        with patch.object(ci, "list_packages", return_value={}):
            with self.assertRaises(ValueError):
                ci.ensure_private_packages()
        self.assertEqual(len([c for c in run.call_args_list if c.args[:2] == ("docker", "push")]), 4)
        self.assertEqual(time.sleep.call_count, 5)

    @patch.object(ci, "run")
    def test_bad_package_metadata_is_not_absence(self, run):
        run.return_value = "{}"
        with self.assertRaises(ValueError):
            ci.ensure_private_packages()
        self.assertTrue(all(call.args[0] == "gh" for call in run.call_args_list))

    def test_remote_read_only_login_uses_stdin_and_cleans_config(self):
        root = Path(__file__).resolve().parent.parent
        for flow in ("deploy-preview.yml", "galant-deploy-manual.yml"):
            workflow = (root / ".github/workflows" / flow).read_text()
            entry = next(line.strip() for line in workflow.splitlines()
                         if line.strip().startswith("remote_entry="))
            wrapper = entry.removeprefix("remote_entry=").strip("'")
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                record = folder / "record"
                docker = folder / "docker"
                docker.write_text("""#!/bin/bash
set -eu
[[ "$1" = --config && -d "$2" && "$3" = login && "$4" = ghcr.io ]]
[[ "$5" = -u && "$6" = test-actor && "$7" = --password-stdin ]]
[[ "$(cat)" = synthetic-proof-token ]]
printf '%s' "$2" > "$PROOF_RECORD"
""")
                docker.chmod(0o700)
                env = dict(os.environ, PATH=tmp + ":" + os.environ["PATH"],
                           PROOF_RECORD=str(record))
                for exit_code in (0, 42):
                    # Simulate the exact SSH command shell with a synthetic
                    # password and a harmless script. No real network or secret.
                    command = "bash -c '" + wrapper + "' -- 'test-actor' 'sha' 'manifest'"
                    script = ('synthetic-proof-token\n'
                              '[[ "$1" = sha && "$2" = manifest && -d "$GALANT_REGISTRY_CONFIG" ]] || exit 99\n'
                              f'exit {exit_code}\n')
                    result = subprocess.run(["bash", "-c", command], input=script,
                                            text=True, capture_output=True, env=env)
                    self.assertEqual(result.returncode, exit_code, result.stderr)
                    self.assertFalse(Path(record.read_text()).exists())
                    self.assertNotIn("synthetic-proof-token", result.stdout + result.stderr)

    @patch.object(ci, "run")
    def test_pull_and_refuse_substitution(self, run):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, GALANT_IMAGE_MANIFEST=self.encode(), GALANT_REGISTRY_CONFIG="/tmp/isolated-ghcr"):
            dest = Path(folder) / "candidate.json"
            def inspect(image):
                return json.dumps([{"Id": image, "Config": {"Labels": {
                    "org.opencontainers.image.revision": self.sha}}}])
            run.return_value = inspect("sha256:" + "d" * 64)
            with self.assertRaises(ValueError):
                ci.prepare(self.sha, dest)
            self.assertFalse(dest.exists())
            run.return_value = inspect(self.image)
            ci.prepare(self.sha, dest)
            services = json.loads(dest.read_text())["services"]
            self.assertEqual(len(services), 8)
            self.assertTrue(any(c.args[:4] == ("docker", "--config", "/tmp/isolated-ghcr", "pull")
                                for c in run.call_args_list))
            self.assertEqual(services["worker"], services["api"])
            for spec in services.values():
                self.assertTrue(spec["image"].endswith("@" + self.digest))
                self.assertEqual(spec["pull_policy"], "never")
