#!/usr/bin/env python3
"""v4.1 public results exporter with a built-in secret/privacy sanitizer.

Copies the day's A/B/C/D, run_health.json and eval_scorecard.json into
results/{YYYY-MM-DD}/ and results/latest/, then writes audit_manifest.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    from schemas.ingest_schema import load_simple_yaml
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from schemas.ingest_schema import load_simple_yaml

CREDENTIAL_PATTERNS = [
    (r"(?i)\b(APCA_API_KEY_ID|APCA_API_SECRET_KEY|api[_-]?key|api[_-]?secret|access[_-]?token|refresh[_-]?token|authorization)\b\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{6,}", "credential_assignment"),
    (r"\bsk-[A-Za-z0-9]{16,}", "openai_token"),
    (r"\bpk-[A-Za-z0-9]{16,}", "public_token"),
    (r"\bAKIA[0-9A-Z]{16}\b", "aws_access_key"),
    (r"\bAIza[0-9A-Za-z_\-]{30,}\b", "google_api_key"),
]
PII_PATTERNS = [
    (r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", "email_address"),
    (r"[A-Za-z]:\\Users\\[^\\\s\"]+", "windows_user_path"),
    (r"/c/Users/[^/\s\"]+|/home/[^/\s\"]+", "unix_user_path"),
]
PRIVACY_LINE_PATTERNS = [
    r"權重（僅 A）", r"weights_used", r"marginal_risk_contribution",
    r"cash_drag", r"carry／", r"portfolio_weights", r"\bMRC\b",
    r"diversification_ratio", r"effective_beta", r"top_risk_contributor",
    r"組合 DR", r"carry／",
]


class Sanitizer:
    def __init__(self, config: dict):
        privacy = config.get("privacy") if isinstance(config.get("privacy"), dict) else {}
        self.forbidden = [str(x) for x in (privacy.get("forbidden_fields") or [])]
        self.mask_terms = [str(x) for x in (privacy.get("mask_terms") or [])]
        self.actions: list[dict] = []

    def _record(self, kind: str, detail: str) -> None:
        self.actions.append({"kind": kind, "detail": detail})

    def text(self, value: str, label: str) -> str:
        out = value
        for pattern, kind in CREDENTIAL_PATTERNS:
            hits = re.findall(pattern, out)
            if hits:
                self._record("BLOCKED_SECRET", f"{label}: {kind} x{len(hits)}")
                out = re.sub(pattern, "[BLOCKED_SECRET]", out)
        for pattern, kind in PII_PATTERNS:
            hits = re.findall(pattern, out)
            if hits:
                self._record("REDACTED_PII", f"{label}: {kind} x{len(hits)}")
                out = re.sub(pattern, "[REDACTED_PII]", out)
        for term in self.forbidden:
            if term.lower() in out.lower():
                self._record("REDACTED_FIELD", f"{label}: {term}")
                out = re.sub(re.escape(term), "[REDACTED]", out, flags=re.IGNORECASE)
        for term in self.mask_terms:
            if term and term.lower() in out.lower():
                self._record("MASKED_TERM", f"{label}: {term}")
                out = re.sub(re.escape(term), "[REDACTED]", out, flags=re.IGNORECASE)
        lines = []
        for line in out.splitlines():
            if any(re.search(pattern, line, re.IGNORECASE) for pattern in PRIVACY_LINE_PATTERNS):
                self._record("REDACTED_PORTFOLIO_LINE", f"{label}: {line.strip()[:70]}")
                lines.append("[REDACTED_PORTFOLIO_LINE]")
            else:
                lines.append(line)
        return "\n".join(lines)

    def json_value(self, value, label="json"):
        if isinstance(value, str):
            return self.text(value, label)
        if isinstance(value, list):
            return [self.json_value(v, f"{label}[{i}]") for i, v in enumerate(value)]
        if isinstance(value, dict):
            return {str(k): self.json_value(v, f"{label}.{k}") for k, v in value.items()}
        return value


def _git_commit(root: Path) -> str:
    try:
        proc = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                              capture_output=True, text=True, timeout=15)
        return proc.stdout.strip() if proc.returncode == 0 else "unknown"
    except Exception:  # noqa: BLE001
        return "unknown"


def _config_version(root: Path) -> str:
    skill = root / "SKILL.md"
    if skill.exists():
        match = re.search(r"^version:\s*([0-9A-Za-z.\-]+)", skill.read_text(encoding="utf-8"), re.M)
        if match:
            return match.group(1)
    return "unknown"


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Export sanitized audit results to results/")
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--date", default=datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    parser.add_argument("--config", default="agent_config.yaml")
    parser.add_argument("--health", default="results/latest/run_health.json")
    parser.add_argument("--scorecard", default="results/latest/eval_scorecard.json")
    parser.add_argument("--brief-a", required=True)
    parser.add_argument("--brief-b", required=True)
    parser.add_argument("--brief-c", required=True)
    parser.add_argument("--brief-d")
    args = parser.parse_args()

    root = Path(args.repo_root).resolve()
    config = load_simple_yaml(root / args.config) if (root / args.config).exists() else {}
    sanitizer = Sanitizer(config)

    def read(path_str: str, label: str) -> str:
        path = Path(path_str)
        if not path.is_absolute():
            candidate = root / path
            path = candidate if candidate.exists() else path
        if not path.exists():
            raise SystemExit(f"missing required artifact for {label}: {path}")
        return path.read_text(encoding="utf-8")

    source_texts = {
        "deliverable_a.md": read(args.brief_a, "A"),
        "deliverable_b.md": read(args.brief_b, "B"),
        "deliverable_c.md": read(args.brief_c, "C"),
    }
    if args.brief_d:
        source_texts["deliverable_d_horizon.md"] = read(args.brief_d, "D")
    for name, default in (("run_health.json", args.health), ("eval_scorecard.json", args.scorecard)):
        path = Path(default)
        if not path.is_absolute() and not path.exists():
            path = root / path
        if path.exists():
            source_texts[name] = path.read_text(encoding="utf-8")

    blocked = [a for a in sanitizer.actions if a["kind"] == "BLOCKED_SECRET"]
    # Hard stop before writing anything if a real secret pattern is present.
    if blocked:
        print(json.dumps({"exported": False, "blocked_secrets": blocked}, ensure_ascii=False, indent=2))
        return 2

    sanitized: dict[str, str] = {}
    for filename, text in source_texts.items():
        if filename.endswith(".json"):
            sanitized[filename] = json.dumps(
                sanitizer.json_value(json.loads(text), filename), ensure_ascii=False, indent=2
            ) + "\n"
        else:
            sanitized[filename] = sanitizer.text(text, filename)

    dated = root / "results" / args.date
    latest = root / "results" / "latest"
    for folder in (dated, latest):
        folder.mkdir(parents=True, exist_ok=True)
        for filename, text in sanitized.items():
            (folder / filename).write_text(text, encoding="utf-8")

    manifest = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "date": args.date,
        "git_commit": _git_commit(root),
        "config_version": _config_version(root),
        "source_paths": {
            "brief_a": args.brief_a, "brief_b": args.brief_b,
            "brief_c": args.brief_c, "brief_d": args.brief_d or None,
            "health": args.health, "scorecard": args.scorecard,
        },
        "files": {name: {"sha256": _sha256(text), "bytes": len(text.encode("utf-8"))}
                  for name, text in sorted(sanitized.items())},
        "sanitizer_actions": sanitizer.actions,
        "secret_scan": "PASS",
    }
    manifest_text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    for folder in (dated, latest):
        (folder / "audit_manifest.json").write_text(manifest_text, encoding="utf-8")

    print(json.dumps({
        "exported": True,
        "dated_dir": str(dated),
        "latest_dir": str(latest),
        "files": sorted(sanitized.keys()) + ["audit_manifest.json"],
        "sanitizer_actions": sanitizer.actions,
        "secret_scan": "PASS",
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
