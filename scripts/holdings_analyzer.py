#!/usr/bin/env python3
"""v7.0 Holdings Price Movement Causal Attribution & Market Structure Engine (stdlib only).

Answers *why* each portfolio holding moved over 5D/20D by decomposing returns into:
  - Broad Market Factor (SPY)
  - Rates / Duration Factor (TLT)
  - Dollar Factor (UUP)
  - Sector Rotation Residual (SMH/IGV/KRE/CPER)
  - Idiosyncratic / Company-Specific Alpha (residual)

Also computes Wyckoff-style trend stage, 20D Anchored VWAP, ATR-scaled support/resistance
asymmetry, and 60D portfolio tail risk (Historical VaR 95% & CVaR).
"""
from __future__ import annotations

import math
import statistics
from typing import Any

HOLDING_SECTOR_MAP: dict[str, str | None] = {
    "NVDA": "SMH",
    "CIBR": "IGV",
    "SOFI": "KRE",
    "QQQ": "SPY",
    "TSM": "SMH",
    "GLD": None,
    "SGOV": None,
    "IBIT": None,
    "BTC/USD": None,
}


def _bar_date(bar: dict[str, Any]) -> str:
    return str(bar.get("t", ""))[:10]


def _returns_map(bars: list[dict[str, Any]]) -> dict[str, float]:
    ordered = sorted(bars, key=lambda b: b.get("t", ""))
    out: dict[str, float] = {}
    for i in range(1, len(ordered)):
        c0 = float(ordered[i - 1].get("c") or 0.0)
        c1 = float(ordered[i].get("c") or 0.0)
        dt = _bar_date(ordered[i])
        if c0 > 0 and c1 > 0 and dt:
            out[dt] = (c1 / c0) - 1.0
    return out


def _solve_linear(mat: list[list[float]], rhs: list[float]) -> list[float] | None:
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


def _ols_multi(y: list[float], xs: list[list[float]]) -> list[float] | None:
    """Fit y = b0 + b1*x1 + ... + bk*xk with tiny ridge regularization."""
    n = len(y)
    k = len(xs)
    if n < max(15, k + 4):
        return None
    # Design matrix rows: [1.0, x1[i], ..., xk[i]]
    p = k + 1
    xtx = [[0.0] * p for _ in range(p)]
    xty = [0.0] * p
    for i in range(n):
        row = [1.0] + [xs[j][i] for j in range(k)]
        yi = y[i]
        for a in range(p):
            xty[a] += row[a] * yi
            for b in range(p):
                xtx[a][b] += row[a] * row[b]
    for d in range(1, p):
        xtx[d][d] += 1e-6
    return _solve_linear(xtx, xty)


def _compute_structure(bars: list[dict[str, Any]], tactical: dict[str, Any] | None = None) -> dict[str, Any]:
    ordered = sorted(bars, key=lambda b: b.get("t", ""))
    if len(ordered) < 20:
        return {"insufficient_bars": True}
    closes = [float(b.get("c") or 0.0) for b in ordered]
    highs = [float(b.get("h") or b.get("c") or 0.0) for b in ordered]
    lows = [float(b.get("l") or b.get("c") or 0.0) for b in ordered]
    vols = [float(b.get("v") or 0.0) for b in ordered]

    close = closes[-1]
    sma20 = statistics.fmean(closes[-20:])
    sma50 = statistics.fmean(closes[-50:]) if len(closes) >= 50 else sma20
    sma20_prev = statistics.fmean(closes[-25:-5]) if len(closes) >= 25 else sma20
    sma20_slope_pct = ((sma20 / sma20_prev) - 1.0) * 100.0 if sma20_prev > 0 else 0.0

    # 20D Volume-Weighted Average Price (institutional cost basis anchor)
    v20 = vols[-20:]
    sum_v20 = sum(v20)
    if sum_v20 > 0:
        vwap20 = sum(
            float(ordered[i].get("vw") or ordered[i].get("c") or 0.0) * vols[i]
            for i in range(len(ordered) - 20, len(ordered))
        ) / sum_v20
    else:
        vwap20 = sma20
    pct_from_vwap20 = ((close / vwap20) - 1.0) * 100.0 if vwap20 > 0 else 0.0

    # 14D Average True Range
    trs: list[float] = []
    for i in range(max(1, len(ordered) - 14), len(ordered)):
        h, l, pc = highs[i], lows[i], closes[i - 1]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    atr14 = statistics.fmean(trs) if trs else 0.0
    atr14_pct = (atr14 / close * 100.0) if close > 0 else 0.0

    sup20 = min(lows[-20:])
    res20 = max(highs[-20:])
    dist_sup_atr = ((close - sup20) / atr14) if atr14 > 0 else 0.0
    dist_res_atr = ((res20 - close) / atr14) if atr14 > 0 else 0.0

    clv5 = float((tactical or {}).get("clv_5d_avg") or 0.0)
    if close >= sma20 and sma20 >= sma50 and sma20_slope_pct >= 0.3:
        stage = "MARKUP"
    elif close < sma20 and sma20_slope_pct <= -0.3 and clv5 < 0:
        stage = "MARKDOWN"
    elif close >= sma20 and clv5 <= -0.15:
        stage = "DISTRIBUTION_RISK"
    elif close < sma20 and clv5 >= 0.15:
        stage = "ACCUMULATION_BASE"
    else:
        stage = "CONSOLIDATION"

    return {
        "trend_stage": stage,
        "close": round(close, 2),
        "sma20": round(sma20, 2),
        "sma50": round(sma50, 2),
        "sma20_slope_5d_pct": round(sma20_slope_pct, 2),
        "vwap_20d": round(vwap20, 2),
        "pct_from_vwap_20d": round(pct_from_vwap20, 2),
        "atr_14_pct": round(atr14_pct, 2),
        "support_20d": round(sup20, 2),
        "resistance_20d": round(res20, 2),
        "dist_to_support_atr": round(dist_sup_atr, 2),
        "dist_to_resistance_atr": round(dist_res_atr, 2),
    }


def _factor_attribution_for_holding(
    sym: str,
    rets_by_sym: dict[str, dict[str, float]],
    sector_sym: str | None,
) -> dict[str, Any]:
    """Decompose 5D and 20D holding returns into Market, Rates, USD, Sector, and Idiosyncratic."""
    r_i = rets_by_sym.get(sym) or {}
    r_mkt = rets_by_sym.get("SPY") or rets_by_sym.get("QQQ") or {}
    r_tlt = rets_by_sym.get("TLT") or {}
    r_uup = rets_by_sym.get("UUP") or {}
    r_sec = rets_by_sym.get(sector_sym) if sector_sym else {}

    factor_specs: list[tuple[str, dict[str, float]]] = []
    if sym != "SPY" and r_mkt:
        factor_specs.append(("market_spy", r_mkt))
    if sym != "TLT" and r_tlt:
        factor_specs.append(("rates_tlt", r_tlt))
    if sym != "UUP" and r_uup:
        factor_specs.append(("usd_uup", r_uup))
    if sector_sym and sector_sym not in (sym, "SPY") and r_sec:
        factor_specs.append((f"sector_{sector_sym.lower()}", r_sec))

    if not r_i or not factor_specs:
        return {"available": False, "reason": "missing_factor_series"}

    common = sorted(set(r_i).intersection(*(set(m) for _, m in factor_specs)))[-60:]
    if len(common) < 18:
        return {"available": False, "reason": "insufficient_overlap", "obs": len(common)}

    ys = [r_i[d] for d in common]
    xs = [[m[d] for d in common] for _, m in factor_specs]
    betas = _ols_multi(ys, xs)
    if betas is None:
        return {"available": False, "reason": "ols_singular"}

    # Variance explained (R2)
    y_mean = statistics.fmean(ys)
    ss_tot = sum((v - y_mean) ** 2 for v in ys)
    preds = [betas[0] + sum(betas[j + 1] * xs[j][i] for j in range(len(factor_specs))) for i in range(len(common))]
    ss_res = sum((ys[i] - preds[i]) ** 2 for i in range(len(common)))
    r2 = round(max(0.0, 1.0 - ss_res / ss_tot), 3) if ss_tot > 1e-12 else 0.0

    def _window_decomp(win: int) -> dict[str, Any]:
        sub_y = ys[-win:]
        actual_pct = round(sum(sub_y) * 100.0, 2)
        contribs: dict[str, float] = {}
        explained = 0.0
        for j, (fname, _) in enumerate(factor_specs):
            c_pct = round(betas[j + 1] * sum(xs[j][-win:]) * 100.0, 2)
            contribs[fname] = c_pct
            explained += c_pct
        idio = round(actual_pct - explained, 2)
        contribs["idiosyncratic"] = idio
        dominant = max(contribs.items(), key=lambda kv: abs(kv[1]))[0]
        return {
            "actual_cum_ret_pct": actual_pct,
            "contributions_pct": contribs,
            "dominant_driver": dominant,
        }

    return {
        "available": True,
        "window_obs": len(common),
        "r2_explained": r2,
        "betas": {
            factor_specs[j][0]: round(betas[j + 1], 3)
            for j in range(len(factor_specs))
        },
        "decomp_5d": _window_decomp(5),
        "decomp_20d": _window_decomp(min(20, len(common))),
    }


def compute_portfolio_tail_risk(
    rets_by_sym: dict[str, dict[str, float]],
    weights: dict[str, float],
) -> dict[str, Any]:
    """Compute 60D portfolio beta + Historical 95% VaR & CVaR (Expected Shortfall)."""
    holdings = [s for s in weights if s in rets_by_sym and weights[s] > 0]
    if len(holdings) < 2:
        return {"available": False}
    common = sorted(set.intersection(*(set(rets_by_sym[s]) for s in holdings)))[-60:]
    if len(common) < 20:
        return {"available": False}
    tw = sum(weights[s] for s in holdings)
    w = {s: weights[s] / tw for s in holdings}
    port_rets = [sum(w[s] * rets_by_sym[s][d] for s in holdings) for d in common]
    sorted_r = sorted(port_rets)
    idx_5 = max(0, int(math.floor(0.05 * len(sorted_r))) - 1)
    var_95 = sorted_r[idx_5]
    tail = sorted_r[: idx_5 + 1]
    cvar_95 = statistics.fmean(tail) if tail else var_95

    # 60D QQQ beta (smoother than 20D)
    beta_60 = None
    if "QQQ" in rets_by_sym and all(d in rets_by_sym["QQQ"] for d in common):
        q = [rets_by_sym["QQQ"][d] for d in common]
        mq, mp = statistics.fmean(q), statistics.fmean(port_rets)
        vq = sum((x - mq) ** 2 for x in q)
        if vq > 1e-12:
            beta_60 = round(sum((x - mq) * (y - mp) for x, y in zip(q, port_rets)) / vq, 3)

    return {
        "available": True,
        "window_obs": len(common),
        "daily_var_95_pct": round(var_95 * 100.0, 2),
        "daily_cvar_95_pct": round(cvar_95 * 100.0, 2),
        "worst_day_60d_pct": round(sorted_r[0] * 100.0, 2),
        "effective_beta_qqq_60d": beta_60,
    }


def compute_holdings_analysis(
    alpaca_data: dict[str, Any] | None,
    weights: dict[str, float] | None = None,
    tactical_radar: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Full causal price movement decomposition + market structure for core holdings."""
    if not alpaca_data:
        return {"available": False, "holdings": {}, "portfolio_tail_risk": {"available": False}}

    bars_by_sym: dict[str, list[dict[str, Any]]] = {}
    for bucket in ("stock_bars", "crypto_bars"):
        for sym, rows in (alpaca_data.get(bucket) or {}).items():
            if rows:
                bars_by_sym[sym] = sorted(rows, key=lambda b: b.get("t", ""))

    rets_by_sym = {s: _returns_map(b) for s, b in bars_by_sym.items()}
    tac_syms = (tactical_radar or {}).get("symbols") or {}

    targets = ["QQQ", "NVDA", "CIBR", "SOFI", "GLD", "SGOV", "BTC/USD", "TSM", "IBIT"]
    out_holdings: dict[str, Any] = {}
    highlights: list[str] = []

    for sym in targets:
        if sym not in bars_by_sym:
            continue
        tac = tac_syms.get(sym) or {}
        struct = _compute_structure(bars_by_sym[sym], tac)
        attr = _factor_attribution_for_holding(sym, rets_by_sym, HOLDING_SECTOR_MAP.get(sym))
        notices = tac.get("notices") or []

        driver_5d = (attr.get("decomp_5d") or {}).get("dominant_driver") if attr.get("available") else None
        idio_5d = ((attr.get("decomp_5d") or {}).get("contributions_pct") or {}).get("idiosyncratic") if attr.get("available") else None
        actual_5d = (attr.get("decomp_5d") or {}).get("actual_cum_ret_pct") if attr.get("available") else None

        if sym in ("NVDA", "CIBR", "SOFI", "GLD", "BTC/USD") and attr.get("available") and idio_5d is not None and abs(idio_5d) >= 2.0:
            highlights.append(
                f"{sym} 5D {actual_5d:+.2f}% driven primarily by {driver_5d} "
                f"(idiosyncratic {idio_5d:+.2f}%, R2={attr.get('r2_explained')}, stage={struct.get('trend_stage')})"
            )

        out_holdings[sym] = {
            "structure": struct,
            "attribution": attr,
            "tactical_bias": tac.get("foresee_bias", "NEUTRAL"),
            "tactical_notices": [n.get("code") for n in notices],
        }

    tail = compute_portfolio_tail_risk(
        rets_by_sym,
        weights or {"BTC/USD": 0.2, "QQQ": 0.3, "NVDA": 0.2, "CIBR": 0.1, "SOFI": 0.05, "GLD": 0.1, "SGOV": 0.05},
    )

    return {
        "available": True,
        "holdings": out_holdings,
        "key_attribution_highlights": highlights,
        "portfolio_tail_risk": tail,
    }
