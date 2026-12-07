import asyncio
import tempfile
import unittest
from pathlib import Path

from app.private_storage import private_file
from app.bounded_body import BodyTooLarge, read_bounded_body


class TestPrivateFiles(unittest.TestCase):
    def test_scope_and_network_subdirectory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "a" / "network").mkdir(parents=True)
            (root / "b").mkdir()
            good = root / "a" / "network" / "file.pdf"
            good.write_bytes(b"synthetic")
            other = root / "b" / "private.pdf"
            other.write_bytes(b"synthetic")
            self.assertEqual(private_file(root, "a", good), good.resolve())
            self.assertEqual(private_file(root, "a", good, subdirectory="network"), good.resolve())
            self.assertIsNone(private_file(root, "a", other))
            self.assertIsNone(private_file(root, "..", other))
            self.assertIsNone(private_file(root, "a", root / "a" / "network"))

    def test_symlink_and_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "a").mkdir()
            target = root / "target"
            target.write_bytes(b"synthetic")
            link = root / "a" / "link"
            link.symlink_to(target)
            self.assertIsNone(private_file(root, "a", link))
            self.assertIsNone(private_file(root, "a", root / "a" / ".." / "target"))

    def test_symlinked_org_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "b").mkdir()
            (root / "b" / "file").touch()
            (root / "a").symlink_to(root / "b", target_is_directory=True)
            self.assertIsNone(private_file(root, "a", root / "a" / "file"))


class TestBodyLimits(unittest.TestCase):
    def test_exact_limit(self):
        async def chunks():
            yield b"ab"
            yield b"cd"
        self.assertEqual(asyncio.run(read_bounded_body(chunks(), 4)), b"abcd")

    def test_stop_before_reading_rest(self):
        async def chunks():
            yield b"abc"
            yield b"def"
            self.fail("Must stop reading oversized body")
        with self.assertRaises(BodyTooLarge):
            asyncio.run(read_bounded_body(chunks(), 4))
