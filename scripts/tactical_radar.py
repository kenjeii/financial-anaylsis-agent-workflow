#!/usr/bin/env python3
"""v6.0 Tactical Microstructure, Volume & IV Early-Warning Radar (stdlib only).

Detects short-term volume spikes, institutional block-size footprints (v/n),
volatility compression coils (VCP / BB squeeze), Close Location Value (CLV)
stealth accumulation/distribution, gap-and-fade traps, and options IV/skew/gamma
anomalies to surface early warnings ahead of major price moves.
"""
from __future__ import annotations

import math
import statistics
from typing import Any


def _safe_div(num: float, den: float, default: float | None = None) -> float | None:
    return (num / den) if den not in (0, 0.0, None) else default


def _clv(bar: dict[str, Any]) -> float:
    """Close Location Value in [-1, +1]; +1 = closed at high, -1 = closed at low."""
    h = float(bar.get("h") or bar.get("c") or 0.0)
    l = float(bar.get("l") or bar.get("c") or 0.0)
    c = float(bar.get("c") or 0.0)
    span = h - l
    if span <= 0:
        return 0.0
    return max(-1.0, min(1.0, ((c - l) - (h - c)) / span))


def summarize_options_snapshot(
    raw_snapshots: dict[str, Any] | None,
    rv_21d_ann_pct: float | None,
    spot_price: float | None,
    mock: bool = False,
    symbol: str = "",
) -> dict[str, Any]:
    """Extract ATM IV, IV-RV spread, 25D Put/Call skew, and near-DTE call pressure."""
    if raw_snapshots and isinstance(raw_snapshots.get("snapshots"), dict) and raw_snapshots["snapshots"]:
        snaps = raw_snapshots["snapshots"]
        atm_ivs: list[float] = []
        put_25d_ivs: list[float] = []
        call_25d_ivs: list[float] = []
        call_oi_proxy = 0.0
        put_oi_proxy = 0.0
        for contract_sym, item in snaps.items():
            if not isinstance(item, dict):
                continue
            iv_raw = item.get("impliedVolatility")
            if iv_raw is None:
                continue
            iv_pct = float(iv_raw) * 100.0 if float(iv_raw) <= 5.0 else float(iv_raw)
            greeks = item.get("greeks") or {}
            delta = greeks.get("delta")
            quote = item.get("latestQuote") or {}
            size_proxy = float(quote.get("bs") or 0.0) + float(quote.get("as") or 0.0)
            is_put = "P" in str(contract_sym)[-9:-8] or (delta is not None and float(delta) < 0)
            if is_put:
                put_oi_proxy += max(1.0, size_proxy)
            else:
                call_oi_proxy += max(1.0, size_proxy)
            if delta is not None:
                ad = abs(float(delta))
                if 0.40 <= ad <= 0.60:
                    atm_ivs.append(iv_pct)
                elif 0.18 <= ad <= 0.32:
                    if is_put:
                        put_25d_ivs.append(iv_pct)
                    else:
                        call_25d_ivs.append(iv_pct)
        atm_iv = round(statistics.fmean(atm_ivs), 2) if atm_ivs else None
        put_iv = statistics.fmean(put_25d_ivs) if put_25d_ivs else None
        call_iv = statistics.fmean(call_25d_ivs) if call_25d_ivs else None
        skew = round(put_iv - call_iv, 2) if (put_iv is not None and call_iv is not None) else None
        cp_ratio = round(call_oi_proxy / put_oi_proxy, 2) if put_oi_proxy > 0 else None
        iv_rv = round(atm_iv - rv_21d_ann_pct, 2) if (atm_iv is not None and rv_21d_ann_pct is not None) else None
        iv_ratio = round(atm_iv / rv_21d_ann_pct, 2) if (atm_iv is not None and rv_21d_ann_pct) else None
        return {
            "options_source": "alpaca_options",
            "contracts_sampled": len(snaps),
            "atm_iv_pct": atm_iv,
            "iv_minus_rv21_pts": iv_rv,
            "iv_rv_ratio": iv_ratio,
            "put_call_iv_skew_pts": skew,
            "call_put_activity_ratio": cp_ratio,
        }

    if mock and rv_21d_ann_pct is not None:
        seed = sum(ord(c) for c in symbol.upper())
        # Deterministic mock IV profile so offline tests exercise IV/skew alerts too.
        spread = round(4.0 + (seed % 16) * 0.9, 2)
        atm_iv = round(rv_21d_ann_pct + spread, 2)
        skew = round(-3.5 + (seed % 9) * 1.1, 2)
        cp_ratio = round(0.85 + (seed % 7) * 0.25, 2)
        return {
            "options_source": "mock",
            "contracts_sampled": 24,
            "atm_iv_pct": atm_iv,
            "iv_minus_rv21_pts": spread,
            "iv_rv_ratio": round(atm_iv / rv_21d_ann_pct, 2) if rv_21d_ann_pct > 0 else None,
            "put_call_iv_skew_pts": skew,
            "call_put_activity_ratio": cp_ratio,
        }

    return {
        "options_source": "unavailable_rv_proxy",
        "contracts_sampled": 0,
        "atm_iv_pct": None,
        "iv_minus_rv21_pts": None,
        "iv_rv_ratio": None,
        "put_call_iv_skew_pts": None,
        "call_put_activity_ratio": None,
    }


def analyze_symbol(
    symbol: str,
    bars: list[dict[str, Any]],
    options_snapshot: dict[str, Any] | None = None,
    stock_snapshot: dict[str, Any] | None = None,
    mock: bool = False,
) -> dict[str, Any]:
    """Compute volume, trade-size, VCP squeeze, CLV accumulation, and IV alerts."""
    ordered = sorted(bars, key=lambda b: b.get("t", ""))
    if len(ordered) < 21:
        return {
            "symbol": symbol,
            "insufficient_bars": True,
            "bars": len(ordered),
            "notices": [],
            "foresee_bias": "NEUTRAL",
        }

    is_crypto = "/" in symbol
    closes = [float(b.get("c") or 0.0) for b in ordered]
    vols = [float(b.get("v") or 0.0) for b in ordered]
    trades = [float(b.get("n") or 0.0) for b in ordered]

    # 1. Volume & Institutional Block-Size Footprint
    rvol_20d = None
    dv_zscore_20d = None
    up_down_vol_ratio_20d = None
    trade_size_ratio_20d = None

    if not is_crypto:
        prev20_v = vols[-21:-1]
        avg_v = statistics.fmean(prev20_v) if prev20_v else 0.0
        if avg_v > 0:
            rvol_20d = round(vols[-1] / avg_v, 2)
        dvs = [float(b.get("c") or 0.0) * float(b.get("v") or 0.0) for b in ordered[-21:]]
        if len(dvs) >= 21:
            dv_prev = dvs[:-1]
            sd = statistics.pstdev(dv_prev)
            if sd > 0:
                dv_zscore_20d = round((dvs[-1] - statistics.fmean(dv_prev)) / sd, 2)

        up_v = sum(
            vols[i] for i in range(len(ordered) - 20, len(ordered))
            if i > 0 and closes[i] > closes[i - 1]
        )
        dn_v = sum(
            vols[i] for i in range(len(ordered) - 20, len(ordered))
            if i > 0 and closes[i] < closes[i - 1]
        )
        if dn_v > 0:
            up_down_vol_ratio_20d = round(up_v / dn_v, 2)

        # Average shares per trade (v / n) detects institutional block activity
        if trades[-1] > 0 and all(t > 0 for t in trades[-21:-1]):
            ts_prev = [vols[i] / trades[i] for i in range(len(ordered) - 21, len(ordered) - 1)]
            ts_now = vols[-1] / trades[-1]
            mean_ts = statistics.fmean(ts_prev)
            if mean_ts > 0:
                trade_size_ratio_20d = round(ts_now / mean_ts, 2)

    # 2. Volatility Compression / Bollinger Squeeze / VCP Coil
    lrets = [
        math.log(closes[i] / closes[i - 1])
        for i in range(1, len(closes))
        if closes[i] > 0 and closes[i - 1] > 0
    ]
    ann = math.sqrt(365.0 if is_crypto else 252.0)
    rv_5 = round(statistics.stdev(lrets[-5:]) * ann * 100.0, 2) if len(lrets) >= 5 else None
    rv_21 = round(statistics.stdev(lrets[-21:]) * ann * 100.0, 2) if len(lrets) >= 21 else None
    rv5_over_rv21 = round(rv_5 / rv_21, 3) if (rv_5 is not None and rv_21 not in (None, 0.0)) else None

    bb_widths: list[float] = []
    for idx in range(19, len(closes)):
        win = closes[idx - 19: idx + 1]
        m = statistics.fmean(win)
        if m > 0:
            bb_widths.append((4.0 * statistics.pstdev(win) / m) * 100.0)
    bb_width_pct = round(bb_widths[-1], 2) if bb_widths else None
    bb_rank = None
    if len(bb_widths) >= 10:
        cur_w = bb_widths[-1]
        window_w = bb_widths[-60:]
        bb_rank = round(sum(1 for w in window_w if w <= cur_w) / len(window_w) * 100.0, 1)

    # VCP coil score in [0, 1]: combines short-term RV compression + BB width squeeze
    coil_components: list[float] = []
    if rv5_over_rv21 is not None:
        coil_components.append(max(0.0, min(1.0, (1.0 - rv5_over_rv21) / 0.45)))
    if bb_rank is not None:
        coil_components.append(max(0.0, min(1.0, (50.0 - bb_rank) / 40.0)))
    vcp_coil_score = round(statistics.fmean(coil_components), 2) if coil_components else 0.0

    # 3. CLV Stealth Accumulation / Distribution & Overnight Gap Forensics
    clv_today = round(_clv(ordered[-1]), 3)
    clv_5d_avg = round(statistics.fmean(_clv(b) for b in ordered[-5:]), 3)
    prev_c = closes[-2]
    open_today = float(ordered[-1].get("o") or closes[-1])
    overnight_gap_pct = round((open_today / prev_c - 1.0) * 100.0, 2) if prev_c > 0 else 0.0
    intraday_ft_pct = round((closes[-1] / open_today - 1.0) * 100.0, 2) if open_today > 0 else 0.0
    ret_1d_pct = round((closes[-1] / prev_c - 1.0) * 100.0, 2) if prev_c > 0 else 0.0
    high_60 = max(closes[-60:])
    dist_from_60d_high_pct = round((closes[-1] / high_60 - 1.0) * 100.0, 2) if high_60 > 0 else 0.0

    # Bid-ask spread from live SIP snapshot if present
    bid_ask_bps = None
    if stock_snapshot and isinstance(stock_snapshot.get("latestQuote"), dict):
        q = stock_snapshot["latestQuote"]
        bp, ap = float(q.get("bp") or 0.0), float(q.get("ap") or 0.0)
        if bp > 0 and ap > 0 and ap >= bp:
            mid = (bp + ap) / 2.0
            bid_ask_bps = round((ap - bp) / mid * 10000.0, 1)

    # 4. Options IV / Skew
    opt = summarize_options_snapshot(
        options_snapshot, rv_21, closes[-1], mock=mock, symbol=symbol,
    )

    # 5. Synthesize Actionable Early-Warning Notices
    notices: list[dict[str, Any]] = []
    if vcp_coil_score >= 0.50 and clv_5d_avg >= 0.20 and (up_down_vol_ratio_20d or 1.0) >= 1.15 and dist_from_60d_high_pct >= -10.0:
        notices.append({
            "code": "BREAKOUT_COIL_WITH_ACCUMULATION",
            "bias": "BULLISH",
            "detail": (
                f"VCP coil={vcp_coil_score:.2f} (RV5/RV21={rv5_over_rv21}, BB rank={bb_rank}%), "
                f"CLV5D={clv_5d_avg:+.2f}, Up/DnVol={up_down_vol_ratio_20d}"
            ),
        })
    if not is_crypto and rvol_20d is not None and rvol_20d >= 1.50 and abs(ret_1d_pct) < 1.8 and clv_today >= 0.45:
        notices.append({
            "code": "STEALTH_ACCUMULATION",
            "bias": "BULLISH",
            "detail": f"Flat price ({ret_1d_pct:+.2f}%) on {rvol_20d:.2f}x RVOL closing near highs (CLV={clv_today:+.2f})",
        })
    if not is_crypto and trade_size_ratio_20d is not None and trade_size_ratio_20d >= 1.55 and (rvol_20d or 0.0) >= 1.30:
        notices.append({
            "code": "BLOCK_FOOTPRINT_SURGE",
            "bias": "BULLISH" if clv_today >= 0 else "BEARISH",
            "detail": f"Avg trade size {trade_size_ratio_20d:.2f}x 20D mean on {rvol_20d:.2f}x volume (institutional blocks)",
        })
    if not is_crypto and rvol_20d is not None and rvol_20d >= 1.65 and clv_today <= -0.35 and (
        dist_from_60d_high_pct >= -6.0 or overnight_gap_pct >= 1.2
    ):
        notices.append({
            "code": "DISTRIBUTION_CHURN_WARNING",
            "bias": "BEARISH",
            "detail": f"Heavy volume ({rvol_20d:.2f}x RVOL) failing near highs (CLV={clv_today:+.2f}, gap={overnight_gap_pct:+.2f}%)",
        })
    iv_spread = opt.get("iv_minus_rv21_pts")
    iv_ratio = opt.get("iv_rv_ratio")
    if (iv_spread is not None and iv_spread >= 12.0) or (iv_ratio is not None and iv_ratio >= 1.35):
        notices.append({
            "code": "IV_EVENT_PRICING_SPIKE",
            "bias": "VOLATILITY",
            "detail": f"ATM IV {opt.get('atm_iv_pct')}% vs RV21 {rv_21}% (spread {iv_spread:+.1f} pts)",
        })
    skew = opt.get("put_call_iv_skew_pts")
    cp_act = opt.get("call_put_activity_ratio")
    if (skew is not None and skew <= -2.5) or (cp_act is not None and cp_act >= 2.0):
        notices.append({
            "code": "CALL_SKEW_GAMMA_PRESSURE",
            "bias": "BULLISH",
            "detail": f"Call-heavy skew ({skew} pts) / Call-Put activity {cp_act}x",
        })

    bullish = sum(1 for n in notices if n["bias"] == "BULLISH")
    bearish = sum(1 for n in notices if n["bias"] == "BEARISH")
    vol_n = sum(1 for n in notices if n["bias"] == "VOLATILITY")
    if bullish > bearish:
        foresee_bias = "BULLISH_BREAKOUT_WATCH"
    elif bearish > bullish:
        foresee_bias = "BEARISH_DISTRIBUTION_RISK"
    elif vol_n > 0:
        foresee_bias = "VOLATILITY_EXPANSION_IMMINENT"
    else:
        foresee_bias = "NEUTRAL"

    return {
        "symbol": symbol,
        "as_of": str(ordered[-1].get("t", ""))[:10],
        "close": round(closes[-1], 4),
        "ret_1d_pct": ret_1d_pct,
        "rvol_20d": rvol_20d,
        "dv_zscore_20d": dv_zscore_20d,
        "trade_size_ratio_20d": trade_size_ratio_20d,
        "up_down_vol_ratio_20d": up_down_vol_ratio_20d,
        "clv": clv_today,
        "clv_5d_avg": clv_5d_avg,
        "rv_5d_ann_pct": rv_5,
        "rv_21d_ann_pct": rv_21,
        "rv5_over_rv21": rv5_over_rv21,
        "bb_width_pct": bb_width_pct,
        "bb_width_pct_rank_60d": bb_rank,
        "vcp_coil_score": vcp_coil_score,
        "overnight_gap_pct": overnight_gap_pct,
        "intraday_follow_through_pct": intraday_ft_pct,
        "dist_from_60d_high_pct": dist_from_60d_high_pct,
        "bid_ask_bps": bid_ask_bps,
        **opt,
        "notices": notices,
        "foresee_bias": foresee_bias,
    }


def compute_portfolio_tactical_radar(
    alpaca_data: dict[str, Any] | None,
    watch_symbols: list[str] | None = None,
    mock: bool = False,
) -> dict[str, Any]:
    """Run tactical microstructure/volume/IV radar across portfolio & proxy symbols."""
    if not alpaca_data:
        return {"available": False, "symbols": {}, "early_warnings": []}
    bars_map: dict[str, list[dict[str, Any]]] = {}
    bars_map.update(alpaca_data.get("stock_bars") or {})
    bars_map.update(alpaca_data.get("crypto_bars") or {})
    opt_map = alpaca_data.get("options_snapshots") or {}
    snap_map = alpaca_data.get("stock_snapshots") or {}

    targets = watch_symbols or ["QQQ", "NVDA", "CIBR", "SOFI", "GLD", "IBIT", "TSM", "SMH", "GRID", "BTC/USD"]
    per_symbol: dict[str, Any] = {}
    early_warnings: list[dict[str, Any]] = []
    for sym in targets:
        if sym not in bars_map or not bars_map[sym]:
            continue
        res = analyze_symbol(
            sym,
            bars_map[sym],
            options_snapshot=opt_map.get(sym),
            stock_snapshot=snap_map.get(sym),
            mock=mock,
        )
        per_symbol[sym] = res
        for n in res.get("notices") or []:
            early_warnings.append({
                "symbol": sym,
                "code": n["code"],
                "bias": n["bias"],
                "detail": n["detail"],
                "foresee_bias": res["foresee_bias"],
            })

    return {
        "available": True,
        "symbols": per_symbol,
        "early_warnings": early_warnings,
    }
