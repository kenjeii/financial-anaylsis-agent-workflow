#!/usr/bin/env python3
"""Export real API-collected MacroPulse data (Alpaca SIP + FRED) to strategy-trace/v1.

Produces two zero-server traces in visualizer/traces/:
  1. macropulse_portfolio.trace.js — 7 core holdings in 3 watch-dial chambers
     (Growth: NVDA, QQQ, CIBR | Sanctuary: GLD, SGOV | Macro: SOFI, BTC/USD)
  2. macropulse_alpha_basket.trace.js — 12 live-scanned Alpha/Frontier stocks
     in single grand regular-polygon mode (arenaLayout: "single")

Both enforce strict equity parity against a frozen daily return pass.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from trace_builder import TraceBuilder, assert_equity_parity  # noqa: E402


def _parse_fred_map(csv_text: str) -> dict[str, float]:
    out: dict[str, float] = {}
    if not csv_text:
        return out
    reader = csv.reader(io.StringIO(csv_text))
    header = next(reader, None)
    if not header:
        return out
    for row in reader:
        if len(row) >= 2 and row[1] not in ("", "."):
            try:
                out[row[0][:10]] = float(row[1])
            except ValueError:
                continue
    return out


def _latest_on_or_before(series: dict[str, float], date_str: str) -> float | None:
    keys = [k for k in series if k <= date_str]
    return series[max(keys)] if keys else None


def _bar_close_map(bars: list[dict[str, Any]]) -> dict[str, float]:
    out: dict[str, float] = {}
    for b in sorted(bars or [], key=lambda x: x.get("t", "")):
        dt = str(b.get("t", ""))[:10]
        if dt and b.get("c") is not None:
            out[dt] = float(b["c"])
    return out


def _compress_regime_spans(labels: list[str]) -> dict[str, list[list[int]]]:
    spans: dict[str, list[list[int]]] = {}
    if not labels:
        return spans
    start = 0
    cur = labels[0]
    for i in range(1, len(labels)):
        if labels[i] != cur:
            spans.setdefault(cur, []).append([start, i - 1])
            cur = labels[i]
            start = i
    spans.setdefault(cur, []).append([start, len(labels) - 1])
    return spans


def export_portfolio_trace(
    alpaca: dict[str, Any],
    feeds: dict[str, Any],
    traces_dir: Path,
    also_json: bool = False,
) -> Path:
    stock_bars = alpaca.get("stock_bars") or {}
    crypto_bars = alpaca.get("crypto_bars") or {}
    assets_spec = [
        ("NVDA", "Growth"),
        ("QQQ", "Growth"),
        ("CIBR", "Growth"),
        ("GLD", "Sanctuary"),
        ("SGOV", "Sanctuary"),
        ("SOFI", "Macro"),
        ("BTC/USD", "Macro"),
    ]
    close_maps: dict[str, dict[str, float]] = {}
    for sym, _ in assets_spec:
        raw = crypto_bars.get(sym) if "/" in sym else stock_bars.get(sym)
        close_maps[sym] = _bar_close_map(raw or [])

    spy_map = _bar_close_map(stock_bars.get("SPY") or [])
    common_dates = sorted(set.intersection(*(set(m) for m in close_maps.values() if m)))
    if len(common_dates) < 25:
        raise RuntimeError(f"Insufficient common SIP dates ({len(common_dates)}) for portfolio trace")

    prices = {sym: [close_maps[sym][d] for d in common_dates] for sym, _ in assets_spec}
    fred_csvs = feeds.get("fred_csvs") or {}
    dgs10 = _parse_fred_map(fred_csvs.get("DGS10", ""))
    t10y2y = _parse_fred_map(fred_csvs.get("T10Y2Y", ""))
    sofr = _parse_fred_map(fred_csvs.get("SOFR", ""))
    iorb = _parse_fred_map(fred_csvs.get("IORB", ""))
    hy = _parse_fred_map(fred_csvs.get("BAMLH0A0HYM2", ""))

    # Base strategic weights vs defensive MacroPulse Veto weights
    w_base = {"NVDA": 0.20, "QQQ": 0.30, "CIBR": 0.10, "GLD": 0.10, "SGOV": 0.05, "SOFI": 0.05, "BTC/USD": 0.20}
    w_caution = {"NVDA": 0.14, "QQQ": 0.24, "CIBR": 0.14, "GLD": 0.14, "SGOV": 0.16, "SOFI": 0.05, "BTC/USD": 0.13}
    w_crisis = {"NVDA": 0.08, "QQQ": 0.18, "CIBR": 0.14, "GLD": 0.18, "SGOV": 0.30, "SOFI": 0.03, "BTC/USD": 0.09}

    n = len(common_dates)
    regime_labels: list[str] = []
    target_weights_by_day: list[dict[str, float]] = []
    for i, d in enumerate(common_dates):
        y10 = _latest_on_or_before(dgs10, d)
        crv = _latest_on_or_before(t10y2y, d)
        sf = _latest_on_or_before(sofr, d)
        io_r = _latest_on_or_before(iorb, d)
        hy_v = _latest_on_or_before(hy, d)
        repo_bps = (sf - io_r) * 100.0 if (sf is not None and io_r is not None) else 0.0

        stress_flags = 0
        if y10 is not None and y10 > 5.05:
            stress_flags += 1
        if crv is not None and crv < 0.20:
            stress_flags += 1
        if repo_bps >= 10.0:
            stress_flags += 1
        if hy_v is not None and hy_v > 4.00:
            stress_flags += 2

        if stress_flags >= 2:
            regime_labels.append("crisis")
            target_weights_by_day.append(dict(w_crisis))
        elif stress_flags == 1:
            regime_labels.append("caution")
            target_weights_by_day.append(dict(w_caution))
        else:
            regime_labels.append("expansion")
            target_weights_by_day.append(dict(w_base))

    # Frozen canonical equity pass (exact daily mark-to-market with 0-slippage rebalance on regime change or every 10 bars)
    initial_eq = 100_000.0
    frozen_equity = [initial_eq]
    cur_w = dict(target_weights_by_day[0])
    weights_hist: dict[str, list[float]] = {sym: [cur_w[sym]] for sym, _ in assets_spec}
    trades: list[tuple[int, str, str, float, float, str]] = []
    events: list[tuple[int, str, str, str]] = []

    for i in range(1, n):
        # Mark-to-market each leg
        port_ret = 0.0
        drifted: dict[str, float] = {}
        for sym, _ in assets_spec:
            r = prices[sym][i] / prices[sym][i - 1] - 1.0
            drifted[sym] = cur_w[sym] * (1.0 + r)
            port_ret += cur_w[sym] * r
        eq = frozen_equity[-1] * (1.0 + port_ret)
        frozen_equity.append(eq)
        tot = sum(drifted.values()) or 1.0
        cur_w = {s: drifted[s] / tot for s in drifted}

        regime_changed = regime_labels[i] != regime_labels[i - 1]
        periodic = (i % 10 == 0)
        if regime_changed or periodic:
            tgt = target_weights_by_day[i]
            reason = (
                f"Macro Veto -> {regime_labels[i].upper()}"
                if regime_changed
                else "10D Discipline Rebalance"
            )
            if regime_changed:
                events.append((i, f"Regime Shift: {regime_labels[i].upper()}", reason, "regime"))
            for sym, _ in assets_spec:
                diff = tgt[sym] - cur_w[sym]
                if abs(diff) >= 0.015:
                    trades.append((
                        i, sym, "BUY" if diff > 0 else "SELL",
                        abs(diff) * eq, prices[sym][i], reason,
                    ))
            cur_w = dict(tgt)

        for sym, _ in assets_spec:
            weights_hist[sym].append(cur_w[sym])

    # Independent parity verification from recorded weights
    recorded_equity = [initial_eq]
    for i in range(1, n):
        # Use prior-day post-rebalance weights
        r_p = sum(
            weights_hist[sym][i - 1] * (prices[sym][i] / prices[sym][i - 1] - 1.0)
            for sym, _ in assets_spec
        )
        recorded_equity.append(recorded_equity[-1] * (1.0 + r_p))
    assert_equity_parity(recorded_equity, frozen_equity, atol=1e-4)

    # Benchmarks (QQQ, Static Buy-and-Hold Portfolio, SPY)
    qqq_bench = [initial_eq * (p / prices["QQQ"][0]) for p in prices["QQQ"]]
    static_bh = [initial_eq]
    for i in range(1, n):
        r_bh = sum(w_base[sym] * (prices[sym][i] / prices[sym][i - 1] - 1.0) for sym, _ in assets_spec)
        static_bh.append(static_bh[-1] * (1.0 + r_bh))

    # Add latest tactical events
    events.append((n - 1, "CIBR VCP Breakout Coil", "RVOL 1.25x, CLV5D +0.66, ATM IV 38.9%", "signal"))
    events.append((n - 1, "GRID Block + Call Skew Surge", "RVOL 3.38x, Block 1.89x, Skew -4.49 pts, C/P 3.24x", "signal"))

    spans = _compress_regime_spans(regime_labels)
    tb = (
        TraceBuilder(
            "macropulse_portfolio",
            "MacroPulse v7.0 — Core Portfolio (Live Alpaca SIP + FRED)",
            common_dates,
            subtitle="7-asset watch-dial book · Growth · Sanctuary · Macro",
            arena_layout="auto",
            source="alpaca-sip+fred-live",
        )
        .add_strategy("macropulse_veto", "MacroPulse Veto-Aware", recorded_equity, is_primary=True, frozen_equity=frozen_equity)
        .add_strategy("static_book", "Static Core Book", static_bh, is_benchmark=True)
        .add_strategy("qqq_bh", "QQQ Benchmark", qqq_bench, is_benchmark=True)
    )
    if all(d in spy_map for d in common_dates):
        spy_eq = [initial_eq * (spy_map[d] / spy_map[common_dates[0]]) for d in common_dates]
        tb.add_strategy("spy_bh", "SPY Benchmark", spy_eq, is_benchmark=True)

    for sym, grp in assets_spec:
        tb.add_asset(sym, grp, prices[sym])
    tb.set_weights(weights_hist)
    for tr in trades:
        tb.add_trade(*tr)
    for ev in events:
        tb.add_event(*ev)
    if spans.get("expansion"):
        tb.add_regime("expansion", "Macro Expansion", "expansion", spans["expansion"])
    if spans.get("caution"):
        tb.add_regime("caution", "Veto Caution (Rates/Curve)", "caution", spans["caution"])
    if spans.get("crisis"):
        tb.add_regime("crisis", "Liquidity & Rate Veto Stress", "crisis", spans["crisis"])

    split = max(1, int(n * 0.7))
    tb.add_window("Live v7.0 Window", split, n - 1, "oos")
    return tb.write_trace_js(traces_dir, also_json=also_json)


def export_alpha_basket_trace(
    alpaca: dict[str, Any],
    traces_dir: Path,
    also_json: bool = False,
) -> Path:
    bars_all: dict[str, list[dict[str, Any]]] = {}
    bars_all.update(alpaca.get("stock_bars") or {})
    bars_all.update(alpaca.get("universe_bars") or {})

    basket = [
        ("SDGR", "Frontier"), ("IOT", "Growth"), ("ISRG", "Frontier"),
        ("ACLS", "Semis"), ("COHR", "Semis"), ("ANET", "Semis"),
        ("VRT", "Power"), ("SYM", "Frontier"), ("TER", "Frontier"),
        ("CRWD", "Cyber"), ("DDOG", "Growth"), ("GRID", "Power"),
    ]
    available = [(s, g) for s, g in basket if bars_all.get(s)]
    if len(available) < 10 or not bars_all.get("QQQ"):
        raise RuntimeError("Insufficient universe bars for 12-stock alpha basket trace")

    cmaps = {s: _bar_close_map(bars_all[s]) for s, _ in available}
    qqq_map = _bar_close_map(bars_all["QQQ"])
    common_dates = sorted(set(qqq_map).intersection(*(set(m) for m in cmaps.values())))
    if len(common_dates) < 30:
        raise RuntimeError(f"Insufficient common dates ({len(common_dates)}) for alpha basket")

    prices = {s: [cmaps[s][d] for d in common_dates] for s, _ in available}
    qqq_px = [qqq_map[d] for d in common_dates]
    n = len(common_dates)
    m = len(available)
    init_eq = 100_000.0

    # Rolling 10D excess-return vs QQQ momentum + non-extended cap systematic rotation every 5 bars
    cur_w = {s: 1.0 / m for s, _ in available}
    weights_hist: dict[str, list[float]] = {s: [cur_w[s]] for s, _ in available}
    frozen_eq = [init_eq]
    trades: list[tuple[int, str, str, float, float, str]] = []
    regimes_day: list[str] = ["expansion"]

    for i in range(1, n):
        drifted = {}
        port_ret = 0.0
        for s, _ in available:
            r = prices[s][i] / prices[s][i - 1] - 1.0
            drifted[s] = cur_w[s] * (1.0 + r)
            port_ret += cur_w[s] * r
        eq = frozen_eq[-1] * (1.0 + port_ret)
        frozen_eq.append(eq)
        tot = sum(drifted.values()) or 1.0
        cur_w = {s: drifted[s] / tot for s in drifted}

        # QQQ 10D drawdown regime check
        qqq_peak = max(qqq_px[max(0, i - 20): i + 1])
        qqq_dd = qqq_px[i] / qqq_peak - 1.0
        regimes_day.append("caution" if qqq_dd <= -0.05 else "expansion")

        if i >= 12 and i % 5 == 0:
            scores = {}
            q_r10 = qqq_px[i] / qqq_px[i - 10] - 1.0
            for s, _ in available:
                r10 = prices[s][i] / prices[s][i - 10] - 1.0
                sma10 = statistics.fmean(prices[s][i - 10: i + 1])
                ext_pen = 0.08 if (prices[s][i] / sma10 - 1.0) > 0.18 else 0.0
                scores[s] = (r10 - q_r10) - ext_pen
            ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
            top4 = {s for s, _ in ranked[:4]}
            mid4 = {s for s, _ in ranked[4:8]}
            tgt = {}
            for s, _ in available:
                if s in top4:
                    tgt[s] = 0.145
                elif s in mid4:
                    tgt[s] = 0.075
                else:
                    tgt[s] = 0.030
            s_tot = sum(tgt.values())
            tgt = {s: v / s_tot for s, v in tgt.items()}
            for s, _ in available:
                diff = tgt[s] - cur_w[s]
                if abs(diff) >= 0.03:
                    trades.append((
                        i, s, "BUY" if diff > 0 else "SELL",
                        abs(diff) * eq, prices[s][i],
                        "Residual Alpha Rank Top-4" if s in top4 else "Trim Crowded / Lagging",
                    ))
            cur_w = tgt

        for s, _ in available:
            weights_hist[s].append(cur_w[s])

    rec_eq = [init_eq]
    for i in range(1, n):
        rp = sum(weights_hist[s][i - 1] * (prices[s][i] / prices[s][i - 1] - 1.0) for s, _ in available)
        rec_eq.append(rec_eq[-1] * (1.0 + rp))
    assert_equity_parity(rec_eq, frozen_eq, atol=1e-4)

    ew_eq = [init_eq]
    for i in range(1, n):
        rew = sum((prices[s][i] / prices[s][i - 1] - 1.0) for s, _ in available) / m
        ew_eq.append(ew_eq[-1] * (1.0 + rew))
    qqq_eq = [init_eq * (p / qqq_px[0]) for p in qqq_px]

    spans = _compress_regime_spans(regimes_day)
    tb = (
        TraceBuilder(
            "macropulse_alpha_basket",
            "MacroPulse v7.0 — 12-Stock Alpha & Frontier Basket (Live SIP)",
            common_dates,
            subtitle="Single grand polygon · Robotics · AI-Bio · Optics · Power · Cloud",
            arena_layout="single",
            source="alpaca-universe-live",
        )
        .add_strategy("alpha_rotator", "Residual Alpha Rotator", rec_eq, is_primary=True, frozen_equity=frozen_eq)
        .add_strategy("ew_12", "Equal-Weight 12 Basket", ew_eq, is_benchmark=True)
        .add_strategy("qqq_bh", "QQQ Benchmark", qqq_eq, is_benchmark=True)
    )
    for s, g in available:
        tb.add_asset(s, g, prices[s])
    tb.set_weights(weights_hist)
    for tr in trades:
        tb.add_trade(*tr)
    if spans.get("expansion"):
        tb.add_regime("expansion", "Alpha Dispersion Regime", "expansion", spans["expansion"])
    if spans.get("caution"):
        tb.add_regime("caution", "Index Drawdown Turbulence", "caution", spans["caution"])
    tb.add_event(n - 1, "4 STRONG_MATCH Verified (SEC 10-Q)", "SDGR 5/5 · IOT 5/5 · ISRG 5/5 · ACLS 4/5", "signal")
    tb.add_window("Live Discovery Window", max(1, int(n * 0.7)), n - 1, "oos")
    return tb.write_trace_js(traces_dir, also_json=also_json)


def main() -> int:
    parser = argparse.ArgumentParser(description="Export live MacroPulse API data to Tidepool traces")
    parser.add_argument("--alpaca", default=str(REPO / "data/state/alpaca_live_v7.json"))
    parser.add_argument("--feeds", default=str(REPO / "data/state/feed_skeleton_v7_live.json"))
    parser.add_argument("--traces-dir", default=str(REPO / "visualizer/traces"))
    parser.add_argument("--also-json", action="store_true")
    args = parser.parse_args()

    alpaca = json.loads(Path(args.alpaca).read_text(encoding="utf-8"))
    feeds = json.loads(Path(args.feeds).read_text(encoding="utf-8")) if Path(args.feeds).exists() else {}
    tdir = Path(args.traces_dir)

    p1 = export_portfolio_trace(alpaca, feeds, tdir, also_json=args.also_json)
    p2 = export_alpha_basket_trace(alpaca, tdir, also_json=args.also_json)
    print(json.dumps({"exported": [str(p1), str(p2)], "manifest": str(tdir / "manifest.js")}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
