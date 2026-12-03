#!/usr/bin/env python3
"""
Standalone Alpaca Market Data API (Free/Basic Tier) fetcher for portfolio-macro-intel v3.2.
Zero external dependencies (Python 3.13 stdlib only).

Key design guarantees:
- Uses `feed=sip` with `end = now_utc - 20 minutes` so Free/Basic tier legally receives
  full-market consolidated SIP historical daily bars instead of distorted 5%-volume IEX bars.
- Uses `adjustment=all` (splits + dividends) so ETFs like SGOV/HYG/QQQ produce accurate returns,
  correlations, and 21-day realized volatility.
- Maps IQQ -> QQQ (US-listed Nasdaq-100 proxy) and pulls macro/sector proxy ETFs (UUP, HYG, IEF,
  SMH, IGV, CPER, XLU, GRID) + BTC/USD crypto bars + targeted structured news.
- Gracefully degrades on TLS/network errors and writes structured status into the output JSON
  so `diff_and_state.py` can run offline without crashing.
"""

from __future__ import annotations

import argparse
import json
import os
import ssl
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from schemas.ingest_schema import load_local_env  # noqa: E402

DATA_BASE_URL = "https://data.alpaca.markets"

STOCK_SYMBOLS = [
    # Holdings (QQQ proxies non-US-listed IQQ)
    "SGOV", "GLD", "QQQ", "NVDA", "CIBR", "SOFI",
    # Real-time macro & structural proxies
    "UUP",   # Real-time USD proxy (replaces 1-week lagged FRED DTWEXBGS)
    "HYG",   # High-yield bond ETF (pair with IEF for real-time credit proxy)
    "IEF",   # 7-10Y Treasury ETF
    "SMH",   # Semiconductors (pair with IGV for IQQ internal split)
    "IGV",   # Software ETF
    "CPER",  # Copper ETF (pair with GLD for real-time Copper/Gold ratio)
    "XLU",   # Utilities (AI power demand proxy)
    "GRID",  # Smart Grid & Electric Infrastructure ETF
    # v3.1 cross-validation proxies (same batched request, zero extra API calls)
    "TLT",   # Long-duration Treasury ETF (free MOVE proxy)
    "KRE",   # Regional banks (SOFI credit vs bank beta)
    "FXY",   # Yen ETF (live carry-unwind detector)
    "RSP",   # Equal-weight S&P (breadth)
    "SPY",   # Cap-weight S&P (breadth denominator)
    "IWM",   # Small caps (breadth)
    "LQD",   # Investment-grade credit ETF
    "IBIT",  # US spot Bitcoin ETF (US-session vs offshore flow)
    "TSM",   # TSMC ADR (AI physical supply chain)
]

CRYPTO_SYMBOLS = ["BTC/USD"]

NEWS_SYMBOLS = [
    "NVDA", "SOFI", "PANW", "CRWD", "FTNT", "AVGO", "QQQ", "GLD", "BTCUSD"
]


def _build_headers(api_key: str, api_secret: str) -> dict[str, str]:
    return {
        "APCA-API-KEY-ID": api_key,
        "APCA-API-SECRET-KEY": api_secret,
        "Accept": "application/json",
        "User-Agent": "portfolio-macro-intel/3.2.0",
    }


def _http_get_json(
    url: str, headers: dict[str, str], timeout: int = 20
) -> dict[str, Any]:
    req = urllib.request.Request(url, headers=headers, method="GET")
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_stock_bars(
    symbols: list[str],
    start_iso: str,
    end_iso: str,
    headers: dict[str, str],
) -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    bars_by_sym: dict[str, list[dict[str, Any]]] = {s: [] for s in symbols}
    errors: list[str] = []

    # Batch in chunks of 50 symbols so URL length stays well below limits.
    for i in range(0, len(symbols), 50):
        chunk = symbols[i: i + 50]
        page_token: str | None = None
        while True:
            params: dict[str, Any] = {
                "symbols": ",".join(chunk),
                "timeframe": "1Day",
                "start": start_iso,
                "end": end_iso,
                "limit": 10000,
                "adjustment": "all",
                "feed": "sip",
                "sort": "asc",
            }
            if page_token:
                params["page_token"] = page_token
            url = f"{DATA_BASE_URL}/v2/stocks/bars?{urllib.parse.urlencode(params)}"
            try:
                payload = _http_get_json(url, headers)
            except Exception as exc:
                errors.append(f"stocks_bars_error: {exc}")
                break

            for sym, rows in (payload.get("bars") or {}).items():
                bars_by_sym.setdefault(sym, []).extend(rows)

            page_token = payload.get("next_page_token")
            if not page_token:
                break

    return bars_by_sym, errors


def fetch_stock_snapshots(
    symbols: list[str],
    headers: dict[str, str],
) -> tuple[dict[str, Any], list[str]]:
    snaps: dict[str, Any] = {}
    errors: list[str] = []
    for i in range(0, len(symbols), 50):
        chunk = symbols[i: i + 50]
        params = {"symbols": ",".join(chunk), "feed": "sip"}
        url = f"{DATA_BASE_URL}/v2/stocks/snapshots?{urllib.parse.urlencode(params)}"
        try:
            payload = _http_get_json(url, headers)
            if isinstance(payload, dict):
                snaps.update(payload)
        except Exception as exc:  # noqa: BLE001 - optional tactical enrichment
            errors.append(f"snapshots_warning: {exc}")
    return snaps, errors


def fetch_options_snapshots(
    symbols: list[str],
    headers: dict[str, str],
    limit: int = 80,
) -> tuple[dict[str, Any], list[str]]:
    out: dict[str, Any] = {}
    notes: list[str] = []
    for sym in symbols:
        if "/" in sym:
            continue
        params = {"feed": "indicative", "limit": limit}
        url = f"{DATA_BASE_URL}/v1beta1/options/snapshots/{urllib.parse.quote(sym, safe='')}?{urllib.parse.urlencode(params)}"
        try:
            payload = _http_get_json(url, headers, timeout=15)
            if isinstance(payload, dict) and payload.get("snapshots"):
                out[sym] = payload
        except Exception as exc:  # noqa: BLE001 - options entitlement varies by tier
            notes.append(f"options_{sym}_fallback: {type(exc).__name__}")
    return out, notes


def _load_universe_symbols(path: Path | None) -> list[str]:
    if not path or not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        themes = data.get("themes") if isinstance(data, dict) else {}
        seen: set[str] = set()
        out: list[str] = []
        for theme in (themes or {}).values():
            for sym in (theme.get("tickers") or []):
                s = str(sym).upper().strip()
                if s and s not in seen:
                    seen.add(s)
                    out.append(s)
        return out
    except Exception:  # noqa: BLE001
        return []


def fetch_crypto_bars(
    symbols: list[str],
    start_iso: str,
    end_iso: str,
    headers: dict[str, str],
) -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    bars_by_sym: dict[str, list[dict[str, Any]]] = {s: [] for s in symbols}
    errors: list[str] = []
    page_token: str | None = None

    while True:
        params: dict[str, Any] = {
            "symbols": ",".join(symbols),
            "timeframe": "1Day",
            "start": start_iso,
            "end": end_iso,
            "limit": 1000,
            "sort": "asc",
        }
        if page_token:
            params["page_token"] = page_token
        url = f"{DATA_BASE_URL}/v1beta3/crypto/us/bars?{urllib.parse.urlencode(params)}"
        try:
            payload = _http_get_json(url, headers)
        except Exception as exc:
            errors.append(f"crypto_bars_error: {exc}")
            break

        for sym, rows in (payload.get("bars") or {}).items():
            bars_by_sym.setdefault(sym, []).extend(rows)

        page_token = payload.get("next_page_token")
        if not page_token:
            break

    return bars_by_sym, errors


def fetch_news(
    symbols: list[str],
    start_iso: str,
    end_iso: str,
    headers: dict[str, str],
    limit: int = 40,
) -> tuple[list[dict[str, Any]], list[str]]:
    params = {
        "symbols": ",".join(symbols),
        "start": start_iso,
        "end": end_iso,
        "limit": limit,
        "sort": "desc",
        "include_content": "false",
        "exclude_contentless": "true",
    }
    url = f"{DATA_BASE_URL}/v1beta1/news?{urllib.parse.urlencode(params)}"
    try:
        payload = _http_get_json(url, headers)
        articles = []
        for item in payload.get("news", []):
            articles.append({
                "id": item.get("id"),
                "headline": item.get("headline", ""),
                "summary": item.get("summary", ""),
                "source": item.get("source", ""),
                "symbols": item.get("symbols", []),
                "created_at": item.get("created_at", ""),
                "url": item.get("url", ""),
            })
        return articles, []
    except Exception as exc:
        return [], [f"news_error: {exc}"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch Alpaca SIP historical bars & news")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(".workbuddy-ai/state/alpaca_latest.json"),
        help="Output JSON path (or merge into latest_ingest.json via --merge-ingest)",
    )
    parser.add_argument(
        "--merge-ingest",
        type=Path,
        default=None,
        help="Optional path to latest_ingest.json to inject alpaca_data directly",
    )
    parser.add_argument("--lookback-days", type=int, default=120)
    parser.add_argument("--news-days", type=int, default=4)
    parser.add_argument("--with-snapshots", action="store_true", help="Fetch SIP stock snapshots for bid/ask & latest quotes")
    parser.add_argument("--with-options", action="store_true", help="Fetch indicative options snapshots for IV/skew radar")
    parser.add_argument("--include-universe", action="store_true", help="Fetch batched bars for alpha_universe.json")
    parser.add_argument("--universe-file", type=Path, default=Path(__file__).resolve().parents[1] / "references" / "alpha_universe.json")
    args = parser.parse_args()
    load_local_env()

    api_key = os.environ.get("APCA_API_KEY_ID", "").strip()
    api_secret = os.environ.get("APCA_API_SECRET_KEY", "").strip()
    now_utc = datetime.now(timezone.utc)
    # 20-minute safety lag avoids 42210000 recent-SIP error on Free/Basic tier
    end_utc = now_utc - timedelta(minutes=20)
    start_bars_utc = now_utc - timedelta(days=args.lookback_days)
    start_news_utc = now_utc - timedelta(days=args.news_days)

    end_iso = end_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    start_bars_iso = start_bars_utc.strftime("%Y-%m-%dT00:00:00Z")
    start_news_iso = start_news_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

    if not api_key or not api_secret:
        result: dict[str, Any] = {
            "fetched_utc": now_utc.isoformat(),
            "status": "SKIPPED_NO_CREDENTIALS",
            "errors": ["APCA_API_KEY_ID or APCA_API_SECRET_KEY not set in environment"],
            "stock_bars": {},
            "universe_bars": {},
            "stock_snapshots": {},
            "options_snapshots": {},
            "crypto_bars": {},
            "news": [],
        }
    else:
        headers = _build_headers(api_key, api_secret)
        stock_bars, err_s = fetch_stock_bars(STOCK_SYMBOLS, start_bars_iso, end_iso, headers)
        crypto_bars, err_c = fetch_crypto_bars(CRYPTO_SYMBOLS, start_bars_iso, end_iso, headers)
        news, err_n = fetch_news(NEWS_SYMBOLS, start_news_iso, end_iso, headers)
        universe_bars: dict[str, list[dict[str, Any]]] = {}
        if args.include_universe:
            extra_syms = [s for s in _load_universe_symbols(args.universe_file) if s not in stock_bars]
            if extra_syms:
                universe_bars, _ = fetch_stock_bars(extra_syms, start_bars_iso, end_iso, headers)
        stock_snaps: dict[str, Any] = {}
        if args.with_snapshots:
            stock_snaps, _ = fetch_stock_snapshots(STOCK_SYMBOLS, headers)
        opt_snaps: dict[str, Any] = {}
        opt_notes: list[str] = []
        if args.with_options:
            opt_targets = ["QQQ", "NVDA", "CIBR", "SOFI", "GLD", "IBIT", "TSM", "SMH", "GRID"]
            opt_snaps, opt_notes = fetch_options_snapshots(opt_targets, headers)
        all_errors = err_s + err_c + err_n
        has_bars = any(stock_bars.values()) or any(crypto_bars.values())
        status = "OK" if not all_errors else ("PARTIAL" if has_bars else "ERROR")
        result = {
            "fetched_utc": now_utc.isoformat(),
            "end_window_utc": end_iso,
            "feed": "sip (20m delayed free tier)",
            "adjustment": "all",
            "status": status,
            "errors": all_errors,
            "options_notes": opt_notes,
            "stock_bars": stock_bars,
            "universe_bars": universe_bars,
            "stock_snapshots": stock_snaps,
            "options_snapshots": opt_snaps,
            "crypto_bars": crypto_bars,
            "news": news,
        }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.merge_ingest is not None:
        ingest = {}
        if args.merge_ingest.exists():
            ingest = json.loads(args.merge_ingest.read_text(encoding="utf-8"))
        ingest["alpaca_data"] = result
        args.merge_ingest.parent.mkdir(parents=True, exist_ok=True)
        args.merge_ingest.write_text(json.dumps(ingest, indent=2, ensure_ascii=False), encoding="utf-8")

    summary = {
        "status": result["status"],
        "stock_symbols_fetched": sum(1 for v in result["stock_bars"].values() if v),
        "crypto_symbols_fetched": sum(1 for v in result["crypto_bars"].values() if v),
        "news_count": len(result["news"]),
        "errors": result["errors"],
        "out": str(args.out),
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
