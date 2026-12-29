import base64
import json
import os
from pathlib import Path
import tempfile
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

    @patch.object(ci, "run")
    def test_public_package(self, run):
        run.return_value = '{"visibility":"public"}'
        with self.assertRaises(ValueError):
            ci.check_private("backend")

    @patch.object(ci, "run")
    def test_pull_and_refuse_substitution(self, run):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, GALANT_IMAGE_MANIFEST=self.encode()):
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
            self.assertEqual(services["worker"], services["api"])
            for spec in services.values():
                self.assertTrue(spec["image"].endswith("@" + self.digest))
                self.assertEqual(spec["pull_policy"], "never")
