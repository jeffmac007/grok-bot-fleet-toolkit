"""Tests for state_check.py. Run: python3 -m unittest discover -s tests"""
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import state_check as sc  # noqa: E402

ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 1, 10, 12, 0, tzinfo=ET)

GOOD = """# STATE: example-bot (one lane)
Updated: 2026-01-10 08:00 ET
Max age hours: 36

## Wake summary
- fine

## Verified facts
- 2026-01-09: something checked, source: a tool result.

## Open items
- 2026-01-10: finish the thing, owner: bot

## Files
- `{path}`

## Accounts and logins
- connector A holds the mailbox (no passwords)

## Decisions by owner
- 2026-01-09 9:00 AM ET: approved the plan

## Do not redo
- the already fixed thing

## Unverified
- the one guess
"""


class StateCheckTests(unittest.TestCase):
    def good(self, path):
        return GOOD.format(path=path)

    def test_ok(self):
        rep = sc.check_text(self.good("/tmp"), now=NOW)
        self.assertEqual(rep.exit_code, 0, rep.problems)
        self.assertEqual(len(rep.open_items), 1)

    def test_stale(self):
        late = datetime(2026, 1, 20, 12, 0, tzinfo=ET)
        self.assertEqual(sc.check_text(self.good("/tmp"), now=late).exit_code, 2)

    def test_missing_section(self):
        text = self.good("/tmp").replace("## Do not redo", "## Something else")
        rep = sc.check_text(text, now=NOW)
        self.assertEqual(rep.exit_code, 1)
        self.assertIn("Do not redo", rep.missing_sections)

    def test_missing_path(self):
        rep = sc.check_text(self.good("/definitely/not/here"), now=NOW)
        self.assertEqual(rep.exit_code, 1)
        self.assertEqual(rep.missing_paths, ["/definitely/not/here"])

    def test_secret_flagged(self):
        fake_assignment = "api_" + "key" + " = " + "x" * 12
        text = self.good("/tmp") + "\n" + fake_assignment + "\n"
        rep = sc.check_text(text, now=NOW)
        self.assertTrue(rep.secret_warnings)
        self.assertEqual(rep.exit_code, 1)

    def test_long_digits_flagged(self):
        text = self.good("/tmp") + "\ncard 4111 1111 1111 1111\n"
        self.assertTrue(sc.check_text(text, now=NOW).secret_warnings)

    def test_em_dash_only_when_forbidden(self):
        text = self.good("/tmp") + "\na \u2014 b\n"
        self.assertEqual(sc.check_text(text, now=NOW).exit_code, 0)
        self.assertEqual(sc.check_text(text, now=NOW, forbid_em_dash=True).exit_code, 1)

    def test_stamp_and_discovery(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "alpha").mkdir()
            p = root / "alpha" / "STATE.md"
            p.write_text(self.good(d).replace("2026-01-10 08:00", "2020-01-01 00:00"))
            self.assertEqual(sc.list_bots(root), ["alpha"])
            self.assertEqual(sc.check_file(p).exit_code, 2)
            sc.stamp_file(p)
            self.assertEqual(sc.check_file(p).exit_code, 0)
            self.assertTrue((root / "alpha" / "STATE.md.bak").exists())

    def test_missing_file(self):
        rep = sc.check_file(Path("/nonexistent/STATE.md"))
        self.assertEqual(rep.exit_code, 1)


if __name__ == "__main__":
    unittest.main()
