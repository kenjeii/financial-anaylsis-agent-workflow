#!/usr/bin/env python3
"""v4.1 offline State & Health checker.

Reads the acquired artifacts, the engine report and the day's deliverables,
then emits run_health.json designed for an independent AI auditor. It detects
failures that are invisible in the prose of Deliverable A/B/C/D.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    from schemas.ingest_schema import load_simple_yaml
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from schemas.ingest_schema import load_simple_yaml

CRITICAL_FLAGS = {
    "ALPACA_DEGRADED_OR_MISSING",
    "FRED_EMPTY_OR_STALE_SPIKE",
    "SPREAD_DATE_MISMATCH_LAG",
    "HORIZON_FEED_SILENT_EMPTY",
    "SOURCE_HYGIENE_BREACH",
    "BC_VALIDATION_FAILED_OR_MISSING",
    "LEDGER_NOT_UPDATED",
    "DELIVERABLE_A_MISSING",
}
WARNING_FLAGS = {
    "FARSIDE_PROVISIONAL_OR_INCOMPLETE", "FEED_FETCH_ERRORS",
    "ALPHA_CROWDING_UNDISCLOSED", "ALPHA_WATCHLIST_MISSING",
}
CRITICAL_FLAGS.add("VERIFY_COMPILER_FAILED")

HINT_MAP = {
    "VERIFY_COMPILER_FAILED": "Run scripts/verify_deliverables.py and fix every error before export; errors list is embedded in verify_report.json.",
    "FEED_FETCH_ERRORS": "Inspect feed_errors from fetch_feeds.py; failures degrade silently if the Collector reuses stale base-ingest values.",
    "ALPHA_CROWDING_UNDISCLOSED": "Check Section 9 of Deliverable A against alpha_screen_report.json; every ALREADY_EXTENDED / DISGUISED_QQQ_BETA / ILLIQUID_OR_MISSING flag must be disclosed.",
    "ALPHA_WATCHLIST_MISSING": "alpha_scout is enabled but watchlist.jsonl was not found; run alpha_screener.py --log-watchlist.",


    "ALPACA_DEGRADED_OR_MISSING": "Check fetch_alpaca.py stdout, feed=sip window (now-20m), adjustment=all, and any SUSPECT_TICK flag in alpaca_analytics.data_quality_flags.",
    "FRED_EMPTY_OR_STALE_SPIKE": "Check that every fredgraph.csv URL carried &cosd=; verify the dated last row and that Deliverable A quotes the stale date instead of calling it today's move.",
    "SPREAD_DATE_MISMATCH_LAG": "Verify _latest_common_pair() dates inside diff_and_state.py and check whether Deliverable A incorrectly describes a lagged spread/liquidity print as fresh.",
    "FARSIDE_PROVISIONAL_OR_INCOMPLETE": "Re-fetch farside.co.uk/btc and confirm all 12 fund cells plus the rightmost total; never use a PROVISIONAL row for BTC action thresholds.",
    "HORIZON_FEED_SILENT_EMPTY": "Check Metaculus auth, BIS RSS availability, and that English-first horizon searches actually populated horizon_signals and forecast_market_snapshots.",
    "SOURCE_HYGIENE_BREACH": "Trace dropped Chinese secondary URLs back to primary English/official sources; confirm primary_share_pct >= configured minimum before writing B/C.",
    "BC_VALIDATION_FAILED_OR_MISSING": "Run --validate-bc again after the Humanizer pass; check B length 380-700, C 110-210, banned phrasing, and the standalone disclaimer paragraph.",
    "LEDGER_NOT_UPDATED": "Run --log-decision for today; if Deliverable D or Section 8 fired, upsert every forecast_id with --log-forecast before export_results.py.",
    "DELIVERABLE_A_MISSING": "Agent 02 must write {date}.md before health_check.py; B/C without A is an incomplete run.",
}


def _first_existing(root: Path, candidates: list[str]) -> Path | None:
    for rel in candidates:
        path = root / rel if not Path(rel).is_absolute() else Path(rel)
        if path.exists():
            return path
    return None


def _rel(path: Path | None, root: Path) -> str | None:
    """Prefer a repo-relative path so CI runner paths never leak into reports."""
    if path is None:
        return None
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path)


def _load_json(path: Path | None, default=None):
    if path is None or not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _age_days(date_str: str, as_of: str) -> int | None:
    try:
        d1 = datetime.strptime(str(date_str)[:10], "%Y-%m-%d")
        d2 = datetime.strptime(str(as_of)[:10], "%Y-%m-%d")
    except (TypeError, ValueError):
        return None
    return (d2 - d1).days


def _add_flag(flags: list[dict], code: str, message: str, observed, expected) -> None:
    flags.append({
        "code": code,
        "severity": "CRITICAL" if code in CRITICAL_FLAGS else "WARNING",
        "message": message,
        "observed": observed,
        "expected": expected,
    })


def _detail(checks: list[dict], name: str, status: str, observed, expected, delta="") -> None:
    checks.append({
        "check": name,
        "status": status,
        "observed": observed,
        "expected": expected,
        "delta": delta,
    })


def build_report(args) -> dict:
    root = Path(args.repo_root).resolve()
    config = load_simple_yaml(Path(args.config)) if Path(args.config).exists() else {}
    sources = config.get("sources") if isinstance(config.get("sources"), dict) else {}
    pipeline = config.get("pipeline") if isinstance(config.get("pipeline"), dict) else {}
    freshness = pipeline.get("freshness_max_age_days") if isinstance(pipeline.get("freshness_max_age_days"), dict) else {}

    alpaca_path = Path(args.alpaca) if args.alpaca else _first_existing(root, [
        "alpaca_latest.json", "data/state/alpaca_latest.json",
    ])
    ingest_path = Path(args.ingest) if args.ingest else _first_existing(root, [
        "latest_ingest.json", "data/state/latest_ingest.json",
    ])
    report_path = Path(args.report) if args.report else _first_existing(root, [
        "report_last_run.json", "data/state/report_last_run.json",
    ])
    state_path = Path(args.state) if args.state else _first_existing(root, [
        "portfolio_brief_state.json", "data/state/portfolio_brief_state.json",
    ])
    decision_path = Path(args.decision_log) if args.decision_log else _first_existing(root, [
        "decision_log.jsonl", "data/state/decision_log.jsonl",
    ])
    forecast_path = Path(args.forecast_log) if args.forecast_log else _first_existing(root, [
        "forecast_log.jsonl", "data/state/forecast_log.jsonl",
    ])

    report = _load_json(report_path, {}) or {}
    date_str = args.date or str(report.get("run_utc", ""))[:10] or datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def brief_path(explicit: str | None, suffixes: list[str]) -> Path | None:
        if explicit:
            return Path(explicit)
        for suffix in suffixes:
            found = _first_existing(root, [f"{date_str}{suffix}", f"data/briefs/{date_str}{suffix}"])
            if found:
                return found
        return None

    a_path = brief_path(args.brief_a, [".md"])
    b_path = brief_path(args.brief_b, ["-digest.md"])
    c_path = brief_path(args.brief_c, ["-x.md"])
    d_path = brief_path(args.brief_d, ["-horizon.md"])

    alpaca = _load_json(alpaca_path, {}) or {}
    ingest = _load_json(ingest_path, {}) or {}
    flags: list[dict] = []
    checks: list[dict] = []

    # 1. Alpaca acquisition integrity
    expected_symbols = list(sources.get("alpaca_expected_symbols") or [])
    status = str(alpaca.get("status", "MISSING"))
    stock_bars = alpaca.get("stock_bars") if isinstance(alpaca.get("stock_bars"), dict) else {}
    crypto_bars = alpaca.get("crypto_bars") if isinstance(alpaca.get("crypto_bars"), dict) else {}
    present = set(stock_bars) | set(crypto_bars)
    missing = [s for s in expected_symbols if s not in present]
    aa = report.get("alpaca_analytics") if isinstance(report.get("alpaca_analytics"), dict) else {}
    dq = aa.get("data_quality_flags") if isinstance(aa.get("data_quality_flags"), list) else []
    suspect = [x for x in dq if "SUSPECT_TICK" in json.dumps(x, ensure_ascii=False)]
    if status != "OK" or missing or suspect:
        _add_flag(flags, "ALPACA_DEGRADED_OR_MISSING",
                  "Alpaca acquisition degraded, incomplete, or contains a suspect tick",
                  {"status": status, "missing": missing, "suspect": suspect},
                  {"status": "OK", "missing": [], "suspect": []})
    _detail(checks, "alpaca", "FAIL" if status != "OK" or missing or suspect else "PASS",
            {"status": status, "symbols_found": len(present), "missing": missing},
            {"status": "OK", "symbols_expected": len(expected_symbols)})

    # 2. FRED emptiness / staleness
    fred = ingest.get("fred_csvs") if isinstance(ingest.get("fred_csvs"), dict) else {}
    empty = [k for k, v in fred.items() if not isinstance(v, str) or not v.strip()]
    core = {"DGS10": "daily", "BAMLH0A0HYM2": "daily", "SOFR": "daily"}
    indicators = report.get("indicators") if isinstance(report.get("indicators"), dict) else {}
    stale_core = []
    for sid, kind in core.items():
        info = indicators.get(sid)
        if not isinstance(info, dict):
            stale_core.append({"series": sid, "reason": "MISSING"})
            continue
        age = info.get("age_days")
        if age is None:
            age = _age_days(info.get("latest_date"), date_str)
        threshold = freshness.get(kind, 7)
        if age is not None and age > threshold:
            stale_core.append({"series": sid, "latest_date": info.get("latest_date"),
                               "age_days": age, "freshness_status": info.get("freshness_status")})
    if empty or stale_core:
        _add_flag(flags, "FRED_EMPTY_OR_STALE_SPIKE",
                  "FRED CSV empty or a core series is unexpectedly stale/missing",
                  {"empty_csvs": empty, "stale_core": stale_core},
                  {"empty_csvs": [], "stale_core": [], "max_age_days": freshness})
    _detail(checks, "fred", "FAIL" if empty or stale_core else "PASS",
            {"series_count": len(fred), "empty": empty, "stale_core": stale_core},
            {"core_series": list(core), "max_daily_age_days": freshness.get("daily", 7)})

    # 3. Derived spread / liquidity date lag
    lag_keys = ["SOFR_IORB_SPREAD", "FED_NET_LIQUIDITY", "IMPLIED_10Y_BREAKEVEN", "CCC_HY_SPREAD"]
    lagged = []
    for key in lag_keys:
        info = indicators.get(key)
        if not isinstance(info, dict):
            continue
        age = info.get("age_days")
        if age is None:
            age = _age_days(info.get("latest_date"), date_str)
        threshold = (
            freshness.get("net_liquidity_age_days", 10) if key == "FED_NET_LIQUIDITY"
            else freshness.get("spread_lag_days", 5)
        )
        if age is not None and age > threshold:
            lagged.append({"key": key, "latest_date": info.get("latest_date"),
                           "age_days": age, "threshold_days": threshold})
        if info.get("aligned_on_common_date") is False:
            lagged.append({"key": key, "reason": "aligned_on_common_date=false"})
    if lagged:
        _add_flag(flags, "SPREAD_DATE_MISMATCH_LAG",
                  "Derived spread or liquidity series lags beyond the configured threshold",
                  lagged, {"max_lag_days": freshness.get("spread_lag_days", 5)})
    _detail(checks, "derived_date_alignment", "FAIL" if lagged else "PASS",
            lagged or "all derived series within threshold",
            {"checked": lag_keys, "spread_lag_days": freshness.get("spread_lag_days", 5)})

    # 4. Farside provisional / incomplete
    btc = report.get("btc_etf_summary") if isinstance(report.get("btc_etf_summary"), dict) else {}
    details = btc.get("details") if isinstance(btc.get("details"), dict) else {}
    fund_count = details.get("fund_columns_present", 0)
    total = btc.get("latest_total_m")
    fund_sum = details.get("fund_sum_m")
    tolerance = float(pipeline.get("farside_sum_tolerance_m", 0.5))
    sum_ok = total is not None and fund_sum is not None and abs(float(total) - float(fund_sum)) < tolerance
    if not btc or btc.get("validation_status") != "VERIFIED" or int(fund_count or 0) < int(pipeline.get("farside_fund_count", 12)) or not sum_ok:
        _add_flag(flags, "FARSIDE_PROVISIONAL_OR_INCOMPLETE",
                  "Latest Farside row is provisional or incomplete and cannot drive BTC thresholds",
                  {"latest_date": btc.get("latest_date"), "status": btc.get("validation_status"),
                   "fund_columns_present": fund_count, "total_m": total, "fund_sum_m": fund_sum},
                  {"status": "VERIFIED", "fund_columns_present": int(pipeline.get("farside_fund_count", 12)),
                   "sum_tolerance_m": tolerance})
    _detail(checks, "farside", "WARN" if any(f["code"] == "FARSIDE_PROVISIONAL_OR_INCOMPLETE" for f in flags) else "PASS",
            {"latest_date": btc.get("latest_date"), "status": btc.get("validation_status"),
             "fund_columns_present": fund_count, "total_m": total, "fund_sum_m": fund_sum},
            {"status": "VERIFIED", "fund_columns_present": 12})

    # 5. Horizon feed silent empty
    horizon = report.get("horizon_analytics") if isinstance(report.get("horizon_analytics"), dict) else {}
    ingest_horizon = ingest.get("horizon_signals") if isinstance(ingest.get("horizon_signals"), list) else []
    ingest_snaps = ingest.get("forecast_market_snapshots") if isinstance(ingest.get("forecast_market_snapshots"), list) else []
    if pipeline.get("world_horizon") and not ingest_horizon and not ingest_snaps:
        _add_flag(flags, "HORIZON_FEED_SILENT_EMPTY",
                  "World horizon enabled but both horizon_signals and forecast_market_snapshots are empty",
                  {"horizon_signals": len(ingest_horizon), "forecast_market_snapshots": len(ingest_snaps)},
                  {"at_least_one_non_empty": True})
    _detail(checks, "horizon_feeds", "FAIL" if not ingest_horizon and not ingest_snaps and pipeline.get("world_horizon") else "PASS",
            {"horizon_signals": len(ingest_horizon), "snapshots": len(ingest_snaps),
             "section8_triggered": horizon.get("daily_section8_triggered")},
            {"world_horizon_enabled": bool(pipeline.get("world_horizon"))})

    # 6. Source hygiene breach
    hygiene = report.get("source_hygiene_report") if isinstance(report.get("source_hygiene_report"), dict) else {}
    h_hygiene = horizon.get("horizon_hygiene_report") if isinstance(horizon.get("horizon_hygiene_report"), dict) else {}
    min_share = float(sources.get("primary_share_min_pct", 70))
    breaches = []
    for label, obj in (("market", hygiene), ("horizon", h_hygiene)):
        if not obj:
            continue
        blocked = int(obj.get("blocked_secondary_count", 0))
        share = float(obj.get("primary_share_pct", 0))
        if blocked > 0 or share < min_share:
            breaches.append({"scope": label, "blocked": blocked, "primary_share_pct": share})
    if breaches:
        _add_flag(flags, "SOURCE_HYGIENE_BREACH",
                  "A Chinese secondary source was intercepted or primary share fell below target",
                  breaches, {"primary_share_min_pct": min_share, "blocked_secondary_count": 0})
    _detail(checks, "source_hygiene", "FAIL" if breaches else "PASS",
            breaches or {"market_primary_pct": hygiene.get("primary_share_pct"),
                         "horizon_primary_pct": h_hygiene.get("primary_share_pct")},
            {"primary_share_min_pct": min_share})

    # 7. B/C validator
    bc_result = None
    bc_error = None
    if state_path is None:
        bc_error = "state file not found"
    elif b_path is None or c_path is None or not b_path.exists() or not c_path.exists():
        bc_error = f"brief files missing: B={b_path}, C={c_path}"
    else:
        engine = Path(args.engine) if Path(args.engine).is_absolute() else root / args.engine
        try:
            proc = subprocess.run(
                [sys.executable, str(engine), "--validate-bc", "--state", str(state_path),
                 "--file-b", str(b_path), "--file-c", str(c_path)],
                capture_output=True, text=True, timeout=60,
            )
            bc_result = json.loads(proc.stdout)
            if proc.returncode != 0:
                bc_error = f"validator exit {proc.returncode}: {proc.stderr.strip()[:300]}"
        except Exception as exc:  # noqa: BLE001 - diagnostic tool must not crash
            bc_error = f"{type(exc).__name__}: {exc}"
    if bc_error or not bc_result or not bc_result.get("passed"):
        _add_flag(flags, "BC_VALIDATION_FAILED_OR_MISSING",
                  "Reader copy is missing or --validate-bc did not pass",
                  {"error": bc_error, "result": bc_result},
                  {"passed": True, "b_chars": "380-700", "c_chars": "110-210"})
    _detail(checks, "bc_validator", "PASS" if bc_result and bc_result.get("passed") and not bc_error else "FAIL",
            bc_result or {"error": bc_error}, {"passed": True})

    # 8. Deliverable A presence
    if a_path is None or not a_path.exists():
        _add_flag(flags, "DELIVERABLE_A_MISSING", "Analyst deliverable A was not written",
                  str(a_path), f"{date_str}.md")
    _detail(checks, "deliverable_a", "PASS" if a_path and a_path.exists() else "FAIL",
            _rel(a_path, root), "exists")

    # 9. Ledgers
    def load_lines(path: Path | None) -> list[dict]:
        if path is None or not path.exists():
            return []
        out = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return out

    decisions = load_lines(decision_path)
    forecasts = load_lines(forecast_path)
    decision_today = any(str(x.get("date")) == date_str for x in decisions)
    need_forecast = bool(d_path and d_path.exists()) or bool(horizon.get("daily_section8_triggered"))
    forecast_today = [
        x for x in forecasts
        if date_str in {str(x.get("date")), str(x.get("created_date")), str(x.get("updated_date"))}
    ]
    ledger_ok = decision_today and (not need_forecast or bool(forecast_today))
    if not ledger_ok:
        _add_flag(flags, "LEDGER_NOT_UPDATED",
                  "Today's decision verdict or required forecasts were not written",
                  {"date": date_str, "decision_today": decision_today,
                   "forecast_required": need_forecast, "forecast_entries_today": len(forecast_today)},
                  {"decision_today": True, "forecast_entries_today": ">=1 when D or Section 8 fired"})
    _detail(checks, "ledgers", "PASS" if ledger_ok else "FAIL",
            {"decision_today": decision_today, "forecast_required": need_forecast,
             "forecast_today": len(forecast_today)},
            {"decision_today": True})

    # 10. Grounding compiler and feed-fetch errors (v5.0)
    verify_path = Path(args.verify_report) if args.verify_report else _first_existing(root, [
        "verify_report.json", "data/state/verify_report.json",
    ])
    feed_path = Path(args.feed_report) if args.feed_report else _first_existing(root, [
        "feed_skeleton.json", "data/state/feed_skeleton.json",
    ])
    verify_data = _load_json(verify_path, {}) or {}
    feed_data = _load_json(feed_path, {}) or {}
    if verify_data and not verify_data.get("passed", True):
        _add_flag(flags, "VERIFY_COMPILER_FAILED",
                  "Grounding compiler rejected Deliverable A/D",
                  {"errors": verify_data.get("errors", [])[:8]},
                  {"passed": True})
    _detail(checks, "verify_compiler", "PASS" if not verify_data or verify_data.get("passed", True) else "FAIL",
            {"passed": verify_data.get("passed"), "errors": verify_data.get("errors", [])[:5]},
            {"passed": True})
    feed_errors = feed_data.get("feed_errors") or []
    if feed_errors:
        _add_flag(flags, "FEED_FETCH_ERRORS",
                  "Deterministic feed fetcher recorded errors or a skipped network run",
                  [{"source": e.get("source"), "status": e.get("status"),
                    "error": str(e.get("error", ""))[:120]} for e in feed_errors[:8]],
                  {"feed_errors": []})
    _detail(checks, "feed_fetch", "WARN" if feed_errors else "PASS",
            {"error_count": len(feed_errors), "sources_status": feed_data.get("sources_status", {})},
            {"error_count": 0})

    # 11. Alpha Scout screen and watchlist ledger (v5.1)
    alpha_path = Path(args.alpha_report) if args.alpha_report else _first_existing(root, [
        "alpha_screen_report.json", "data/state/alpha_screen_report.json",
    ])
    watchlist_path = Path(args.watchlist) if args.watchlist else _first_existing(root, [
        "watchlist.jsonl", "data/state/watchlist.jsonl",
    ])
    alpha_data = _load_json(alpha_path, {}) or {}
    alpha_enabled = bool((config.get("alpha_scout") or {}).get("enabled"))
    if alpha_enabled and alpha_data:
        undisclosed = []
        for cand in alpha_data.get("candidates") or []:
            flags_now = cand.get("flags") or []
            if cand.get("status") == "REJECT" or any(f == "ILLIQUID_OR_MISSING" for f in flags_now):
                undisclosed.append({"ticker": cand.get("ticker"), "reason": "REJECT/ILLIQUID"})
        if undisclosed:
            _add_flag(flags, "ALPHA_CROWDING_UNDISCLOSED",
                      "Alpha screen contains rejected or illiquid candidates; verify Section 9 disclosure",
                      undisclosed, {"disclosed_in_section9": True})
        if not watchlist_path or not watchlist_path.exists():
            _add_flag(flags, "ALPHA_WATCHLIST_MISSING",
                      "Alpha Scout enabled but watchlist.jsonl is missing",
                      str(watchlist_path), "exists")
    _detail(checks, "alpha_scout", "WARN" if any(
        f["code"] in ("ALPHA_CROWDING_UNDISCLOSED", "ALPHA_WATCHLIST_MISSING") for f in flags) else "PASS",
        {"alpha_report": _rel(alpha_path, root), "watchlist": _rel(watchlist_path, root),
         "candidates": len(alpha_data.get("candidates") or [])},
        {"enabled": alpha_enabled})

    codes = {f["code"] for f in flags}
    if codes & CRITICAL_FLAGS:
        overall = "SILENT_FAILURE_DETECTED"
    elif codes & WARNING_FLAGS:
        overall = "DEGRADED"
    else:
        overall = "HEALTHY"

    hints = [HINT_MAP[code] for code in dict.fromkeys(f["code"] for f in flags) if code in HINT_MAP]
    if not hints:
        hints.append("No silent failure detected. Spot-check that Deliverable A quotes each indicator's own latest_date.")

    return {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "date": date_str,
        "overall_status": overall,
        "silent_failure_flags": flags,
        "checks_detail": checks,
        "auditor_hints": hints,
        "config_snapshot": {
            "agent_version": (config.get("profile") or {}).get("agent_version"),
            "primary_share_min_pct": min_share,
            "world_horizon": bool(pipeline.get("world_horizon")),
            "require_humanizer_pass": bool(pipeline.get("require_humanizer_pass")),
        },
        "inputs": {
            "alpaca": _rel(alpaca_path, root),
            "ingest": _rel(ingest_path, root),
            "report": _rel(report_path, root),
            "state": _rel(state_path, root),
            "brief_a": _rel(a_path, root),
            "brief_b": _rel(b_path, root),
            "brief_c": _rel(c_path, root),
            "brief_d": _rel(d_path, root),
            "verify_report": _rel(verify_path, root),
            "feed_report": _rel(feed_path, root),
            "alpha_report": _rel(alpha_path, root),
            "watchlist": _rel(watchlist_path, root),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate run_health.json for AI auditors")
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--config", default="agent_config.yaml")
    parser.add_argument("--alpaca")
    parser.add_argument("--ingest")
    parser.add_argument("--report")
    parser.add_argument("--state")
    parser.add_argument("--brief-a")
    parser.add_argument("--brief-b")
    parser.add_argument("--brief-c")
    parser.add_argument("--brief-d")
    parser.add_argument("--decision-log")
    parser.add_argument("--forecast-log")
    parser.add_argument("--verify-report")
    parser.add_argument("--feed-report")
    parser.add_argument("--alpha-report")
    parser.add_argument("--watchlist")
    parser.add_argument("--engine", default="scripts/diff_and_state.py")
    parser.add_argument("--date")
    parser.add_argument("--out", default="results/latest/run_health.json")
    args = parser.parse_args()

    result = build_report(args)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "written": str(out),
        "overall_status": result["overall_status"],
        "flag_codes": [f["code"] for f in result["silent_failure_flags"]],
        "checks": [{"check": c["check"], "status": c["status"]} for c in result["checks_detail"]],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
