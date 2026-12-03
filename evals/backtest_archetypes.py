#!/usr/bin/env python3
"""v6.0 Walk-Forward Historical Backtest for Alpha Archetype & Tactical Signals.

Measures whether candidates matching residual-alpha + tactical-coil rules
generate positive T+20 forward beta-adjusted alpha, hit rate, and MFE/MAE
asymmetry over rolling walk-forward dates. Runs offline with mock bars or
live via Alpaca SIP bars.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts.alpha_screener import dual_factor_alpha, fetch_bars  # noqa: E402
from scripts.tactical_radar import analyze_symbol  # noqa: E402


def run_walk_forward(
    universe_path: Path,
    mock: bool = True,
    horizon: int = 20,
    lookback: int = 180,
) -> dict:
    data = json.loads(universe_path.read_text(encoding="utf-8"))
    themes = data.get("themes") or {}
    qqq_bars = fetch_bars("QQQ", lookback, mock)
    bench_cache = {"QQQ": qqq_bars}
    sampled_tickers: list[tuple[str, str]] = []
    seen = set()
    for theme_obj in themes.values():
        bench = str(theme_obj.get("sector_benchmark") or "QQQ").upper()
        for sym in (theme_obj.get("tickers") or [])[:4]:
            s = str(sym).upper()
            if s not in seen and s != bench:
                seen.add(s)
                sampled_tickers.append((s, bench))

    trades = []
    for sym, bench in sampled_tickers:
        if bench not in bench_cache:
            bench_cache[bench] = fetch_bars(bench, lookback, mock)
        bars = fetch_bars(sym, lookback, mock)
        b_bars = bench_cache[bench]
        if len(bars) < 90 or len(qqq_bars) < 90 or len(b_bars) < 90:
            continue
        # Step through walk-forward checkpoints (60D in-sample -> T+20 out-of-sample)
        for end_idx in range(65, len(bars) - horizon, 10):
            win_cand = bars[end_idx - 60: end_idx]
            win_qqq = qqq_bars[end_idx - 60: end_idx]
            win_bench = b_bars[end_idx - 60: end_idx]
            fac = dual_factor_alpha(win_cand, win_qqq, win_bench, same_bench=(bench == "QQQ"))
            tac = analyze_symbol(sym, win_cand, mock=mock)
            resid_20 = fac.get("resid_alpha_20d_pct")
            ir = fac.get("info_ratio_60d")
            coil = tac.get("vcp_coil_score") or 0.0
            clv5 = tac.get("clv_5d_avg") or 0.0
            if resid_20 is None or ir is None:
                continue
            # Signal rule: positive residual alpha + non-negative tactical accumulation/coil
            if resid_20 >= 0.5 and ir >= 0.5 and (coil >= 0.35 or clv5 >= 0.15):
                c0 = float(bars[end_idx - 1]["c"])
                c_fwd = float(bars[end_idx - 1 + horizon]["c"])
                q0 = float(qqq_bars[end_idx - 1]["c"])
                q_fwd = float(qqq_bars[end_idx - 1 + horizon]["c"])
                ret_pct = (c_fwd / c0 - 1.0) * 100.0
                qqq_pct = (q_fwd / q0 - 1.0) * 100.0
                beta = float(fac.get("beta_qqq_60d") or 1.0)
                fwd_alpha = ret_pct - beta * qqq_pct
                fwd_win = bars[end_idx: end_idx + horizon]
                mfe = (max(float(b["h"]) for b in fwd_win) / c0 - 1.0) * 100.0
                mae = (min(float(b["l"]) for b in fwd_win) / c0 - 1.0) * 100.0
                trades.append({
                    "ticker": sym,
                    "as_of": str(bars[end_idx - 1]["t"])[:10],
                    "fwd_ret_pct": round(ret_pct, 2),
                    "fwd_beta_adj_alpha_pct": round(fwd_alpha, 2),
                    "mfe_pct": round(mfe, 2),
                    "mae_pct": round(mae, 2),
                })

    alphas = [t["fwd_beta_adj_alpha_pct"] for t in trades]
    wins = [a for a in alphas if a > 0]
    losses = [a for a in alphas if a <= 0]
    hit_rate = round(len(wins) / len(alphas) * 100.0, 1) if alphas else 0.0
    avg_win = round(statistics.fmean(wins), 2) if wins else 0.0
    avg_loss = round(statistics.fmean(losses), 2) if losses else 0.0
    return {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "mock" if mock else "alpaca_sip",
        "horizon_days": horizon,
        "universe_sampled": len(sampled_tickers),
        "signals_triggered": len(trades),
        "hit_rate_pct": hit_rate,
        "mean_beta_adj_alpha_pct": round(statistics.fmean(alphas), 2) if alphas else 0.0,
        "avg_win_alpha_pct": avg_win,
        "avg_loss_alpha_pct": avg_loss,
        "mean_mfe_pct": round(statistics.fmean(t["mfe_pct"] for t in trades), 2) if trades else 0.0,
        "mean_mae_pct": round(statistics.fmean(t["mae_pct"] for t in trades), 2) if trades else 0.0,
        "sample_trades": trades[:10],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Walk-forward validation of Alpha Archetype & Tactical rules")
    parser.add_argument("--universe", default=str(REPO / "references/alpha_universe.json"))
    parser.add_argument("--out", default=str(REPO / "results/latest/alpha_backtest.json"))
    parser.add_argument("--mock", action="store_true")
    args = parser.parse_args()

    res = run_walk_forward(Path(args.universe), mock=args.mock)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
