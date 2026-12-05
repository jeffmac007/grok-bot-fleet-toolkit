"""Tests for verify_deliverable.py (needs Pillow). Run: python3 -m unittest discover -s tests"""
import sys
import tempfile
import unittest
from pathlib import Path

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover
    Image = None

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))


@unittest.skipIf(Image is None, "Pillow not installed")
class VerifyTests(unittest.TestCase):
    def setUp(self):
        import verify_deliverable as vd
        self.vd = vd
        self.tmp = Path(tempfile.mkdtemp()).resolve()

    def png(self, name, blank=False):
        img = Image.new("RGB", (300, 200), "white")
        if not blank:
            ImageDraw.Draw(img).rectangle([20, 20, 200, 120], fill="black")
        p = self.tmp / name
        img.save(p)
        return p

    def test_good_png(self):
        res = self.vd.verify(self.png("a.png"), self.tmp / "out")
        self.assertTrue(res["ok"], res["checks"])

    def test_blank_png_fails(self):
        res = self.vd.verify(self.png("b.png", blank=True), self.tmp / "out2")
        self.assertFalse(res["ok"])

    def test_missing_file_fails(self):
        self.assertFalse(self.vd.verify(self.tmp / "nope.png")["ok"])

    def test_empty_file_fails(self):
        p = self.tmp / "empty.png"
        p.write_bytes(b"")
        self.assertFalse(self.vd.verify(p)["ok"])

    def test_symlink_fails(self):
        real = self.png("c.png")
        link = self.tmp / "link.png"
        link.symlink_to(real)
        self.assertFalse(self.vd.verify(link, self.tmp / "out3")["ok"])


if __name__ == "__main__":
    unittest.main()
