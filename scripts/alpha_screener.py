#!/usr/bin/env python3
"""v5.1 deterministic price/beta/crowding gate for Alpha Scout candidates.

Stdlib only. Uses Alpaca Free SIP bars when credentials are present, otherwise
a deterministic mock. Also maintains the graded watchlist ledger.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from schemas.ingest_schema import load_simple_yaml  # noqa: E402

MOCK_BASE = {
    "GRID": 160.0, "XLU": 44.0, "SMH": 470.0, "QQQ": 670.0,
    "EIA": 68.0, "PWR": 320.0, "ETN": 380.0, "VRT": 140.0,
    "NEE": 82.0, "CEG": 310.0, "FSLR": 240.0,
}


def mock_bars(symbol: str, limit: int) -> list[dict]:
    base = MOCK_BASE.get(symbol, 100.0)
    phase = (sum(ord(ch) for ch in symbol) % 17) * 0.37
    end = datetime.now(timezone.utc).date() - timedelta(days=1)
    out = []
    for i in range(limit):
        d = end - timedelta(days=limit - 1 - i)
        c = base * (1.0 + 0.001 * i + 0.006 * math.sin(i / 5.0 + phase))
        out.append({
            "t": d.strftime("%Y-%m-%dT00:00:00Z"),
            "c": round(c, 4), "o": round(c * 0.997, 4),
            "h": round(c * 1.006, 4), "l": round(c * 0.994, 4),
            "v": 2_000_000 + i * 1000, "vw": round(c, 4),
        })
    return out


def fetch_bars(symbol: str, limit: int, mock: bool, timeout: int = 25) -> list[dict]:
    if mock:
        return mock_bars(symbol, limit)
    key = os.environ.get("APCA_API_KEY_ID")
    secret = os.environ.get("APCA_API_SECRET_KEY")
    if not key or not secret:
        return mock_bars(symbol, limit)
    query = urllib.parse.urlencode({
        "timeframe": "day", "limit": str(limit),
        "feed": "sip", "adjustment": "all",
    })
    url = f"https://data.alpaca.markets/v2/stocks/{urllib.parse.quote(symbol, safe='')}/bars?{query}"
    req = urllib.request.Request(url, headers={
        "APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret,
        "User-Agent": "MacroPulseAgent/5.1",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return sorted(data.get("bars") or [], key=lambda b: b.get("t", ""))
    except Exception:  # noqa: BLE001 - graceful fallback, never persist credentials
        return mock_bars(symbol, limit)


def _closes(bars: list[dict]) -> list[float]:
    return [float(b["c"]) for b in bars if b.get("c") is not None]


def _ret(closes: list[float], n: int) -> float | None:
    if len(closes) <= n:
        return None
    return (closes[-1] / closes[-1 - n] - 1.0) * 100.0


def _corr(a: list[float], b: list[float]) -> float | None:
    n = min(len(a), len(b))
    if n < 20:
        return None
    x, y = a[-n:], b[-n:]
    mx, my = statistics.fmean(x), statistics.fmean(y)
    num = sum((i - mx) * (j - my) for i, j in zip(x, y))
    den = math.sqrt(sum((i - mx) ** 2 for i in x) * sum((j - my) ** 2 for j in y))
    return num / den if den else None


def metrics(bars: list[dict], qqq_bars: list[dict], bench_bars: list[dict]) -> dict:
    closes = _closes(bars)
    qqq = _closes(qqq_bars)
    bench = _closes(bench_bars)
    if len(closes) < 20:
        return {"insufficient_bars": True, "bars": len(closes)}
    sma20 = statistics.fmean(closes[-20:])
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(max(1, len(closes) - 21), len(closes))]
    rv21 = statistics.pstdev(rets) * math.sqrt(252) * 100 if len(rets) > 1 else None
    avg_dv = statistics.fmean([float(b.get("c", 0)) * float(b.get("v", 0)) for b in bars]) / 1e6
    r20 = _ret(closes, 20)
    b20 = _ret(bench, 20)
    corr = _corr(closes, qqq)
    return {
        "bars": len(closes),
        "close": round(closes[-1], 4),
        "as_of": bars[-1].get("t", "")[:10],
        "ret_5d_pct": round(_ret(closes, 5), 2) if _ret(closes, 5) is not None else None,
        "ret_20d_pct": round(r20, 2) if r20 is not None else None,
        "drawdown_60d_pct": round((closes[-1] / max(closes) - 1) * 100, 2),
        "sma_20": round(sma20, 4),
        "pct_from_sma20": round((closes[-1] / sma20 - 1) * 100, 2),
        "rv_21d_ann_pct": round(rv21, 2) if rv21 is not None else None,
        "corr_20d_vs_QQQ": round(corr, 3) if corr is not None else None,
        "rel_strength_20d_vs_benchmark": round(r20 - b20, 2) if r20 is not None and b20 is not None else None,
        "avg_dollar_volume_m": round(avg_dv, 2),
    }


def screen_candidate(hyp: dict, cfg: dict, mock: bool, limit: int) -> dict:
    ac = cfg.get("alpha_scout") or {}
    ticker = str(hyp.get("candidate_ticker") or "").strip().upper()
    bench = str(hyp.get("sector_benchmark") or "QQQ").strip().upper()
    excluded = {str(x).upper() for x in (ac.get("excluded_tickers") or [])}
    bars = fetch_bars(ticker, limit, mock)
    qqq = fetch_bars("QQQ", limit, mock)
    bench_bars = fetch_bars(bench, limit, mock)
    m = metrics(bars, qqq, bench_bars)

    forced = hyp.get("mock_metrics") if isinstance(hyp.get("mock_metrics"), dict) else {}
    if forced:
        m.update(forced)
        m["metrics_source"] = "hypothesis_override"
    else:
        m["metrics_source"] = "alpaca" if not mock else "mock"

    flags = []
    if ticker in excluded or not ticker:
        flags.append("EXCLUDED_CORE_HOLDING")
    if m.get("insufficient_bars") or int(m.get("bars") or 0) < int(ac.get("min_bars", 40)):
        flags.append("ILLIQUID_OR_MISSING")
    elif float(m.get("avg_dollar_volume_m") or 0) < float(ac.get("min_avg_dollar_volume_m", 5.0)):
        flags.append("ILLIQUID_OR_MISSING")

    r20 = float(m.get("ret_20d_pct") or 0)
    from_sma = float(m.get("pct_from_sma20") or 0)
    if r20 >= float(ac.get("extended_ret_20d_pct", 35.0)) or from_sma >= float(ac.get("extended_pct_from_sma20", 20.0)):
        flags.append("ALREADY_EXTENDED")
    corr = m.get("corr_20d_vs_QQQ")
    if corr is not None and float(corr) >= float(ac.get("max_qqq_corr_warning", 0.85)):
        flags.append("DISGUISED_QQQ_BETA")
    if forced.get("force_flags"):
        flags.extend([f for f in forced["force_flags"] if f not in flags])

    flags = list(dict.fromkeys(flags))
    if "ILLIQUID_OR_MISSING" in flags or "EXCLUDED_CORE_HOLDING" in flags:
        status = "REJECT"
    elif flags:
        status = "WARN"
    else:
        status = "PASS"
    return {
        "hypothesis_id": hyp.get("hypothesis_id"),
        "ticker": ticker,
        "sector_benchmark": bench,
        "metrics": m,
        "flags": flags,
        "status": status,
        "verdict": hyp.get("verdict"),
        "clue_urls": [c.get("url") for c in (hyp.get("clues") or []) if c.get("url")],
    }


def watchlist_upsert(path: Path, rows: list[dict], candidates: list[dict], date_str: str) -> int:
    existing = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    existing.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    by_key = {(str(r.get("ticker")), str(r.get("hypothesis_id"))): r for r in existing}
    written = 0
    for c in candidates:
        verdict = str(c.get("verdict") or "").upper()
        status = verdict if verdict in ("WATCH_HIGH", "WATCH_RADAR", "REJECT") else (
            "REJECTED" if c["status"] == "REJECT" else "WATCH_RADAR"
        )
        if status == "REJECT":
            status = "REJECTED"
        key = (c["ticker"], str(c.get("hypothesis_id")))
        entry = {
            "date": date_str,
            "ticker": c["ticker"],
            "hypothesis_id": c.get("hypothesis_id"),
            "status": status,
            "clues": c.get("clue_urls", []),
            "entry_ref_price": c.get("metrics", {}).get("close"),
            "entry_date": c.get("metrics", {}).get("as_of"),
            "invalidation": c.get("invalidation", ""),
            "crowding_flags": c.get("flags", []),
            "sector_benchmark": c.get("sector_benchmark"),
            "grades": by_key.get(key, {}).get("grades", {}),
        }
        by_key[key] = entry
        written += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(v, ensure_ascii=False) for v in by_key.values()) + "\n", encoding="utf-8")
    return written


def grade_watchlist(path: Path, mock: bool) -> int:
    if not path.exists():
        return 0
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    bar_cache: dict[str, list[dict]] = {}
    graded = 0
    for row in rows:
        if not str(row.get("status", "")).startswith("WATCH"):
            continue
        ticker = str(row.get("ticker", ""))
        bench = str(row.get("sector_benchmark") or "QQQ")
        entry_date = str(row.get("entry_date") or "")
        grades = {}
        for sym in {ticker, "QQQ", bench}:
            if sym not in bar_cache:
                bar_cache[sym] = fetch_bars(sym, 140, mock)
        for horizon in (20, 60):
            series = {}
            ok = True
            for sym in {ticker, "QQQ", bench}:
                bars = bar_cache[sym]
                idx = next((i for i, b in enumerate(bars) if str(b.get("t", ""))[:10] == entry_date), 0)
                if idx + horizon >= len(bars):
                    ok = False
                    break
                series[sym] = (float(bars[idx + horizon]["c"]) / float(bars[idx]["c"]) - 1) * 100
            grades[f"t{horizon}"] = (
                {
                    "status": "GRADED",
                    "return_pct": round(series[ticker], 2),
                    "qqq_return_pct": round(series["QQQ"], 2),
                    "excess_vs_qqq_pct": round(series[ticker] - series["QQQ"], 2),
                    "excess_vs_benchmark_pct": round(series[ticker] - series[bench], 2),
                }
                if ok else {"status": "PENDING", "reason": "insufficient forward bars"}
            )
        row["grades"] = grades
        graded += 1
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    return graded


def main() -> int:
    parser = argparse.ArgumentParser(description="Alpha Scout deterministic screener and watchlist ledger")
    parser.add_argument("--hypotheses", required=True)
    parser.add_argument("--out", default="alpha_screen_report.json")
    parser.add_argument("--config", default="agent_config.yaml")
    parser.add_argument("--state-dir", default="data/state")
    parser.add_argument("--date", default=datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    parser.add_argument("--mock", action="store_true")
    parser.add_argument("--log-watchlist", action="store_true")
    parser.add_argument("--grade-watchlist", action="store_true")
    args = parser.parse_args()

    cfg = load_simple_yaml(args.config)
    data = json.loads(Path(args.hypotheses).read_text(encoding="utf-8"))
    hyps = data.get("hypotheses") if isinstance(data, dict) else []
    hyps = hyps or []
    candidates = [screen_candidate(h, cfg, args.mock, 140 if args.grade_watchlist else 60) for h in hyps]
    summary = {
        "screened": len(candidates),
        "pass": sum(1 for c in candidates if c["status"] == "PASS"),
        "warn": sum(1 for c in candidates if c["status"] == "WARN"),
        "reject": sum(1 for c in candidates if c["status"] == "REJECT"),
    }
    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "date": args.date or data.get("date"),
        "mode": "mock" if args.mock else "alpaca-or-mock-fallback",
        "config": {
            "min_clues": (cfg.get("alpha_scout") or {}).get("min_clues"),
            "extended_ret_20d_pct": (cfg.get("alpha_scout") or {}).get("extended_ret_20d_pct"),
            "max_qqq_corr_warning": (cfg.get("alpha_scout") or {}).get("max_qqq_corr_warning"),
        },
        "candidates": candidates,
        "summary": summary,
    }
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    watchlist_actions = {}
    watchlist_path = Path(args.state_dir) / "watchlist.jsonl"
    if args.log_watchlist:
        watchlist_actions["upserted"] = watchlist_upsert(
            watchlist_path, [], candidates, str(report["date"])
        )
    if args.grade_watchlist:
        watchlist_actions["graded"] = grade_watchlist(watchlist_path, args.mock)
    print(json.dumps({
        "written": args.out,
        "summary": summary,
        "flags": {c["ticker"]: c["flags"] for c in candidates},
        "watchlist_actions": watchlist_actions,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
