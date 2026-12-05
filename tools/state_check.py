#!/usr/bin/env python3
"""Wake check for a bot's STATE.md.

Confirms STATE.md exists, has every required section, is fresh, lists only paths that
exist, and holds no full card, SSN or EIN style numbers or secrets. Prints a short wake
summary. Never prints secret values.

Layout: one folder per bot under a state root, each holding a STATE.md:

  <state root>/<bot-name>/STATE.md

The state root is ./bot-state by default. Override it with --root or the STATE_ROOT
environment variable. Bots are discovered from the sub-folders, so adding a bot means
adding a folder. Timestamps are written in the zone named by STATE_TZ (default
America/New_York) and labelled ET.

Exit codes: 0 ok, 1 problem (missing file, section or path, bad Updated line,
possible secret), 2 stale only (re-verify facts before using them).

Usage:
  python3 state_check.py <bot> [--max-age-hours N] [--json]
  python3 state_check.py <bot> --stamp        # refresh the Updated line to now
  python3 state_check.py --all                # one line per bot, exit 1 if any has problems
  python3 state_check.py --file /path/STATE.md
  python3 state_check.py <bot> --forbid-em-dash   # also flag em dashes (a house style rule)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ET = ZoneInfo(os.environ.get("STATE_TZ", "America/New_York"))
ROOT = Path(os.environ.get("STATE_ROOT", "bot-state"))


def list_bots(root: Path | None = None) -> list[str]:
    """Every sub-folder of the state root is a bot."""
    root = root or ROOT
    if not root.is_dir():
        return []
    return sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith("."))


def state_path(bot: str, root: Path | None = None) -> Path:
    return (root or ROOT) / bot / "STATE.md"


DEFAULT_MAX_AGE_HOURS = 36.0

REQUIRED_SECTIONS = (
    "Wake summary",
    "Verified facts",
    "Open items",
    "Files",
    "Accounts and logins",
    "Decisions by owner",
    "Do not redo",
    "Unverified",
)
DATED_SECTIONS = ("Verified facts", "Decisions by owner")

UPDATED_RE = re.compile(r"^Updated:\s*(\d{4}-\d{2}-\d{2})[ T](\d{1,2}):(\d{2})\s*(?:ET)?\s*$", re.M)
MAX_AGE_RE = re.compile(r"^Max age hours:\s*(\d+(?:\.\d+)?)\s*$", re.M)
HEADING_RE = re.compile(r"^##\s+(.+?)\s*$")
BACKTICK_PATH_RE = re.compile(r"`(/[^`\s]+)`")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")

# Patterns that must never be stored: full card or account digit runs, SSN, EIN, secret assignments.
LONG_DIGITS_RE = re.compile(r"(?<![\w-])(?:\d[ -]?){13,19}(?![\w-])")
SSN_RE = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")
EIN_RE = re.compile(r"(?<![\d-])\d{2}-\d{7}(?!\d)")
_SECRET_KEYS = r"(?:api[_-]?key|password|passwd|token|secret|authorization|bearer)"
# key=value anywhere, or "key: value" only when the key starts the line (so "behind the password: SKU" is not flagged)
SECRET_ASSIGN_RE = re.compile(
    r"(?i)(?:\b" + _SECRET_KEYS + r"\b\s*=\s*|^[\s>*-]*" + _SECRET_KEYS + r"\s*:\s*)([^\s,;\"'`]{6,})"
)
BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-+=/]{12,}")


@dataclass
class StateReport:
    path: str
    exists: bool = False
    updated: str | None = None
    age_hours: float | None = None
    max_age_hours: float = DEFAULT_MAX_AGE_HOURS
    stale: bool = False
    missing_sections: list[str] = field(default_factory=list)
    paths_checked: int = 0
    missing_paths: list[str] = field(default_factory=list)
    open_items: list[str] = field(default_factory=list)
    unverified_count: int = 0
    undated_facts: int = 0
    secret_warnings: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def exit_code(self) -> int:
        if self.problems:
            return 1
        if self.stale:
            return 2
        return 0


def now_et(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(ET)
    return now.replace(tzinfo=ET) if now.tzinfo is None else now.astimezone(ET)


def split_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in text.splitlines():
        m = HEADING_RE.match(line)
        if m:
            current = m.group(1).strip()
            sections.setdefault(current, [])
        elif current is not None:
            sections[current].append(line)
    return sections


def bullets(lines: list[str]) -> list[str]:
    out = []
    for line in lines:
        s = line.strip()
        if s.startswith("- ") and not s.lower().startswith("- [x]"):
            out.append(s[2:].strip())
    return out


def parse_updated(text: str) -> datetime | None:
    m = UPDATED_RE.search(text)
    if not m:
        return None
    day, hh, mm = m.group(1), int(m.group(2)), int(m.group(3))
    try:
        y, mo, d = (int(x) for x in day.split("-"))
        return datetime(y, mo, d, hh, mm, tzinfo=ET)
    except ValueError:
        return None


def scan_secrets(text: str) -> list[str]:
    warnings = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if LONG_DIGITS_RE.search(line):
            warnings.append(f"line {lineno}: long digit run (possible card or account number)")
        if SSN_RE.search(line):
            warnings.append(f"line {lineno}: SSN-style number")
        if EIN_RE.search(line):
            warnings.append(f"line {lineno}: full EIN-style number (keep last 4 only)")
        if SECRET_ASSIGN_RE.search(line) or BEARER_RE.search(line):
            warnings.append(f"line {lineno}: possible secret value")
    return warnings


def check_text(
    text: str,
    now: datetime | None = None,
    max_age_hours: float | None = None,
    path: str = "<text>",
    path_exists=None,
    forbid_em_dash: bool = False,
) -> StateReport:
    """Check STATE.md text. path_exists is injectable for tests (default Path.exists)."""
    exists_fn = path_exists or (lambda p: Path(p).exists())
    rep = StateReport(path=path, exists=True)
    now = now_et(now)

    if max_age_hours is None:
        m = MAX_AGE_RE.search(text)
        max_age_hours = float(m.group(1)) if m else DEFAULT_MAX_AGE_HOURS
    rep.max_age_hours = max_age_hours

    updated = parse_updated(text)
    if updated is None:
        rep.problems.append("no valid 'Updated: YYYY-MM-DD HH:MM ET' line")
    else:
        rep.updated = updated.strftime("%Y-%m-%d %H:%M ET")
        rep.age_hours = round((now - updated).total_seconds() / 3600.0, 1)
        if rep.age_hours < -0.1:
            rep.problems.append(f"Updated line is in the future ({rep.updated})")
        elif rep.age_hours > max_age_hours:
            rep.stale = True

    sections = split_sections(text)
    for name in REQUIRED_SECTIONS:
        if name not in sections:
            rep.missing_sections.append(name)
    if rep.missing_sections:
        rep.problems.append("missing sections: " + ", ".join(rep.missing_sections))

    seen: set[str] = set()
    for line in sections.get("Files", []):
        low = line.lower()
        if "(optional" in low or "(future" in low:
            continue
        for p in BACKTICK_PATH_RE.findall(line):
            p = p.rstrip(".,;:")
            if p in seen:
                continue
            seen.add(p)
            rep.paths_checked += 1
            if not exists_fn(p):
                rep.missing_paths.append(p)
    if rep.missing_paths:
        rep.problems.append(f"{len(rep.missing_paths)} listed path(s) missing")

    rep.open_items = bullets(sections.get("Open items", []))
    rep.unverified_count = len(bullets(sections.get("Unverified", [])))
    for name in DATED_SECTIONS:
        for b in bullets(sections.get(name, [])):
            if not DATE_RE.search(b):
                rep.undated_facts += 1

    rep.secret_warnings = scan_secrets(text)
    if rep.secret_warnings:
        rep.problems.append(f"{len(rep.secret_warnings)} possible secret or full-number line(s)")
    if forbid_em_dash and "\u2014" in text:
        rep.problems.append("em dash found (house style: no em dashes)")
    return rep


def check_file(path: Path, now: datetime | None = None, max_age_hours: float | None = None,
               forbid_em_dash: bool = False) -> StateReport:
    if not path.exists():
        rep = StateReport(path=str(path), exists=False)
        rep.problems.append("STATE.md does not exist: create it from the template before any work")
        return rep
    return check_text(path.read_text(encoding="utf-8"), now=now, max_age_hours=max_age_hours,
                      path=str(path), forbid_em_dash=forbid_em_dash)


def stamp_file(path: Path, now: datetime | None = None) -> str:
    """Rewrite the Updated line to now (ET). Keeps one STATE.md.bak. Returns the new stamp."""
    text = path.read_text(encoding="utf-8")
    stamp = now_et(now).strftime("%Y-%m-%d %H:%M ET")
    if UPDATED_RE.search(text):
        new = UPDATED_RE.sub(f"Updated: {stamp}", text, count=1)
    else:
        new = f"Updated: {stamp}\n" + text
    path.with_name(path.name + ".bak").write_text(text, encoding="utf-8")
    path.write_text(new, encoding="utf-8")
    return stamp


def wake_summary(rep: StateReport, top: int = 5) -> str:
    lines = []
    if not rep.exists:
        lines.append(f"STATE: MISSING ({rep.path})")
    else:
        fresh = "STALE, re-verify before use" if rep.stale else "fresh"
        age = "unknown age" if rep.age_hours is None else f"{rep.age_hours}h old of {rep.max_age_hours:g}h max"
        lines.append(f"STATE: {rep.path} updated {rep.updated or 'unknown'} ({age}, {fresh})")
        lines.append(f"Paths: {rep.paths_checked - len(rep.missing_paths)}/{rep.paths_checked} exist")
        for p in rep.missing_paths:
            lines.append(f"  MISSING PATH: {p}")
        lines.append(f"Open items: {len(rep.open_items)}; unverified: {rep.unverified_count}; undated facts: {rep.undated_facts}")
        for i, item in enumerate(rep.open_items[:top], 1):
            lines.append(f"  {i}. {item[:160]}")
        if len(rep.open_items) > top:
            lines.append(f"  ... {len(rep.open_items) - top} more in STATE.md")
        for w in rep.secret_warnings:
            lines.append(f"  SECRET CHECK: {w}")
    for p in rep.problems:
        lines.append(f"PROBLEM: {p}")
    lines.append("RESULT: " + {0: "OK", 1: "PROBLEMS", 2: "STALE"}[rep.exit_code])
    return "\n".join(lines)


def check_all(max_age_hours: float | None = None, forbid_em_dash: bool = False) -> int:
    worst = 0
    for bot in list_bots():
        rep = check_file(state_path(bot), max_age_hours=max_age_hours, forbid_em_dash=forbid_em_dash)
        label = {0: "OK", 1: "PROBLEMS", 2: "STALE"}[rep.exit_code]
        extra = "; ".join(rep.problems)[:140] if rep.problems else ""
        print(f"{bot:18} {label:9} {rep.updated or 'no state':20} {extra}")
        if rep.exit_code == 1 or (rep.exit_code == 2 and worst == 0):
            worst = rep.exit_code
    return worst


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check a bot STATE.md at wake")
    ap.add_argument("bot", nargs="?", help="bot name (a folder under the state root)")
    ap.add_argument("--root", help="state root folder (default ./bot-state or $STATE_ROOT)")
    ap.add_argument("--forbid-em-dash", action="store_true", help="flag em dashes as a problem")
    ap.add_argument("--all", action="store_true", help="check every bot, one line each")
    ap.add_argument("--file", help="explicit path to a STATE.md")
    ap.add_argument("--max-age-hours", type=float, default=None)
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    ap.add_argument("--stamp", action="store_true", help="refresh the Updated line to now (ET), then check")
    args = ap.parse_args(argv)
    if args.root:
        global ROOT
        ROOT = Path(args.root)

    if args.all:
        return check_all(args.max_age_hours, args.forbid_em_dash)
    if args.file:
        path = Path(args.file)
    elif args.bot:
        path = state_path(args.bot)
    else:
        ap.error("give a bot name or --file")
        return 1

    if args.stamp and path.exists():
        stamp_file(path)
    rep = check_file(path, max_age_hours=args.max_age_hours, forbid_em_dash=args.forbid_em_dash)
    if args.json:
        data = rep.__dict__.copy()
        data["exit_code"] = rep.exit_code
        print(json.dumps(data, ensure_ascii=True, indent=2))
    else:
        print(wake_summary(rep))
    return rep.exit_code


if __name__ == "__main__":
    sys.exit(main())
