import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

import config  # noqa: E402


class Blocklist(unittest.TestCase):
    def test_file_and_variable_are_combined(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "block.txt"
            f.write_text("# comment\n@SpamBot   # giveaway spam, 2026-12-18\n\nother_acc\n")
            os.environ["X_BLOCKED_HANDLES"] = "fromvar, @Second"
            try:
                got = config.read_blocklist(f)
            finally:
                del os.environ["X_BLOCKED_HANDLES"]
            self.assertEqual(got, {"spambot", "other_acc", "fromvar", "second"})

    def test_missing_file_is_fine(self):
        os.environ.pop("X_BLOCKED_HANDLES", None)
        self.assertEqual(config.read_blocklist(Path("/nonexistent/x.txt")), set())

    def test_repository_file_parses(self):
        self.assertIsInstance(config.read_blocklist(ROOT / "data/x_blocklist.txt"), set)


if __name__ == "__main__":
    unittest.main()


class TemporaryOutageTest(unittest.TestCase):
    def test_outages_are_temporary(self):
        import fetch_x
        self.assertTrue(fetch_x.is_temporary(["desearch: Desearch /twitter returned 503: X search is temporarily unavailable"]))
        self.assertTrue(fetch_x.is_temporary(["desearch: Desearch could not be reached: Read timed out."]))
        self.assertFalse(fetch_x.is_temporary(["desearch: Desearch /twitter returned 402: no balance"]))
        self.assertFalse(fetch_x.is_temporary(["desearch: DESEARCH_API_KEY is not set"]))
