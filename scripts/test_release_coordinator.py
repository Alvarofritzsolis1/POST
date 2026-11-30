import unittest
from release_coordinator import FILES, check_release_diff, next_version

class ReleaseCoordinatorTest(unittest.TestCase):
    def test_next_number(self):
        self.assertEqual(next_version("20.9.47-rc2"), "20.9.48-rc1")
        self.assertEqual(next_version("20.9.48"), "20.9.49-rc1")

    def test_feature_does_not_bump(self):
        self.assertFalse(check_release_diff("20.9.47-rc2", "20.9.47-rc2", "feat/ine", ["src/ine.tsx"], "old", "base"))

    def test_feature_dependency_update_preserves_version(self):
        self.assertFalse(check_release_diff(
            "20.9.47-rc2", "20.9.47-rc2", "feat/javiera",
            ["apps/frontend/package.json", "apps/frontend/package-lock.json", "src/viewer.tsx"],
            "old", "base"))

    def test_release_valid(self):
        self.assertTrue(check_release_diff("20.9.47-rc2", "20.9.48-rc1", "release/20.9.48-rc1", list(FILES)+["CHANGELOG.md"], "base", "base"))

    def test_invalid_releases(self):
        good = ("20.9.47-rc2", "20.9.48-rc1", "release/20.9.48-rc1", list(FILES), "base", "base")
        invalid = [
            ("20.9.47-rc2", "20.9.47-rc2", "release/20.9.47-rc2", list(FILES), "base", "base"),
            (good[0],good[1],"feat/other",good[3],good[4],good[5]),
            (good[0],good[1],good[2],good[3][:-1],good[4],good[5]),
            (good[0],good[1],good[2],good[3]+["src/ine.tsx"],good[4],good[5]),
            (good[0],good[1],good[2],good[3],"stale",good[5]),
        ]
        for args in invalid:
            with self.subTest(args=args), self.assertRaises(ValueError):
                check_release_diff(*args)

if __name__ == "__main__":
    unittest.main()
