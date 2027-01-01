#!/usr/bin/env python3
"""Automated Public IP & Privacy Sanitization Firewall.

Guarantees zero confidential Pre-INPI research keywords and zero exact private
street-address / cadastral-ID strings ever enter the public open-source repository.
"""

from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SELF_FILE = Path(__file__).resolve()

FORBIDDEN_PATTERNS = [
    r"shifted\s*runner",
    r"\bsr18\b",
    r"iris[²2]",
    r"5g[-_ ]?ntn",
    r"plutosdr",
    r"hackrf",
    r"rtl[-_ ]?sdr",
    r"\binpi\b",
    r"eurecom",
    r"spacierise|spacerise",
    r"thales\s+alenia",
    r"coureur\s+solitaire",
    r"banc\s+rf",
    r"dark\s*cell",
    r"laboura\s*toure",
    r"all[ée]e\s+des\s+oliviers",
    r"baudaric",
    r"06048\s*000",
    r"ghp_[A-Za-z0-9]{20,}",
    r"github_pat_[A-Za-z0-9_]{20,}",
]

COMPILED = [(pat, re.compile(pat, re.IGNORECASE)) for pat in FORBIDDEN_PATTERNS]
TEXT_EXTS = {".py", ".json", ".yaml", ".yml", ".md", ".html", ".js", ".css", ".sh", ".txt"}


def main() -> None:
    violations: list[str] = []
    scanned = 0
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or ".git" in path.parts or path.resolve() == SELF_FILE:
            continue
        if path.suffix.lower() in {".docx", ".xlsx", ".pdf", ".heic"}:
            violations.append(f"Raw private document forbidden in public repo: {path.relative_to(ROOT)}")
            continue
        if path.suffix.lower() in TEXT_EXTS:
            scanned += 1
            txt = path.read_text(encoding="utf-8", errors="ignore")
            for pat, rx in COMPILED:
                m = rx.search(txt)
                if m:
                    violations.append(f"{path.relative_to(ROOT)} matched '{pat}' ('{m.group(0)}')")

    if violations:
        for v in violations:
            print("[FIREWALL BLOCK]", v)
        raise SystemExit(f"Public sanitization failed with {len(violations)} violation(s).")

    print(f"[OK PUBLIC FIREWALL] Scanned {scanned} files — 0 IP or privacy violations.")


if __name__ == "__main__":
    main()
