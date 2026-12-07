import importlib.util
import pathlib
import unittest

spec = importlib.util.spec_from_file_location("summary", pathlib.Path(__file__).with_name("cyber_shield_history_summary.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class SummaryTest(unittest.TestCase):
    def test_only_counts_and_no_exemptions(self):
        findings = [{"Commit":"a","File":"tests/example.py","Secret":"never-print"},
                    {"Commit":"b","File":"app/example.py"}, {"Commit":"c"}, {"Commit":"d"}, {}]
        result = module.summarize(findings, lambda c: {"a":True,"b":False,"c":False}.get(c),
                                 lambda c: {"a":True,"b":True,"c":False}.get(c))
        self.assertEqual(result, {"main_history":1,"candidate_only_history":1,"other_refs":1,
                                  "unknown":2,"test_path_indicator":1})
        self.assertNotIn("never-print", str(result))

if __name__ == "__main__":
    unittest.main()
