import hashlib
import json
import unittest
from cyber_shield_history_policy import reviewed_ids, evaluate, validate_scan

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def manifest(entries):
    return json.dumps({"schema":1,"reviews":entries}).encode()

def entry(fp):
    return {"fingerprint_sha256":digest(fp),"decision":"verified_synthetic","review_id":"PRIVATE-001"}

class HistoryPolicyTest(unittest.TestCase):
    def test_empty_without_admin_approval(self):
        self.assertEqual(reviewed_ids(manifest([]), ""), set())

    def test_unapproved_nonempty_manifest_fails(self):
        with self.assertRaises(ValueError):
            reviewed_ids(manifest([entry("synthetic-finding-a")]), "")

    def test_exact_admin_approval_and_new_finding_blocks(self):
        raw = manifest([entry("synthetic-finding-a")])
        approved = reviewed_ids(raw, hashlib.sha256(raw).hexdigest())
        self.assertEqual(evaluate([{"Fingerprint":"synthetic-finding-a"}], approved), (1,0,0))
        self.assertEqual(evaluate([{"Fingerprint":"synthetic-finding-a"},{"Fingerprint":"synthetic-finding-b"}], approved), (1,1,0))

    def test_changed_manifest_fails(self):
        raw = manifest([entry("synthetic-finding-a")])
        with self.assertRaises(ValueError):
            reviewed_ids(raw + b" ", hashlib.sha256(raw).hexdigest())

    def test_invalid_decision_and_duplicates_fail(self):
        item = entry("synthetic-finding-a")
        for entries in ([dict(item, decision="unresolved")], [item,item]):
            raw = manifest(entries)
            with self.assertRaises(ValueError):
                reviewed_ids(raw, hashlib.sha256(raw).hexdigest())

    def test_missing_or_duplicate_fingerprint_fails(self):
        for findings in ([{}], [{"Fingerprint":"same"},{"Fingerprint":"same"}]):
            with self.assertRaises(ValueError):
                evaluate(findings,set())

    def test_partial_or_wrong_exit_code_blocks(self):
        for status, findings, log in [(0,[],"partial scan: 5 commits scanned"),
                                      (1,[],"5 commits scanned"),
                                      (0,[{"Fingerprint":"a"}],"5 commits scanned"),
                                      (0,[],"no progress")]:
            with self.assertRaises(ValueError):
                validate_scan(status,findings,log,set())

    def test_clean_scan_passes(self):
        self.assertEqual(validate_scan(0,[],"5 commits scanned",set()),(5,0,0,0))

if __name__ == "__main__":
    unittest.main()
