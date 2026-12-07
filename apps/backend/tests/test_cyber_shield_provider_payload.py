import io
import unittest
from unittest.mock import patch
from app.provider_payload import bounded_json_object


class TestProviderPayload(unittest.TestCase):
    def test_valid_object(self):
        self.assertEqual(bounded_json_object(io.BytesIO(b'{"ok":true}'), 11), {"ok": True})

    def test_reject_valid_prefix_with_trailing_data(self):
        with self.assertRaises(ValueError):
            bounded_json_object(io.BytesIO(b'{}  '), 2)

    def test_reject_non_object(self):
        with self.assertRaises(ValueError):
            bounded_json_object(io.BytesIO(b'[]'), 20)

    def test_reject_invalid_utf8(self):
        with self.assertRaises(ValueError):
            bounded_json_object(io.BytesIO(b'\xff'), 20)

    def test_database_parameters_hidden(self):
        from app import db
        self.assertTrue(db.engine.hide_parameters)
