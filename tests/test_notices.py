import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packaging"))
import notices  # noqa: E402


class NoticesTests(unittest.TestCase):
    def test_lists_the_packages_and_copies_their_licenses(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as app:
            count = notices.write_notices(app, root / "LICENSE", roots=["pytest"])
            text = (Path(app) / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
            self.assertGreaterEqual(count, 2)  # pytest and what it needs, like pluggy
            self.assertIn("| pytest |", text)
            self.assertIn("| pluggy |", text)
            self.assertIn("https://pypi.org/project/pytest/", text)
            self.assertIn("eSpeak NG", text)
            self.assertTrue(any((Path(app) / "licenses" / "pytest").iterdir()))
            self.assertTrue((Path(app) / "LICENSE").is_file())

    def test_missing_packages_are_skipped(self):
        self.assertEqual(notices.bundled_distributions(["no-such-package-xyz"]), {})


if __name__ == "__main__":
    unittest.main()
