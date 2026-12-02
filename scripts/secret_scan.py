#!/usr/bin/env python3
"""Reusable credential / PII scan for v5.0 CI and local validation."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

PATTERNS = [
    ("credential", re.compile(r"(?i)\b(APCA_API_KEY_ID|APCA_API_SECRET_KEY|api[_-]?key|api[_-]?secret|access[_-]?token|refresh[_-]?token)\b\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{8,}")),
    ("openai_token", re.compile(r"\bsk-[A-Za-z0-9]{16,}")),
    ("aws_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("google_key", re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}\b")),
    ("email", re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")),
    ("windows_user_path", re.compile(r"[A-Za-z]:\\Users\\[^\\\s\"]+")),
    ("unix_user_path", re.compile(r"/c/Users/[^/\s\"]+|/home/[^/\s\"]+")),
]
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache"}
PLACEHOLDERS = ("your-", "example", "placeholder", "<", "[redacted", "[blocked")


def main() -> int:
    parser = argparse.ArgumentParser(description="Scan repository for credentials and PII")
    parser.add_argument("--root", default=".")
    parser.add_argument("--out")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    hits: list[dict] = []
    files = 0
    for path in root.rglob("*"):
        if not path.is_file() or any(part in SKIP_DIRS for part in path.parts):
            continue
        files += 1
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            for label, pattern in PATTERNS:
                for match in pattern.finditer(line):
                    value = match.group(0)
                    if any(p in value.lower() for p in PLACEHOLDERS):
                        continue
                    # Source code that defines the detector is not an incident.
                    if "[^" in value or 'r"' in line or "r'" in line:
                        continue
                    hits.append({"file": str(path.relative_to(root)),
                                 "line": lineno, "kind": label, "value": value[:90]})
    result = {"files_scanned": files, "hits": len(hits), "result": "PASS" if not hits else "FAIL",
              "details": hits[:50]}
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    print(payload)
    if args.out:
        Path(args.out).write_text(payload + "\n", encoding="utf-8")
    return 0 if not hits else 1


if __name__ == "__main__":
    raise SystemExit(main())
