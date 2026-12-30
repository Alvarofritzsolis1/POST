import base64
import json
import os
from pathlib import Path
import tempfile
import subprocess
import shutil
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
    @patch.object(ci, "get_package")
    def test_public_package(self, get_package, run):
        get_package.side_effect = lambda name: self.package(name, "public") if name == "backend" else None
        with self.assertRaises(ValueError):
            ci.check_private("backend")
        with self.assertRaises(ValueError):
            ci.ensure_private_packages()
        run.assert_not_called()

    @staticmethod
    def response(status, data, returncode=0):
        return subprocess.CompletedProcess([], returncode,
            f"HTTP/2.0 {status} status\nContent-Type: application/json\n\n" + json.dumps(data), "")

    @patch.object(ci.subprocess, "run")
    def test_individual_package_endpoint(self, process):
        process.return_value = self.response(200, self.package("backend"))
        self.assertEqual(ci.get_package("backend"), self.package("backend"))
        args = process.call_args.args[0]
        self.assertIn("/users/" + ci.OWNER + "/packages/container/galant-backend", args)
        self.assertNotIn("--paginate", args)
        self.assertIn("GET", args)
        ci.check_private("backend")

    @patch.object(ci.subprocess, "run")
    def test_only_404_allows_marker_bootstrap(self, process):
        process.return_value = self.response(404, {"message": "Not Found"}, 1)
        self.assertIsNone(ci.get_package("backend"))
        for status in (400, 401, 403, 429, 500):
            with self.subTest(status=status):
                process.return_value = self.response(status, {}, 1)
                with patch.object(ci, "run") as docker, self.assertRaises(RuntimeError):
                    ci.ensure_private_packages()
                docker.assert_not_called()
        process.return_value = subprocess.CompletedProcess([], 1, "", "network error")
        with self.assertRaises(RuntimeError):
            ci.get_package("backend")

    @patch.object(ci.subprocess, "run")
    def test_wrong_name_or_owner_refuses_any_bootstrap(self, process):
        for field, value in (("name", "galant-other"), ("owner", {"login": "other"})):
            package = self.package("backend")
            package[field] = value
            process.return_value = self.response(200, package)
            with patch.object(ci, "run") as docker, self.assertRaises(ValueError):
                ci.ensure_private_packages()
            docker.assert_not_called()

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

    @patch.object(ci.subprocess, "run")
    def test_bad_package_metadata_is_not_absence(self, process):
        for metadata in ([], {}, {"name": "galant-backend"}):
            process.return_value = self.response(200, metadata)
            with patch.object(ci, "run") as docker, self.assertRaises(ValueError):
                ci.ensure_private_packages()
            docker.assert_not_called()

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

    def test_ssh_fallback_never_pushes_application_to_public_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            candidate = root / "candidate"
            candidate.mkdir()
            out = root / "output"
            for name in ci.SERVICES:
                (candidate / (name + ".id")).write_text(self.image)
                (candidate / (name + ".tar.zst")).write_bytes(name.encode())
            env = dict(GITHUB_REF="refs/heads/main", GITHUB_SHA=self.sha,
                       GITHUB_REPOSITORY=ci.OWNER + "/POST", GITHUB_EVENT_NAME="workflow_dispatch",
                       RUNNER_TEMP=tmp, GITHUB_OUTPUT=str(out))
            with patch.dict(os.environ, env), patch.object(ci, "inspect"), \
                    patch.object(ci, "candidate_archive_config", return_value=self.image), \
                    patch.object(ci, "get_package", side_effect=lambda name: self.package(name, "public")), \
                    patch.object(ci, "run") as docker:
                ci.promote(self.sha)
                docker.assert_not_called()
            result = dict(line.split("=", 1) for line in out.read_text().splitlines())
            self.assertEqual(result["transport"], "ssh")
            transport, images = ci.resolve_manifest(result["manifest"], self.sha)
            self.assertEqual(transport, "ssh")
            self.assertEqual(set(images), set(ci.SERVICES))
            for name, image in images.items():
                self.assertEqual(image["id"], self.image)
                self.assertEqual(image["archive_sha256"], ci.archive_digest(candidate / (name + ".tar.zst")))

    def test_ssh_prepare_rejects_tampered_archive_before_loading(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ci.SERVICES:
                (root / (name + ".tar.zst")).write_bytes(name.encode())
            images = ci.transfer_images(self.images, root)
            encoded = base64.b64encode(json.dumps(
                {"sha": self.sha, "transport": "ssh", "images": images}).encode()).decode()
            dest = root / "candidate.json"
            env = dict(GALANT_CANDIDATE_DIR=tmp, GALANT_IMAGE_MANIFEST=encoded)
            with patch.dict(os.environ, env), patch.object(ci, "run") as docker, patch.object(ci, "inspect") as inspect:
                (root / "backend.tar.zst").write_bytes(b"modified")
                with self.assertRaises(ValueError):
                    ci.prepare(self.sha, dest)
                docker.assert_not_called()
                self.assertFalse(dest.exists())
                (root / "backend.tar.zst").write_bytes(b"backend")
                ci.prepare(self.sha, dest)
                self.assertEqual(len([c for c in docker.call_args_list if c.args[:2] == ("docker", "load")]), 4)
                self.assertEqual(inspect.call_count, 8)
                for name in ci.SERVICES:
                    source = "galant-ci-" + name
                    target = "galant-candidate-" + name + ":" + self.sha
                    docker.assert_any_call("docker", "tag", source, target)
                    inspect.assert_any_call(source, self.sha, self.image)
                    inspect.assert_any_call(target, self.sha, self.image)
                self.assertFalse(any(c.args[:3] == ("docker", "tag", self.image)
                                     for c in docker.call_args_list))
                services = json.loads(dest.read_text())["services"]
                self.assertEqual(len(services), 8)
                self.assertEqual(services["api"]["image"], "galant-candidate-backend:" + self.sha)
                self.assertTrue(all(spec["pull_policy"] == "never" for spec in services.values()))

    def test_remote_ssh_candidate_wrapper_cleans_staging(self):
        root = Path(__file__).resolve().parent.parent
        for flow in ("deploy-preview.yml", "galant-deploy-manual.yml"):
            workflow = (root / ".github/workflows" / flow).read_text()
            entry = next(line.strip() for line in workflow.splitlines()
                         if line.strip().startswith("remote_entry=") and "GALANT_CANDIDATE_DIR" in line)
            wrapper = entry.removeprefix("remote_entry=").strip("'")
            for exit_code in (0, 42):
                tmp = subprocess.check_output(["mktemp", "-d", "/tmp/galant-candidate.XXXXXXXX"], text=True).strip()
                self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
                command = "bash -c '" + wrapper + "' -- 'test-actor' 'sha' 'manifest'"
                script = (tmp + "\n"
                          '[[ "$1" = sha && "$2" = manifest && -d "$GALANT_CANDIDATE_DIR" ]] || exit 99\n'
                          f'exit {exit_code}\n')
                result = subprocess.run(["bash", "-c", command], input=script,
                                        text=True, capture_output=True)
                self.assertEqual(result.returncode, exit_code, result.stderr)
                self.assertFalse(Path(tmp).exists())

    @patch.object(ci, "image_config_matches", return_value=False)
    @patch.object(ci, "run")
    def test_pull_and_refuse_substitution(self, run, config_match):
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

class CrossStoreCandidateIdentity(unittest.TestCase):
    @patch.object(ci, "image_config_matches", return_value=False)
    @patch.object(ci, "manifest_config_matches")
    @patch.object(ci, "run")
    def test_containerd_descriptor_maps_to_ci_config(self, run, match, config_match):
        sha="c"*40
        expected="sha256:"+"1"*64
        descriptor="sha256:"+"2"*64
        index="sha256:"+"3"*64
        run.return_value=json.dumps([{"Id":index,"Descriptor":{"digest":descriptor},
                                     "Config":{"Labels":{"org.opencontainers.image.revision":sha}}}])
        match.return_value=True
        ci.inspect("local",sha,expected)
        match.assert_called_once_with(descriptor,expected,sha,allow_index=True)
        match.return_value=False
        with self.assertRaises(ValueError):
            ci.inspect("local",sha,expected)

    @patch.object(ci, "manifest_config_matches")
    @patch.object(ci, "run")
    def test_running_container_descriptor_is_verified(self, run, match):
        sha="c"*40
        config="sha256:"+"1"*64
        descriptor="sha256:"+"2"*64
        index="sha256:"+"3"*64
        images={name:{"id":config,"archive_sha256":"sha256:"+"4"*64} for name in ci.SERVICES}
        manifest=base64.b64encode(json.dumps({"sha":sha,"transport":"ssh","images":images}).encode()).decode()
        def fake(*a):
            if "ps" in a:return "container"
            if "{{.Image}}" in a:return index
            if any("ImageManifestDescriptor" in part for part in a):return descriptor
            raise AssertionError(a)
        run.side_effect=fake
        match.return_value=True
        with patch.dict(os.environ,{"GALANT_IMAGE_MANIFEST":manifest},clear=True):
            ci.verify(sha,"compose")
            self.assertEqual(match.call_count,8)
            match.return_value=False
            with self.assertRaises(ValueError):
                ci.verify(sha,"compose")
