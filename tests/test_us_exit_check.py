import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import unittest
import us_exit_check as u

def fake(answers):
    def f(url):
        for k, (src, _) in u.SOURCES.items():
            if src == url:
                v = answers.get(k)
                if v is None: raise OSError("down")
                if k == "cloudflare": return f"loc={v}\n"
                if k == "country.is": return '{"country":"%s"}' % v
                return v + "\n"
    return f

class T(unittest.TestCase):
    def test_all_us(self):
        r, c = u.check(fake({k: "US" for k in u.SOURCES}))
        self.assertEqual((r["verdict"], c), ("US", 0))
    def test_mixed_is_not_ok(self):
        a = {k: "US" for k in u.SOURCES}; a["ipinfo"] = "CA"
        r, c = u.check(fake(a))
        self.assertEqual((r["verdict"], c), ("MIXED", 3))
    def test_not_us(self):
        r, c = u.check(fake({"ipinfo": "CA", "ipapi": "CA"}))
        self.assertEqual((r["verdict"], c), ("NOT_US", 2))
    def test_no_data(self):
        r, c = u.check(fake({}))
        self.assertEqual((r["verdict"], c), ("NO_DATA", 4))
    def test_garbage_ignored(self):
        r, c = u.check(fake({"ipinfo": "<html>", "ipapi": "US"}))
        self.assertEqual((r["verdict"], c), ("US", 0))

if __name__ == "__main__":
    unittest.main()
