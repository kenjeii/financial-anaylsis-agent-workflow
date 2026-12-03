"""v4.1 boundary validator for latest_ingest.json — zero external dependencies.

Also exposes load_simple_yaml() so health_check.py and export_results.py can
read agent_config.yaml without PyYAML.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse


def load_local_env(start_dir: str | Path | None = None) -> list[str]:
    """Load key=value pairs from local .env files into os.environ (setdefault only).

    Never overwrites existing shell environment variables and never prints values.
    """
    base = Path(start_dir).resolve() if start_dir else Path(__file__).resolve().parents[1]
    loaded: list[str] = []
    for candidate in (base / ".env", base.parent / ".env"):
        if not candidate.is_file():
            continue
        try:
            for raw in candidate.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                if line.startswith("export "):
                    line = line[7:].strip()
                key, _, val = line.partition("=")
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = val
                    loaded.append(key)
        except OSError:
            continue
    return loaded

REQUIRED_TOP_LEVEL = [
    "fred_csvs",
    "btc_etf_flows",
    "candidate_signals",
    "horizon_signals",
    "forecast_market_snapshots",
    "structured_canaries",
    "alpaca_data",
]

FARSIDE_FUND_KEYS = [
    "ibit_m", "fbtc_m", "bitb_m", "arkb_m", "btco_m", "ezbc_m",
    "brrr_m", "hodl_m", "btcw_m", "msbt_m", "gbtc_m", "btc_m",
]

DEFAULT_PILLARS = {
    "GEOPOLITICS_ORDER", "TECH_SUBSTRATE",
    "ECONOMY_PRODUCTIVITY", "SOCIETY_DEMOGRAPHICS",
}
DEFAULT_HORIZONS = {"6-12M", "1-3Y", "3-5Y"}


class ValidationError(Exception):
    pass


def _strip_comment(line: str) -> str:
    quote = None
    for i, ch in enumerate(line):
        if ch in ("'", '"'):
            if quote is None:
                quote = ch
            elif quote == ch:
                quote = None
        elif ch == "#" and quote is None:
            return line[:i].rstrip()
    return line.rstrip()


def _scalar(raw: str):
    value = raw.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    low = value.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "~", ""):
        return None
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    if re.fullmatch(r"-?\d+\.\d+", value):
        return float(value)
    return value


def load_simple_yaml(path: str | Path) -> dict:
    """Parse the small YAML subset used by agent_config.yaml."""
    text = Path(path).read_text(encoding="utf-8")
    rows: list[tuple[int, str]] = []
    for raw in text.splitlines():
        line = _strip_comment(raw)
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        rows.append((indent, line.strip()))
    if not rows:
        return {}

    def parse(idx: int, indent: int):
        if rows[idx][1].startswith("- "):
            arr = []
            while idx < len(rows) and rows[idx][0] == indent and rows[idx][1].startswith("- "):
                arr.append(_scalar(rows[idx][1][2:]))
                idx += 1
            return arr, idx
        obj: dict = {}
        while idx < len(rows) and rows[idx][0] == indent and not rows[idx][1].startswith("- "):
            key, sep, rest = rows[idx][1].partition(":")
            if not sep:
                idx += 1
                continue
            key = key.strip()
            rest = rest.strip()
            idx += 1
            if rest:
                obj[key] = _scalar(rest)
            elif idx < len(rows) and rows[idx][0] > indent:
                child, idx = parse(idx, rows[idx][0])
                obj[key] = child
            else:
                obj[key] = {}
        return obj, idx

    parsed, _ = parse(0, rows[0][0])
    return parsed if isinstance(parsed, dict) else {}


def _host(url: str) -> str:
    raw = (url or "").strip()
    parsed = urlparse(raw if "://" in raw else f"https://{raw}") if raw else None
    host = (parsed.hostname or "").lower() if parsed else ""
    return host[4:] if host.startswith("www.") else host


def _domain_matches(host: str, domains: list[str]) -> bool:
    return bool(host) and any(host == d or host.endswith("." + d) for d in domains if d)


def _valid_url(url: str) -> bool:
    if not url:
        return True  # allowed for unverified sources, reported as a warning
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def validate_ingest(data: dict, config: dict | None = None) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    config = config or {}
    sources_cfg = config.get("sources") if isinstance(config.get("sources"), dict) else {}
    pillars = set(sources_cfg.get("world_horizon_pillars") or DEFAULT_PILLARS)
    blocked = list(sources_cfg.get("blocked_domain_overrides") or [])
    allowed_override = list(sources_cfg.get("allowed_domain_overrides") or [])

    if not isinstance(data, dict):
        return {"valid": False, "errors": ["ingest root must be a JSON object"],
                "warnings": [], "summary": {}}

    for key in REQUIRED_TOP_LEVEL:
        if key not in data:
            errors.append(f"missing required top-level field: {key}")

    fred = data.get("fred_csvs")
    if not isinstance(fred, dict) or not fred:
        errors.append("fred_csvs must be a non-empty object")
    else:
        for sid, text in fred.items():
            if not isinstance(text, str) or not text.strip():
                errors.append(f"fred_csvs.{sid} is empty")
                continue
            lines = [ln for ln in text.splitlines() if ln.strip()]
            if not lines or not lines[0].lower().startswith("observation_date,"):
                errors.append(f"fred_csvs.{sid} missing CSV header")
            if len(lines) < 2:
                errors.append(f"fred_csvs.{sid} has no data rows")

    flows = data.get("btc_etf_flows")
    if not isinstance(flows, list):
        errors.append("btc_etf_flows must be a list")
    else:
        for idx, row in enumerate(flows[:6]):
            if not isinstance(row, dict):
                errors.append(f"btc_etf_flows[{idx}] must be an object")
                continue
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(row.get("date", ""))):
                errors.append(f"btc_etf_flows[{idx}].date invalid")
            try:
                float(row.get("total_m"))
            except (TypeError, ValueError):
                errors.append(f"btc_etf_flows[{idx}].total_m must be numeric")
            for key in FARSIDE_FUND_KEYS:
                if key not in row:
                    errors.append(f"btc_etf_flows[{idx}] missing {key}")

    signal_specs = [("candidate_signals", False), ("horizon_signals", True)]
    kept_counts = {}
    for field, is_horizon in signal_specs:
        values = data.get(field)
        kept_counts[field] = len(values) if isinstance(values, list) else 0
        if not isinstance(values, list):
            errors.append(f"{field} must be a list")
            continue
        for idx, sig in enumerate(values):
            if not isinstance(sig, dict):
                errors.append(f"{field}[{idx}] must be an object")
                continue
            for key in ("title", "source", "published_date"):
                if not str(sig.get(key, "")).strip():
                    errors.append(f"{field}[{idx}].{key} is required")
            try:
                score = float(sig.get("score"))
                if not 0 <= score <= 10:
                    errors.append(f"{field}[{idx}].score out of 0-10 range")
            except (TypeError, ValueError):
                errors.append(f"{field}[{idx}].score must be numeric")
            url = str(sig.get("url", ""))
            if not _valid_url(url):
                errors.append(f"{field}[{idx}].url is not a valid http(s) URL")
            if not url:
                warnings.append(f"{field}[{idx}] has no primary URL; cap at score 8")
            host = _host(url)
            if _domain_matches(host, blocked):
                errors.append(f"{field}[{idx}] uses blocked secondary domain {host}")
            if is_horizon:
                pillar = str(sig.get("pillar", "")).upper()
                horizon = str(sig.get("horizon", ""))
                if pillar not in pillars:
                    errors.append(f"{field}[{idx}].pillar {pillar} not enabled")
                if horizon not in DEFAULT_HORIZONS:
                    errors.append(f"{field}[{idx}].horizon {horizon} invalid")
            if allowed_override and _domain_matches(host, allowed_override):
                warnings.append(f"{field}[{idx}] domain {host} is an override; verify primary status")

    snaps = data.get("forecast_market_snapshots")
    if not isinstance(snaps, list):
        errors.append("forecast_market_snapshots must be a list")
    else:
        for idx, snap in enumerate(snaps):
            if not isinstance(snap, dict):
                errors.append(f"forecast_market_snapshots[{idx}] must be an object")
                continue
            if not str(snap.get("id", "")).strip():
                errors.append(f"forecast_market_snapshots[{idx}].id is required")
            try:
                prob = float(snap.get("prob_pct"))
                if not 0 <= prob <= 100:
                    errors.append(f"forecast_market_snapshots[{idx}].prob_pct out of range")
            except (TypeError, ValueError):
                errors.append(f"forecast_market_snapshots[{idx}].prob_pct must be numeric")
            if not _valid_url(str(snap.get("url", ""))):
                errors.append(f"forecast_market_snapshots[{idx}].url invalid")

    if not isinstance(data.get("structured_canaries"), dict):
        errors.append("structured_canaries must be an object")

    alpaca = data.get("alpaca_data")
    if not isinstance(alpaca, dict) or not alpaca.get("status"):
        errors.append("alpaca_data must be an object with a status field")
    else:
        try:
            datetime.fromisoformat(str(alpaca.get("fetched_utc", "")).replace("Z", "+00:00"))
        except ValueError:
            warnings.append("alpaca_data.fetched_utc is not ISO-8601")

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "fred_series": len(fred) if isinstance(fred, dict) else 0,
            "farside_rows": len(flows) if isinstance(flows, list) else 0,
            **kept_counts,
            "forecast_snapshots": len(snaps) if isinstance(snaps, list) else 0,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate latest_ingest.json (stdlib only)")
    parser.add_argument("--ingest", required=True, type=Path)
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    config = load_simple_yaml(args.config) if args.config and args.config.exists() else {}
    try:
        data = json.loads(args.ingest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        result = {"valid": False, "errors": [f"cannot read ingest: {exc}"], "warnings": [], "summary": {}}
    else:
        result = validate_ingest(data, config)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("VALID" if result["valid"] else "INVALID")
        for err in result["errors"]:
            print("ERROR", err)
        for warn in result["warnings"]:
            print("WARN ", warn)
        print(json.dumps(result["summary"], ensure_ascii=False))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
