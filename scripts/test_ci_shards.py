import json
from pathlib import Path
import tempfile
import unittest

from scripts.ci_shards import COUNT, combine, partition


class Evidence(unittest.TestCase):
    def test_partition(self):
        cases = [f"a{i}.py::test_{j}" for i in range(23) for j in range(2)]
        groups = partition(cases, {"a0.py": 100})
        self.assertEqual(set(groups.values()), set(range(COUNT)))
        self.assertEqual(groups, partition(cases[::-1], {"a0.py": 100}))
        with self.assertRaises(ValueError):
            partition(cases + cases[:1], {})

    def test_reject_invalid_evidence(self):
        nodes = [f"{i}.py::case" for i in range(COUNT)]
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "inventory.json").write_text(json.dumps(nodes))
            for i, node in enumerate(nodes):
                data = dict(index=i, inventory=nodes, finished=[node], sha="abc", subtests=0,
                            status=0, results={node: "passed"}, seconds={})
                path = folder / f"group-{i}.json"
                path.write_text(json.dumps(data))
            self.assertEqual(combine(folder, "abc")["collected"], COUNT)
            for change in (dict(index=0), dict(sha="other"), dict(inventory=nodes[:-1]),
                           dict(finished=[]), dict(finished=[node, node]), dict(status=2),
                           dict(results={node: "failed"}), dict(results={node: "skipped"})):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    path.write_text(json.dumps(data | change))
                    combine(folder, "abc")
