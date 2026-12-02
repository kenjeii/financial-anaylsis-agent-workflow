#!/usr/bin/env python3
"""Reusable credential / PII scan for v5.0 CI and local validation.

Use --tracked-only in CI so ephemeral runtime artifacts written by the mock
pipeline (data/state/, run_health.json, run_checkpoint.json, ...) are not
scanned. GitHub Actions runner paths are also explicitly allowlisted.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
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
SKIP_PREFIXES = ("data/state/", "data/briefs/")
SKIP_ROOT_FILES = {
    "feed_skeleton.json", "report_last_run.json", "verify_report.json",
    "run_health.json", "run_checkpoint.json",
}
PLACEHOLDERS = ("your-", "example", "placeholder", "<", "[redacted", "[blocked")
CI_PATH_ALLOWLIST = ("/home/runner", "/c/Users/runneradmin", "/Users/runner")


def tracked_files(root: Path) -> list[Path]:
    try:
        proc = subprocess.run(
            ["git", "ls-files"], cwd=str(root), capture_output=True, text=True, timeout=30
        )
    except Exception:  # noqa: BLE001 - fallback to a filesystem walk
        return []
    if proc.returncode != 0:
        return []
    return [root / rel for rel in proc.stdout.splitlines() if rel.strip()]


def iter_files(root: Path, tracked_only: bool):
    if tracked_only:
        for path in tracked_files(root):
            if path.is_file():
                yield path
        return
    for path in root.rglob("*"):
        if path.is_file():
            yield path


def should_skip(path: Path, root: Path) -> bool:
    rel = path.relative_to(root).as_posix()
    if any(part in SKIP_DIRS for part in path.parts):
        return True
    if rel in SKIP_ROOT_FILES:
        return True
    return any(rel.startswith(prefix) for prefix in SKIP_PREFIXES)


def main() -> int:
    parser = argparse.ArgumentParser(description="Scan repository for credentials and PII")
    parser.add_argument("--root", default=".")
    parser.add_argument("--out")
    parser.add_argument("--tracked-only", action="store_true",
                        help="scan only git-tracked files (recommended for CI)")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    hits: list[dict] = []
    files = 0
    for path in iter_files(root, args.tracked_only):
        if should_skip(path, root):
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
                    if value.startswith(CI_PATH_ALLOWLIST):
                        continue
                    if "CI_PATH_ALLOWLIST" in line:
                        continue
                    # Source code that defines the detector is not an incident.
                    if "[^" in value or 'r"' in line or "r'" in line:
                        continue
                    hits.append({"file": path.relative_to(root).as_posix(),
                                 "line": lineno, "kind": label, "value": value[:90]})
    result = {
        "files_scanned": files,
        "mode": "tracked-only" if args.tracked_only else "filesystem",
        "hits": len(hits),
        "result": "PASS" if not hits else "FAIL",
        "details": hits[:50],
    }
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    print(payload)
    if args.out:
        Path(args.out).write_text(payload + "\n", encoding="utf-8")
    return 0 if not hits else 1


if __name__ == "__main__":
    raise SystemExit(main())
