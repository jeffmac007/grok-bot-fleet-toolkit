#!/usr/bin/env python3
"""Verify a deliverable before telling the owner "done".

Checks the file exists, is not empty, and no part of its path is a symlink. Renders every page
(PDF) or the image to PNG, rejects blank renders, and writes a flattened PDF built only from those
PNGs (no form fields, links or fonts to fail on a phone). Prints proof lines to paste into the
reply. Output goes to ./outbox/<name>/ (or $OUTBOX_DIR) (a real folder, no symlinks).

Usage:
  python3 verify_deliverable.py /path/file.pdf|png|jpg [--out DIR] [--dpi 110] [--json]
Exit codes: 0 verified, 1 a check failed.
Supports: pdf, png, jpg, jpeg, webp, gif. For html or docx, convert to PDF first, then run this.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageStat

OUTBOX = Path(os.environ.get("OUTBOX_DIR", "outbox"))
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
MAX_PAGES = 30


def symlink_in_path(path: Path) -> str | None:
    """Return the first path component that is a symlink, or None."""
    p = Path(path).absolute()
    for part in [p, *p.parents]:
        if part.is_symlink():
            return str(part)
    return None


def is_blank(img: Image.Image) -> bool:
    """True when the render is one flat color (std dev near zero) so nothing visible was drawn."""
    stat = ImageStat.Stat(img.convert("L"))
    return stat.stddev[0] < 1.0


def render_pdf(pdf: Path, out_dir: Path, dpi: int) -> list[Path]:
    info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True)
    if info.returncode != 0:
        raise ValueError("pdfinfo could not open the PDF: " + info.stderr.strip()[:160])
    m = re.search(r"^Pages:\s+(\d+)", info.stdout, re.M)
    pages = int(m.group(1)) if m else 0
    if pages < 1:
        raise ValueError("PDF reports 0 pages")
    last = min(pages, MAX_PAGES)
    stem = out_dir / "page"
    run = subprocess.run(["pdftoppm", "-png", "-r", str(dpi), "-f", "1", "-l", str(last), str(pdf), str(stem)],
                         capture_output=True, text=True)
    if run.returncode != 0:
        raise ValueError("pdftoppm failed: " + run.stderr.strip()[:160])
    files = sorted(out_dir.glob("page-*.png"))
    if len(files) != last:
        raise ValueError(f"expected {last} page renders, got {len(files)}")
    return files


def flatten(pngs: list[Path], dest: Path) -> None:
    imgs = [Image.open(p).convert("RGB") for p in pngs]
    imgs[0].save(dest, "PDF", save_all=True, append_images=imgs[1:], resolution=110.0)


def verify(src: Path, out_dir: Path | None = None, dpi: int = 110) -> dict:
    res: dict = {"file": str(src), "checks": [], "ok": False}

    def fail(msg: str) -> dict:
        res["checks"].append("FAIL: " + msg)
        return res

    if not src.exists():
        return fail("file does not exist")
    link = symlink_in_path(src)
    if link:
        return fail(f"path goes through a symlink ({link}); copy the file to a real folder first")
    size = src.stat().st_size
    if size == 0:
        return fail("file is empty")
    res["bytes"] = size
    res["sha256_12"] = hashlib.sha256(src.read_bytes()).hexdigest()[:12]
    res["checks"].append(f"exists, {size} bytes, no symlink in path")

    ext = src.suffix.lower()
    out_dir = out_dir or (OUTBOX / re.sub(r"[^A-Za-z0-9._-]+", "-", src.stem))
    if symlink_in_path(out_dir):
        return fail(f"output folder goes through a symlink ({symlink_in_path(out_dir)})")
    if out_dir.exists():
        for old in out_dir.glob("*"):
            if old.is_file():
                old.unlink()
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        if ext == ".pdf":
            pngs = render_pdf(src, out_dir, dpi)
        elif ext in IMAGE_EXT:
            img = Image.open(src)
            img.load()
            png = out_dir / "page-1.png"
            img.convert("RGB").save(png, "PNG")
            pngs = [png]
        else:
            return fail(f"unsupported type {ext or '(none)'}; convert to PDF first")
    except Exception as exc:  # noqa: BLE001 - report any open failure as a failed check
        return fail(f"could not open or render: {exc}")

    blanks = [p.name for p in pngs if is_blank(Image.open(p))]
    if blanks:
        return fail("blank render: " + ", ".join(blanks))
    w, h = Image.open(pngs[0]).size
    res["pages"] = len(pngs)
    res["png"] = [str(p) for p in pngs]
    res["checks"].append(f"opened and rendered {len(pngs)} page(s) to PNG, first page {w}x{h}, none blank")

    flat = out_dir / (src.stem + "-flat.pdf")
    flatten(pngs, flat)
    info = subprocess.run(["pdfinfo", str(flat)], capture_output=True, text=True)
    pm = re.search(r"^Pages:\s+(\d+)", info.stdout, re.M)
    if info.returncode != 0 or not pm or int(pm.group(1)) != len(pngs):
        return fail("flattened PDF did not reopen with the same page count")
    res["flat_pdf"] = str(flat)
    res["checks"].append(f"flattened PDF reopens, {pm.group(1)} page(s), {flat.stat().st_size} bytes")
    res["ok"] = True
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--out")
    ap.add_argument("--dpi", type=int, default=110)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    res = verify(Path(a.file), Path(a.out) if a.out else None, a.dpi)
    if a.json:
        print(json.dumps(res, indent=2))
    else:
        for c in res["checks"]:
            print(c)
        if res["ok"]:
            print(f"SEND THESE: {' '.join(res['png'][:3])}{' ...' if len(res['png']) > 3 else ''} and {res['flat_pdf']}")
            print(f"PROOF: {Path(res['file']).name} sha256 {res['sha256_12']}, {res['pages']} page(s) checked")
        print("RESULT: " + ("VERIFIED" if res["ok"] else "FAILED"))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
