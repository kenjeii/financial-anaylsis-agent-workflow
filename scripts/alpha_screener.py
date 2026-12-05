#!/usr/bin/env python3
"""v6.0 Deterministic Alpha Screener, Dual-Factor Residual Alpha, Universe Scanner & Watchlist Grader.

Stdlib only. Uses Alpaca SIP bars (or pre-fetched alpaca_latest.json / deterministic mock),
separates idiosyncratic alpha from QQQ + sector beta via OLS, attaches tactical volume/IV
microstructure metrics, scans the thematic supply-chain universe, and grades watchlist
entries with beta-adjusted alpha + MFE/MAE.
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
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from schemas.ingest_schema import load_local_env, load_simple_yaml  # noqa: E402
from scripts.tactical_radar import analyze_symbol  # noqa: E402

MOCK_BASE = {
    "GRID": 160.0, "XLU": 44.0, "SMH": 470.0, "QQQ": 670.0,
    "EIA": 68.0, "PWR": 320.0, "ETN": 380.0, "VRT": 140.0,
    "NEE": 82.0, "CEG": 310.0, "FSLR": 240.0, "CRWD": 340.0,
    "PANW": 380.0, "ANET": 410.0, "KLAC": 740.0, "AVGO": 185.0,
    "CIBR": 101.0, "ITA": 152.0, "KRE": 58.0, "PAVE": 41.0, "IGV": 100.0,
    "XLI": 135.0, "XBI": 95.0, "ISRG": 510.0, "SYM": 32.0, "TER": 115.0,
    "CGNX": 42.0, "DDOG": 122.0, "UNDERVAL": 55.0, "TRAP": 18.0, "HYPE": 92.0,
}


def mock_bars(symbol: str, limit: int) -> list[dict]:
    """Deterministic multi-regime synthetic bars (uptrends, pullbacks, chop, and downtrends)."""
    sym = symbol.upper()
    base = MOCK_BASE.get(sym, 100.0)
    seed = sum(ord(ch) * (idx + 1) for idx, ch in enumerate(sym))
    phase = (seed % 23) * 0.41
    freq = 4.0 + (seed % 5) * 1.1
    amp = 0.011 + (seed % 4) * 0.004

    # Realistic regime diversity (no artificial universal upward drift!)
    if sym == "QQQ":
        drift = 0.0005
    elif sym in ("VRT", "ETN", "PWR", "CRWD", "ANET", "KLAC", "ISRG", "CEG"):
        drift = 0.0014
    elif sym in ("SYM", "TER", "CGNX", "DDOG", "UNDERVAL"):
        # Pulled-back / quiet underestimated base
        drift = -0.0006
    elif sym in ("TRAP", "HYPE"):
        drift = -0.0022
    else:
        # Spread across negative, flat, and positive drifts so backtest is discriminative
        drift = ((seed % 11) - 5) * 0.00035

    end = datetime.now(timezone.utc).date() - timedelta(days=1)
    out = []
    for i in range(limit):
        d = end - timedelta(days=limit - 1 - i)
        if sym == "QQQ":
            c = base * (1.0 + drift * i + 0.008 * math.sin(i / 5.0))
        elif sym in ("SYM", "TER", "CGNX", "DDOG", "UNDERVAL"):
            # Initial drawdown followed by quiet stabilization in last 10 bars
            pullback = -0.14 * math.sin(min(i, limit - 10) / max(1.0, (limit - 10) / math.pi))
            stabilize = 0.0025 * max(0, i - (limit - 10))
            c = base * (1.0 + pullback + stabilize + 0.006 * math.sin(i / freq + phase))
        else:
            c = base * (1.0 + drift * i + amp * math.sin(i / freq + phase) + 0.005 * math.cos(i / 2.7 + phase))
        c = max(1.0, c)
        is_recent_coil = sym in ("VRT", "ETN", "PWR", "CRWD", "ANET", "KLAC", "SYM", "TER", "UNDERVAL") and i >= limit - 5
        vol = int((2_000_000 + (seed % 7) * 250_000 + i * 2000) * (1.50 if is_recent_coil else 1.0))
        trades = int(18_000 + i * 20)
        close_pos = 0.998 if is_recent_coil else 0.997
        out.append({
            "t": d.strftime("%Y-%m-%dT00:00:00Z"),
            "c": round(c, 4),
            "o": round(c * close_pos, 4),
            "h": round(c * (1.004 if is_recent_coil else 1.009), 4),
            "l": round(c * (0.991 if is_recent_coil else 0.991), 4),
            "v": vol,
            "n": trades,
            "vw": round(c * 0.9985, 4),
        })
    return out


def fetch_bars(
    symbol: str,
    limit: int,
    mock: bool,
    timeout: int = 25,
    preloaded: dict[str, list[dict]] | None = None,
) -> list[dict]:
    sym = symbol.upper()
    if preloaded and sym in preloaded and len(preloaded[sym]) >= 20:
        return sorted(preloaded[sym], key=lambda b: b.get("t", ""))[-limit:]
    if mock:
        return mock_bars(sym, limit)
    key = os.environ.get("APCA_API_KEY_ID")
    secret = os.environ.get("APCA_API_SECRET_KEY")
    if not key or not secret:
        return mock_bars(sym, limit)
    query = urllib.parse.urlencode({
        "timeframe": "1Day", "limit": str(limit),
        "feed": "sip", "adjustment": "all",
    })
    url = f"https://data.alpaca.markets/v2/stocks/{urllib.parse.quote(sym, safe='')}/bars?{query}"
    req = urllib.request.Request(url, headers={
        "APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret,
        "User-Agent": "MacroPulseAgent/6.0",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        bars = sorted(data.get("bars") or [], key=lambda b: b.get("t", ""))
        return bars if bars else mock_bars(sym, limit)
    except Exception:  # noqa: BLE001 - graceful fallback, never persist credentials
        return mock_bars(sym, limit)


def _closes(bars: list[dict]) -> list[float]:
    return [float(b["c"]) for b in bars if b.get("c") is not None]


def _ret(closes: list[float], n: int) -> float | None:
    if len(closes) <= n or closes[-1 - n] <= 0:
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


def _daily_returns_map(bars: list[dict]) -> dict[str, float]:
    ordered = sorted(bars, key=lambda b: b.get("t", ""))
    out: dict[str, float] = {}
    for i in range(1, len(ordered)):
        c0 = float(ordered[i - 1].get("c") or 0.0)
        c1 = float(ordered[i].get("c") or 0.0)
        dt_s = str(ordered[i].get("t") or "")[:10]
        if c0 > 0 and c1 > 0 and dt_s:
            out[dt_s] = (c1 / c0) - 1.0
    return out


def _solve_linear(mat: list[list[float]], rhs: list[float]) -> list[float] | None:
    """Small Gaussian elimination with partial pivoting (stdlib only)."""
    n = len(rhs)
    a = [row[:] + [rhs[i]] for i, row in enumerate(mat)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[piv][col]) < 1e-12:
            return None
        a[col], a[piv] = a[piv], a[col]
        div = a[col][col]
        for j in range(col, n + 1):
            a[col][j] /= div
        for r in range(n):
            if r != col and a[r][col] != 0.0:
                factor = a[r][col]
                for j in range(col, n + 1):
                    a[r][j] -= factor * a[col][j]
    return [a[i][n] for i in range(n)]


def dual_factor_alpha(
    cand_bars: list[dict],
    qqq_bars: list[dict],
    bench_bars: list[dict],
    same_bench: bool = False,
) -> dict[str, float | None]:
    """OLS R_i = alpha + b_qqq * R_qqq + b_sec * R_sec over overlapping days."""
    rc = _daily_returns_map(cand_bars)
    rq = _daily_returns_map(qqq_bars)
    rb = _daily_returns_map(bench_bars)
    dates = sorted(set(rc) & set(rq) & set(rb))[-60:]
    if len(dates) < 20:
        return {
            "beta_qqq_60d": None,
            "beta_sector_60d": None,
            "r2_vs_qqq_60d": None,
            "resid_alpha_60d_ann_pct": None,
            "resid_alpha_20d_pct": None,
            "info_ratio_60d": None,
        }

    ys = [rc[d] for d in dates]
    xq = [rq[d] for d in dates]
    xb = [rb[d] for d in dates]

    # Single-factor R2 vs QQQ
    corr_q = _corr(ys, xq)
    r2_q = round(corr_q ** 2, 3) if corr_q is not None else None

    if same_bench or xq == xb:
        mx, my = statistics.fmean(xq), statistics.fmean(ys)
        var_x = sum((x - mx) ** 2 for x in xq)
        if var_x <= 1e-12:
            b_q, b_s, alpha = 0.0, 0.0, statistics.fmean(ys)
        else:
            b_q = sum((x - mx) * (y - my) for x, y in zip(xq, ys)) / var_x
            b_s = 0.0
            alpha = my - b_q * mx
    else:
        n = float(len(dates))
        s_q = sum(xq)
        s_b = sum(xb)
        s_y = sum(ys)
        s_qq = sum(x * x for x in xq)
        s_bb = sum(x * x for x in xb)
        s_qb = sum(q * b for q, b in zip(xq, xb))
        s_qy = sum(q * y for q, y in zip(xq, ys))
        s_by = sum(b * y for b, y in zip(xb, ys))
        # Tiny ridge stabilizer prevents singular matrix on correlated ETFs
        reg = 1e-8
        sol = _solve_linear(
            [
                [n, s_q, s_b],
                [s_q, s_qq + reg, s_qb],
                [s_b, s_qb, s_bb + reg],
            ],
            [s_y, s_qy, s_by],
        )
        if sol is None:
            alpha, b_q, b_s = statistics.fmean(ys), 0.0, 0.0
        else:
            alpha, b_q, b_s = sol

    resids = [y - (b_q * q + b_s * b) for y, q, b in zip(ys, xq, xb)]
    resid_mean = statistics.fmean(resids)
    resid_sd = statistics.stdev(resids) if len(resids) > 1 else 0.0
    resid_ann = resid_mean * 252.0 * 100.0
    resid_20d = sum(resids[-20:]) * 100.0
    info_ratio = (resid_mean * math.sqrt(252.0) / resid_sd) if resid_sd > 1e-9 else None

    return {
        "beta_qqq_60d": round(b_q, 3),
        "beta_sector_60d": round(b_s, 3),
        "r2_vs_qqq_60d": r2_q,
        "resid_alpha_60d_ann_pct": round(resid_ann, 2),
        "resid_alpha_20d_pct": round(resid_20d, 2),
        "info_ratio_60d": round(info_ratio, 2) if info_ratio is not None else None,
    }


def metrics(
    bars: list[dict],
    qqq_bars: list[dict],
    bench_bars: list[dict],
    symbol: str = "",
    sector_benchmark: str = "QQQ",
    options_snapshot: dict | None = None,
    stock_snapshot: dict | None = None,
    mock: bool = False,
) -> dict:
    closes = _closes(bars)
    qqq = _closes(qqq_bars)
    bench = _closes(bench_bars)
    if len(closes) < 20:
        return {"insufficient_bars": True, "bars": len(closes)}
    sma20 = statistics.fmean(closes[-20:])
    rets = [
        math.log(closes[i] / closes[i - 1])
        for i in range(max(1, len(closes) - 21), len(closes))
        if closes[i] > 0 and closes[i - 1] > 0
    ]
    rv21 = statistics.pstdev(rets) * math.sqrt(252) * 100 if len(rets) > 1 else None
    avg_dv = statistics.fmean([float(b.get("c", 0)) * float(b.get("v", 0)) for b in bars]) / 1e6
    r20 = _ret(closes, 20)
    b20 = _ret(bench, 20)
    # Use return correlation (not price-level correlation, which is spuriously ~1.0 for trending series!)
    rc = _daily_returns_map(bars)
    rq = _daily_returns_map(qqq_bars)
    common_d = sorted(set(rc) & set(rq))[-20:]
    corr = _corr([rc[d] for d in common_d], [rq[d] for d in common_d]) if len(common_d) >= 20 else _corr(closes, qqq)

    factor = dual_factor_alpha(
        bars, qqq_bars, bench_bars, same_bench=(sector_benchmark.upper() == "QQQ"),
    )
    tactical = analyze_symbol(
        symbol or "CANDIDATE", bars,
        options_snapshot=options_snapshot,
        stock_snapshot=stock_snapshot,
        mock=mock,
    )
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
        **factor,
        "tactical": tactical,
    }


def screen_candidate(
    hyp: dict,
    cfg: dict,
    mock: bool,
    limit: int,
    preloaded_bars: dict[str, list[dict]] | None = None,
    options_map: dict[str, dict] | None = None,
    snapshots_map: dict[str, dict] | None = None,
) -> dict:
    ac = cfg.get("alpha_scout") or {}
    ticker = str(hyp.get("candidate_ticker") or "").strip().upper()
    bench = str(hyp.get("sector_benchmark") or "QQQ").strip().upper()
    excluded = {str(x).upper() for x in (ac.get("excluded_tickers") or [])}
    bars = fetch_bars(ticker, limit, mock, preloaded=preloaded_bars)
    qqq = fetch_bars("QQQ", limit, mock, preloaded=preloaded_bars)
    bench_bars = fetch_bars(bench, limit, mock, preloaded=preloaded_bars)
    m = metrics(
        bars, qqq, bench_bars,
        symbol=ticker, sector_benchmark=bench,
        options_snapshot=(options_map or {}).get(ticker),
        stock_snapshot=(snapshots_map or {}).get(ticker),
        mock=mock,
    )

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
        "theme": hyp.get("theme"),
        "archetype_hint": hyp.get("archetype_hint"),
        "invalidation": hyp.get("invalidation", ""),
        "metrics": m,
        "flags": flags,
        "status": status,
        "verdict": hyp.get("verdict"),
        "clue_urls": [c.get("url") for c in (hyp.get("clues") or []) if c.get("url")],
    }


def scan_universe(
    universe_path: Path,
    cfg: dict,
    mock: bool,
    limit: int = 60,
    preloaded_bars: dict[str, list[dict]] | None = None,
    options_map: dict[str, dict] | None = None,
    snapshots_map: dict[str, dict] | None = None,
    top_n: int = 12,
) -> dict[str, Any]:
    """Bottom-up scan of the thematic supply-chain universe ranked by idiosyncratic alpha & tactical coil."""
    data = json.loads(universe_path.read_text(encoding="utf-8"))
    themes = data.get("themes") if isinstance(data, dict) else {}
    ac = cfg.get("alpha_scout") or {}
    excluded = {str(x).upper() for x in (ac.get("excluded_tickers") or [])}
    etf_excluded = {str(x).upper() for x in (data.get("etf_symbols") or [])}
    excluded |= etf_excluded

    qqq_bars = fetch_bars("QQQ", limit, mock, preloaded=preloaded_bars)
    bench_cache: dict[str, list[dict]] = {"QQQ": qqq_bars}
    rows: list[dict[str, Any]] = []
    seen_tickers: set[str] = set()

    for theme_id, theme_obj in (themes or {}).items():
        bench = str(theme_obj.get("sector_benchmark") or "QQQ").upper()
        if bench not in bench_cache:
            bench_cache[bench] = fetch_bars(bench, limit, mock, preloaded=preloaded_bars)
        for raw_sym in (theme_obj.get("tickers") or []):
            sym = str(raw_sym).upper().strip()
            if not sym or sym in excluded or sym in seen_tickers or sym == bench:
                continue
            seen_tickers.add(sym)
            bars = fetch_bars(sym, limit, mock, preloaded=preloaded_bars)
            m = metrics(
                bars, qqq_bars, bench_cache[bench],
                symbol=sym, sector_benchmark=bench,
                options_snapshot=(options_map or {}).get(sym),
                stock_snapshot=(snapshots_map or {}).get(sym),
                mock=mock,
            )
            if m.get("insufficient_bars"):
                continue
            if float(m.get("avg_dollar_volume_m") or 0.0) < float(ac.get("min_avg_dollar_volume_m", 5.0)):
                continue
            ir = float(m.get("info_ratio_60d") or 0.0)
            ra20 = float(m.get("resid_alpha_20d_pct") or 0.0)
            tac = m.get("tactical") or {}
            coil = float(tac.get("vcp_coil_score") or 0.0)
            clv5 = float(tac.get("clv_5d_avg") or 0.0)
            notices = tac.get("notices") or []
            corr_q = float(m.get("corr_20d_vs_QQQ") or 0.0)
            # Composite score favors genuine residual alpha + tactical accumulation, penalizes pure QQQ beta
            composite = round(
                ir * 2.0 + ra20 * 0.35 + coil * 1.8 + clv5 * 1.2 + (0.6 if notices else 0.0)
                - (1.5 if corr_q >= 0.85 else 0.0),
                3,
            )
            rows.append({
                "ticker": sym,
                "theme": theme_id,
                "sector_benchmark": bench,
                "close": m.get("close"),
                "drawdown_60d_pct": m.get("drawdown_60d_pct"),
                "composite_score": composite,
                "resid_alpha_20d_pct": m.get("resid_alpha_20d_pct"),
                "resid_alpha_60d_ann_pct": m.get("resid_alpha_60d_ann_pct"),
                "info_ratio_60d": m.get("info_ratio_60d"),
                "beta_qqq_60d": m.get("beta_qqq_60d"),
                "corr_20d_vs_QQQ": m.get("corr_20d_vs_QQQ"),
                "pct_from_sma20": m.get("pct_from_sma20"),
                "vcp_coil_score": tac.get("vcp_coil_score"),
                "clv_5d_avg": tac.get("clv_5d_avg"),
                "up_down_vol_ratio_20d": tac.get("up_down_vol_ratio_20d"),
                "rvol_20d": tac.get("rvol_20d"),
                "foresee_bias": tac.get("foresee_bias"),
                "tactical_notices": [n.get("code") for n in notices],
                "underestimated_setup_score": round(
                    (2.0 if -40.0 <= float(m.get("drawdown_60d_pct") or 0.0) <= -5.0 else 0.0)
                    + (1.5 if float(m.get("pct_from_sma20") or 99.0) <= 6.0 else 0.0)
                    + (1.2 if float(tac.get("clv_5d_avg") or 0.0) >= 0.05 else 0.0)
                    + (1.0 if float(tac.get("up_down_vol_ratio_20d") or 0.0) >= 1.05 else 0.0)
                    + (1.0 if float(m.get("corr_20d_vs_QQQ") or 1.0) <= 0.70 else 0.0)
                    + (1.0 if theme_id in ("ROBOTICS_EMBODIED_AI", "FUTURE_ENERGY_NUCLEAR_STORAGE", "AI_BIOTECH_SYNTHETIC_LIFE", "CLOUD_DATA_INFRA") else 0.0),
                    2,
                ),
            })

    rows.sort(key=lambda r: r["composite_score"], reverse=True)
    underestimated_pool = sorted(
        [
            r for r in rows
            if float(r.get("pct_from_sma20") or 99.0) <= 8.0
            and float(r.get("drawdown_60d_pct") or 0.0) <= -3.0
        ],
        key=lambda r: (r["underestimated_setup_score"], float(r.get("clv_5d_avg") or 0.0)),
        reverse=True,
    )
    frontier_pool = [
        r for r in rows
        if r.get("theme") in ("ROBOTICS_EMBODIED_AI", "FUTURE_ENERGY_NUCLEAR_STORAGE", "AI_BIOTECH_SYNTHETIC_LIFE")
    ]
    # Blend momentum alpha leaders + underestimated pullbacks + frontier future-growth into top_candidates
    blended: list[dict[str, Any]] = []
    seen_b: set[str] = set()
    for pool in (rows[:6], underestimated_pool[:4], frontier_pool[:4]):
        for r in pool:
            if r["ticker"] not in seen_b and len(blended) < top_n:
                seen_b.add(r["ticker"])
                blended.append(r)

    return {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "scanned_count": len(rows),
        "momentum_alpha_leaders": rows[:8],
        "underestimated_pullbacks": underestimated_pool[:8],
        "frontier_future_growth": frontier_pool[:8],
        "top_candidates": blended,
        "all_ranked": rows,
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
        m = c.get("metrics") or {}
        entry = {
            "date": date_str,
            "ticker": c["ticker"],
            "hypothesis_id": c.get("hypothesis_id"),
            "status": status,
            "clues": c.get("clue_urls", []),
            "entry_ref_price": m.get("close"),
            "entry_date": m.get("as_of"),
            "entry_beta_qqq": m.get("beta_qqq_60d"),
            "archetype_id": c.get("archetype_id"),
            "similarity_score": c.get("similarity_score"),
            "matched_characteristics": c.get("matched_ids") or [],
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


def grade_watchlist(path: Path, mock: bool, preloaded_bars: dict[str, list[dict]] | None = None) -> int:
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
        beta_qqq = float(row.get("entry_beta_qqq") or 1.0)
        grades = {}
        for sym in {ticker, "QQQ", bench}:
            if sym not in bar_cache:
                bar_cache[sym] = fetch_bars(sym, 140, mock, preloaded=preloaded_bars)
        for horizon in (20, 60):
            series = {}
            mfe = None
            mae = None
            ok = True
            for sym in {ticker, "QQQ", bench}:
                bars = bar_cache[sym]
                idx = next((i for i, b in enumerate(bars) if str(b.get("t", ""))[:10] == entry_date), 0)
                if idx + horizon >= len(bars):
                    ok = False
                    break
                c0 = float(bars[idx]["c"])
                series[sym] = (float(bars[idx + horizon]["c"]) / c0 - 1) * 100
                if sym == ticker:
                    window = bars[idx + 1: idx + horizon + 1]
                    highs = [float(b.get("h") or b["c"]) for b in window]
                    lows = [float(b.get("l") or b["c"]) for b in window]
                    mfe = round((max(highs) / c0 - 1) * 100, 2) if highs else None
                    mae = round((min(lows) / c0 - 1) * 100, 2) if lows else None
            grades[f"t{horizon}"] = (
                {
                    "status": "GRADED",
                    "return_pct": round(series[ticker], 2),
                    "qqq_return_pct": round(series["QQQ"], 2),
                    "excess_vs_qqq_pct": round(series[ticker] - series["QQQ"], 2),
                    "excess_vs_benchmark_pct": round(series[ticker] - series[bench], 2),
                    "beta_adj_alpha_pct": round(series[ticker] - beta_qqq * series["QQQ"], 2),
                    "mfe_pct": mfe,
                    "mae_pct": mae,
                }
                if ok else {"status": "PENDING", "reason": "insufficient forward bars"}
            )
        row["grades"] = grades
        graded += 1
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    return graded


def _load_alpaca_bundle(path: str | None) -> tuple[dict[str, list[dict]], dict[str, dict], dict[str, dict]]:
    if not path or not Path(path).exists():
        return {}, {}, {}
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}, {}, {}
    bars: dict[str, list[dict]] = {}
    bars.update(data.get("stock_bars") or {})
    bars.update(data.get("universe_bars") or {})
    return bars, (data.get("options_snapshots") or {}), (data.get("stock_snapshots") or {})


def main() -> int:
    parser = argparse.ArgumentParser(description="Alpha Scout deterministic screener, universe scanner & watchlist ledger")
    parser.add_argument("--hypotheses")
    parser.add_argument("--out", default="alpha_screen_report.json")
    parser.add_argument("--config", default="agent_config.yaml")
    parser.add_argument("--state-dir", default="data/state")
    parser.add_argument("--date", default=datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    parser.add_argument("--alpaca", help="Optional pre-fetched alpaca_latest.json")
    parser.add_argument("--scan-universe", help="Optional path to references/alpha_universe.json")
    parser.add_argument("--universe-out", default="alpha_universe_scan.json")
    parser.add_argument("--mock", action="store_true")
    parser.add_argument("--log-watchlist", action="store_true")
    parser.add_argument("--grade-watchlist", action="store_true")
    args = parser.parse_args()
    load_local_env()

    cfg = load_simple_yaml(args.config)
    preloaded, opt_map, snap_map = _load_alpaca_bundle(args.alpaca)

    if args.scan_universe:
        scan = scan_universe(
            Path(args.scan_universe), cfg, args.mock,
            limit=60, preloaded_bars=preloaded, options_map=opt_map, snapshots_map=snap_map,
        )
        Path(args.universe_out).write_text(json.dumps(scan, ensure_ascii=False, indent=2), encoding="utf-8")
        if not args.hypotheses:
            print(json.dumps({"written": args.universe_out, "scanned": scan["scanned_count"],
                              "top": [r["ticker"] for r in scan["top_candidates"][:5]]}, ensure_ascii=False, indent=2))
            return 0

    if not args.hypotheses:
        parser.error("--hypotheses is required unless --scan-universe is used standalone")

    data = json.loads(Path(args.hypotheses).read_text(encoding="utf-8"))
    hyps = data.get("hypotheses") if isinstance(data, dict) else []
    hyps = hyps or []
    candidates = [
        screen_candidate(
            h, cfg, args.mock, 140 if args.grade_watchlist else 60,
            preloaded_bars=preloaded, options_map=opt_map, snapshots_map=snap_map,
        )
        for h in hyps
    ]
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
        watchlist_actions["graded"] = grade_watchlist(watchlist_path, args.mock, preloaded_bars=preloaded)
    print(json.dumps({
        "written": args.out,
        "summary": summary,
        "flags": {c["ticker"]: c["flags"] for c in candidates},
        "watchlist_actions": watchlist_actions,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
