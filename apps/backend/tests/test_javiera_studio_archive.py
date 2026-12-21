import hashlib
import json
import unittest
from io import BytesIO
from zipfile import ZipFile

from app.javiera_studio_archive import clean, example, write_archive


class ArchiveTests(unittest.TestCase):
    def test_review_has_missing_cells_and_checked_entries(self):
        item = {"kind": "IRL", "origin": "Prueba", "sheet": "MATRIZ IRL", "row": 40,
                "sections": ["Tarea", "Fuente", "", ""]}
        case = example("CARPINTERO", "irl", [item], {})
        out = BytesIO()
        write_archive(out, False, "", {"datos": iter([{"texto": "prueba@example.cl 11.111.111-1"}])},
                      [("../CARPINTERO", [case])], [])
        with ZipFile(out) as z:
            manifest = json.loads(z.read("inventario.json"))
            for path, info in manifest["archivos"].items():
                self.assertNotIn("..", path)
                self.assertEqual(hashlib.sha256(z.read(path)).hexdigest(), info["sha256"])
            self.assertNotIn(b"111", z.read("datos.json"))
            self.assertNotIn(b"example", z.read("datos.json"))
            entry = json.loads(z.read("ejemplos/001_CARPINTERO/irl.json"))[0]
            point = entry["puntos"][0]
            self.assertEqual(point["fila"], 40)
            self.assertEqual(entry["filas_con_faltantes"][0]["faltantes"], ["Riesgo", "Medida preventiva"])
            self.assertEqual([v["pendiente"] for v in point["campos"]], [False, False, True, True])

    def test_neither_mode_includes_nested_credentials_or_paths(self):
        for full in (True, False):
            self.assertEqual(clean({"a": [{"storage_path": "x", "password": "y", "apiKey": "z",
                                           "secret": "w", "token": "t", "estado": "ok"}]}, full),
                             {"a": [{"estado": "ok"}]})
