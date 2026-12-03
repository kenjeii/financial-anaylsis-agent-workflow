#!/usr/bin/env python3
"""Reference strategy exporter using TraceBuilder (2-asset SMA crossover parity demo)."""
from __future__ import annotations

import math
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from trace_builder import TraceBuilder  # noqa: E402


def run_example(out_dir: Path) -> Path:
    n = 120
    start = date(2026, 6, 1)
    dates = [(start + timedelta(days=i)).isoformat() for i in range(n)]
    qqq = [500.0 * (1.0 + 0.0008 * i + 0.05 * math.sin(i / 8.0)) for i in range(n)]
    sgov = [100.0 * (1.0 + 0.00012 * i) for i in range(n)]

    equity = [100_000.0]
    w_qqq = [0.6]
    w_sgov = [0.4]
    trades = []
    for i in range(1, n):
        sma = sum(qqq[max(0, i - 15): i]) / len(qqq[max(0, i - 15): i])
        target_q = 0.85 if qqq[i - 1] >= sma else 0.25
        prev_q = w_qqq[-1]
        r_q = qqq[i] / qqq[i - 1] - 1.0
        r_s = sgov[i] / sgov[i - 1] - 1.0
        eq = equity[-1] * (1.0 + prev_q * r_q + (1.0 - prev_q) * r_s)
        equity.append(eq)
        if abs(target_q - prev_q) > 0.1:
            delta = (target_q - prev_q) * eq
            trades.append((i, "QQQ", "BUY" if delta > 0 else "SELL", abs(delta), qqq[i], "SMA15 cross"))
            trades.append((i, "SGOV", "SELL" if delta > 0 else "BUY", abs(delta), sgov[i], "Cash leg"))
        w_qqq.append(target_q)
        w_sgov.append(round(1.0 - target_q, 4))

    bench = [100_000.0 * (p / qqq[0]) for p in qqq]
    tb = (
        TraceBuilder("example_sma_crossover", "SMA15 Dual-Asset Crossover", dates, subtitle="2-asset twin-chamber reference")
        .add_strategy("sma15", "SMA15 Trend", equity, is_primary=True, frozen_equity=list(equity))
        .add_strategy("qqq_bh", "QQQ Buy & Hold", bench, is_benchmark=True)
        .add_asset("QQQ", "Growth", qqq)
        .add_asset("SGOV", "Sanctuary", sgov)
        .set_weights({"QQQ": w_qqq, "SGOV": w_sgov})
        .add_regime("trend", "Trend Expansion", "expansion", [[0, 59], [90, n - 1]])
        .add_regime("pullback", "Defensive Pullback", "caution", [[60, 89]])
        .add_window("Out-of-Sample", 80, n - 1, "oos")
    )
    for t in trades:
        tb.add_trade(*t)
    return tb.write_trace_js(out_dir)


if __name__ == "__main__":
    p = run_example(Path(__file__).resolve().parents[1] / "traces")
    print(f"Wrote {p}")
