#!/usr/bin/env python3
"""
portfolio-macro-intel v3.3.0 — Offline Quantitative Diff, Alpaca Cross-Asset Engine,
Continuous Regime Matrix, Veto & Trigger Engine, Portfolio Risk Diagnostics,
Empirical Decision-Log Calibration, and B/C Validator.
Zero external dependencies; zero network calls.

v3.0.0 upgrades over v2.2.0:
1. Fixes bc_angle lock-in bug: persistent RRP exhaustion is context only, never a standalone
   trigger for MACRO_SHOCK_WARNING.
2. Adds weekly (WoW) anomaly alerts alongside 1-day alerts so slow-boil credit widening
   or Yen carry unwinds never slip past the 🚨 section.
3. Separates BTC ETF verified_3d_m from provisional_3d_m so incomplete Farside rows never
   contaminate action thresholds.
4. Expands FRED metrics with VIX/VXN, SOFR-IORB repo spread, WRESBAL bank reserves,
   CCC-HY tail credit spread, ICSA/CCSA/DRCCLACBS, WPU1174 transformers PPI, energy/copper,
   DEXJPUS, and TRUCKD11, plus 20D/60D Z-scores.
5. Adds offline Alpaca analytics: returns, 20D SMA & volume-ratio breakdowns, 60D drawdowns,
   21D annualized RV & VXN-RV proxy gap, 20D/60D rolling correlations (NVDA/GLD/SOFI/BTC vs QQQ),
   macro proxy ratios (SMH/IGV, HYG/IEF, CPER/GLD, UUP, XLU/GRID), and Macro-vs-Price divergences.
6. Adds 2x2 Macro Regime Matrix, explicit Veto Conditions, Decision Log (--log-decision &
   --grade-decisions), and upgraded B/C validator (English leak + hook punchiness check).
7. v3.0.1: fixes GLD_HEDGE_EROSION to fire on deep drawdown below SMA20, adds
   PRICE_OUTLIER_CHECK data-quality flags, and adds anti-AI-ism checks to --validate-bc.
8. v3.0.2: adds price_pain_hook to bc_angle from fresh Alpaca drawdowns/shocks/RV and
   hedge erosion, switches B/C to a first-person skin-in-the-game validator, relaxes
   B length to 380-700, and allows a standalone final disclaimer line.
9. v3.0.3: bans therapy/official-tone phrasing and copied life memes, requires the B
   disclaimer to be a standalone final paragraph, and returns CONTEXT_ONLY drawdown/RV
   pain snapshots when Alpaca dates were already consumed by a prior run.
10. v3.0.4 bugfix: aligns every derived spread on the latest common FRED date, gives
    FED_NET_LIQUIDITY its own freshness/age, adds downside and Spearman correlations for
    GLD hedge erosion, emits 15D max drop/jump with dates, scans the full 21D window for
    bad SIP ticks against VWAP/high-low, and hardens the B/C validator.
11. v3.1.0 cross-validation: adds TLT/KRE/FXY/RSP/SPY/IWM/LQD/IBIT/TSM, RV5 vs RV21 term
    structure, sector-beta isolation, US-vs-offshore crypto, live Yen carry, breadth, and
    rate-velocity detectors plus optional structured physical canaries.
12. v3.2.0 portfolio & calibration: portfolio weights -> diversification ratio, effective
    beta, marginal risk contribution and cash-drag hurdle; continuous regime axis scores;
    48h binary event window; fixed T+5/10/20 grading with MAE, veto attribution and
    idempotent same-day decision upsert.
13. v3.3.0 primary-source hygiene & world horizon: enforces 3-tier domain gating
    (blocks Chinese secondary aggregators, caps unverified domains at score 8),
    adds 30D-deduped horizon_signals, Metaculus/Polymarket probability delta tracking
    (>=10pp Section 8 trigger), and Bayesian forecast_log.jsonl (--log-forecast).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import statistics
import sys
from urllib.parse import urlparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))
from tactical_radar import compute_portfolio_tactical_radar  # noqa: E402
from holdings_analyzer import compute_holdings_analysis  # noqa: E402
from world_situation import evaluate_world_situation  # noqa: E402

# Series where changes are read in basis points (1% = 100 bps)
BPS_SERIES = {
    "DGS3MO", "DGS10", "DGS2", "DFII10", "T10Y2Y", "DFEDTARU",
    "BAMLH0A0HYM2", "BAMLH0A3HYC", "BAMLC0A0CM", "SOFR", "IORB",
    "DRCLACBS", "DRCCLACBS",
}

# Series where changes are read in raw index points
POINT_SERIES = {"VIXCLS", "VXNCLS"}

# Hard 1-step (daily) event thresholds
THRESHOLDS_1D = {
    "DGS10": 8.0,
    "DFII10": 6.0,
    "DGS3MO": 10.0,
    "DGS2": 8.0,
    "T10Y2Y": 8.0,
    "BAMLH0A0HYM2": 15.0,
    "BAMLH0A3HYC": 30.0,
    "BAMLC0A0CM": 8.0,
    "VIXCLS": 3.0,    # points
    "VXNCLS": 3.5,    # points
}

# Hard 1-week (WoW) event thresholds (prevents slow-boil misses)
THRESHOLDS_WOW = {
    "DGS10": 20.0,
    "DFII10": 15.0,
    "BAMLH0A0HYM2": 20.0,
    "BAMLH0A3HYC": 50.0,
    "BAMLC0A0CM": 12.0,
    "DEXJPUS": 2.0,   # pct move (especially negative = Yen carry unwind)
    "NET_LIQ_wow_bn": 50.0,
}

BTC_ETF_1D_ALERT_M = 400.0
RRP_EXHAUSTED_THRESHOLD_BN = 20.0
BANK_RESERVES_TIGHT_BN = 3000.0
TGA_REBUILD_ALERT_BN = 30.0
FRONT_END_GAP_ALERT_BPS = 15.0
SOFR_IORB_ALERT_BPS = 10.0
REAL_SHARE_NOISE_FLOOR_BPS = 5.0
FARSIDE_SUM_TOLERANCE_M = 0.5
DEDUP_TTL_DAYS = 14
MIN_MATERIALITY_SCORE = 7
HORIZON_DEDUP_TTL_DAYS = 30
FORECAST_SHIFT_ALERT_PP = 10.0
MIN_PRIMARY_SHARE_PCT = 70.0

VALID_HORIZON_PILLARS = {
    "GEOPOLITICS_ORDER",
    "TECH_SUBSTRATE",
    "ECONOMY_PRODUCTIVITY",
    "SOCIETY_DEMOGRAPHICS",
}

TIER_1_PRIMARY_DOMAINS = {
    "federalreserve.gov", "treasury.gov", "sec.gov", "bis.doc.gov", "cisa.gov",
    "bls.gov", "bea.gov", "eia.gov", "ustr.gov", "ferc.gov", "nist.gov",
    "ecb.europa.eu", "ec.europa.eu", "boj.or.jp", "bis.org", "imf.org",
    "worldbank.org", "oecd.org", "iea.org", "wto.org", "un.org",
    "customs.go.kr", "hkma.gov.hk", "pbc.gov.cn", "stats.gov.cn",
    "mofcom.gov.cn", "moea.gov.tw", "twse.com.tw",
    "investor.tsmc.com", "tsmc.com", "nvidianews.nvidia.com", "nvidia.com",
    "openai.com", "anthropic.com", "deepmind.google", "blog.google",
    "ai.meta.com", "github.com", "arxiv.org", "huggingface.co", "nber.org",
    "epoch.ai", "fred.stlouisfed.org", "farside.co.uk", "defillama.com",
    "llama.fi", "metaculus.com", "polymarket.com", "kalshi.com",
    "pjm.com", "ercot.com", "cve.now", "stanford.edu", "mit.edu",
}

TIER_2_WIRE_DOMAINS = {
    "reuters.com", "bloomberg.com", "ft.com", "wsj.com", "economist.com",
    "apnews.com", "nikkei.com", "theinformation.com", "semianalysis.com",
    "csis.org", "chathamhouse.org", "bruegel.org", "piie.com", "sipri.org",
    "rand.org", "brookings.edu", "carnegieendowment.org", "ourworldindata.org",
    "cfr.org", "iiss.org", "pewresearch.org", "news.ycombinator.com",
}

BLOCKED_SECONDARY_DOMAINS = {
    "wallstreetcn.com", "cls.cn", "cnyes.com", "eastmoney.com", "jin10.com",
    "36kr.com", "huxiu.com", "ithome.com", "blocktempo.com", "abmedia.io",
    "blockcast.it", "foresightnews.pro", "panewslab.com", "odaily.news",
    "chaincatcher.com", "moneydj.com", "udn.com", "ltn.com.tw",
    "chinatimes.com", "ctee.com.tw", "bnext.com.tw", "technews.tw",
    "hk01.com", "sina.com.cn", "163.com", "sohu.com", "qq.com", "zhihu.com",
    "xueqiu.com", "futunn.com", "cn.investing.com", "tw.stock.yahoo.com",
    "hk.finance.yahoo.com", "stcn.com", "yicai.com", "caixin.com",
    "jiemian.com", "thepaper.cn", "guancha.cn", "10jqka.com.cn", "hexun.com",
    "cnstock.com", "nownews.com", "ettoday.net", "storm.mg",
    "businessweekly.com.tw", "cw.com.tw", "wealth.com.tw", "jinse.cn",
    "marsbit.co", "theblockbeats.info",
}

# v3.0.4 freshness gates for regime inputs (calendar days)
WEEKLY_SERIES_MAX_AGE_DAYS = 10
DAILY_SERIES_MAX_AGE_DAYS = 4
BINARY_EVENT_WINDOW_HOURS = 48

# v3.1.0 default portfolio weights (optional; state can override). Never leaked to B/C.
DEFAULT_PORTFOLIO_WEIGHTS = {
    "BTC/USD": 0.20,
    "QQQ": 0.30,     # IQQ proxy
    "NVDA": 0.20,
    "CIBR": 0.10,
    "SOFI": 0.05,
    "GLD": 0.10,
    "SGOV": 0.05,
}

FARSIDE_FUND_KEYS = [
    "ibit_m", "fbtc_m", "bitb_m", "arkb_m", "btco_m", "ezbc_m",
    "brrr_m", "hodl_m", "btcw_m", "msbt_m", "gbtc_m", "btc_m",
]

DEFAULT_TRIGGER_CONFIG = {
    "btc_etf_flow": {
        "rule": "BTC 止血加倉條件",
        "holdings": "BTC",
        "threshold_m": -100.0,
    },
    "growth_stop": {
        "rule": "成長股停買紅線",
        "holdings": "IQQ / NVDA",
        "dgs10_ceiling_pct": 5.05,
        "t10y2y_floor_pct": 0.20,
    },
    "sofi_tailwind": {
        "rule": "金融利差順風線",
        "holdings": "SOFI",
        "t10y2y_target_pct": 0.35,
        "hy_ceiling_pct": 4.00,
    },
    "repo_stress": {
        "rule": "回購流動性警戒（SOFR − IORB）",
        "holdings": "SGOV / BTC / IQQ",
        "threshold_bps": 10.0,
    },
}

ALLOWED_ENGLISH_IN_BC = {
    "AI", "API", "ETF", "BTC", "GLD", "QQQ", "NVDA", "GPU", "CPU",
    "LLM", "MCP", "USD", "Fed", "VIX", "VXN", "CISA", "KEV", "HBM",
    "CapEx", "SaaS", "TSMC", "OpenAI", "Google", "Meta", "Apple",
    "Amazon", "Microsoft", "Anthropic", "Nvidia", "Bitcoin", "Agent",
    "Agents", "Cloud", "FOMC", "SEC", "S&P", "US", "X",
    "BlackRock", "IBIT", "Mellanox", "DOJ", "Broadcom", "AVGO",
    "Fortinet", "FTNT", "PANW", "CRWD", "AMD", "DeepSeek", "Polymarket",
    "Tomcat", "CVE", "RCE", "SMH", "GRID", "VST", "SDGR", "AGI",
}


def parse_fred_csv(csv_text: str) -> list[tuple[str, float]]:
    rows: list[tuple[str, float]] = []
    reader = csv.reader(io.StringIO(csv_text.strip()))
    for idx, row in enumerate(reader):
        if len(row) < 2:
            continue
        date_str, val_str = row[0].strip(), row[1].strip()
        if idx == 0 and not date_str[:4].isdigit():
            continue
        if not val_str or val_str == ".":
            continue
        try:
            rows.append((date_str, float(val_str)))
        except ValueError:
            continue
    rows.sort(key=lambda x: x[0])
    return rows


def find_value_days_ago(
    rows: list[tuple[str, float]], latest_date: str, days: int
) -> tuple[str, float] | None:
    target = datetime.strptime(latest_date, "%Y-%m-%d") - timedelta(days=days)
    candidates = [r for r in rows if datetime.strptime(r[0], "%Y-%m-%d") <= target]
    return candidates[-1] if candidates else None


def _parse_date(value: str) -> datetime | None:
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d")
    except (TypeError, ValueError):
        return None


def _age_days(latest_date: str | None, today: datetime | None = None) -> int | None:
    dt = _parse_date(latest_date) if latest_date else None
    if dt is None:
        return None
    ref = (today or datetime.now(timezone.utc)).replace(tzinfo=None)
    return max(0, (ref - dt).days)


def _latest_common_pair(
    parsed_fred: dict[str, list[tuple[str, float]]],
    series_a: str,
    series_b: str,
    lookback_days: int = 7,
) -> dict[str, Any] | None:
    """Return values for two series on their latest shared observation date.

    This is the v3.0.4 fix for phantom spreads: never subtract a 11/27 SOFR print
    from a 12/01 IORB print.
    """
    map_a = dict(parsed_fred.get(series_a, []))
    map_b = dict(parsed_fred.get(series_b, []))
    common = sorted(set(map_a) & set(map_b))
    if not common:
        return None
    latest = common[-1]
    prev = common[-2] if len(common) >= 2 else None
    wow_target = datetime.strptime(latest, "%Y-%m-%d") - timedelta(days=lookback_days)
    wow_candidates = [d for d in common if datetime.strptime(d, "%Y-%m-%d") <= wow_target]
    wow = wow_candidates[-1] if wow_candidates else None
    return {
        "latest_date": latest,
        "a": map_a[latest],
        "b": map_b[latest],
        "prev_date": prev,
        "a_prev": map_a[prev] if prev else None,
        "b_prev": map_b[prev] if prev else None,
        "wow_date": wow,
        "a_wow": map_a[wow] if wow else None,
        "b_wow": map_b[wow] if wow else None,
        "common_obs": len(common),
    }


def _rank(values: list[float]) -> list[float]:
    """Average-rank transform with ties handled (1-based)."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg_rank = (i + j + 2) / 2.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg_rank
        i = j + 1
    return ranks


def _spearman(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) != len(ys) or len(xs) < 12:
        return None
    return _pearson(_rank(xs), _rank(ys))


def compute_zscore(values: list[float], window: int, min_obs: int) -> float | None:
    sample = values[-window:]
    if len(sample) < min_obs:
        return None
    mean = statistics.fmean(sample)
    stdev = statistics.pstdev(sample)
    if stdev <= 1e-12:
        return 0.0
    return round((sample[-1] - mean) / stdev, 2)


def summarize_series(
    series_id: str,
    rows: list[tuple[str, float]],
    prior_latest_date: str | None = None,
) -> dict[str, Any]:
    if not rows:
        return {"error": "no_valid_rows", "is_fresh": False, "freshness_status": "MISSING"}

    latest_date, latest_val = rows[-1]
    prev_val = rows[-2][1] if len(rows) >= 2 else None
    wow_obs = find_value_days_ago(rows, latest_date, 7)

    is_bps = series_id in BPS_SERIES
    is_pts = series_id in POINT_SERIES
    step_delta = None
    wow_delta = None

    def _diff(curr: float, old: float) -> float | None:
        if is_bps:
            return round((curr - old) * 100.0, 1)
        if is_pts:
            return round(curr - old, 2)
        if old != 0:
            return round(((curr - old) / old) * 100.0, 2)
        return None

    if prev_val is not None:
        step_delta = _diff(latest_val, prev_val)
    if wow_obs is not None:
        wow_delta = _diff(latest_val, wow_obs[1])

    vals = [r[1] for r in rows]
    unit = "bps" if is_bps else ("pts" if is_pts else "pct")
    is_fresh = prior_latest_date is None or latest_date > prior_latest_date
    return {
        "latest_date": latest_date,
        "latest_value": round(latest_val, 4),
        "prev_value": round(prev_val, 4) if prev_val is not None else None,
        "step_delta": step_delta,
        "wow_delta": wow_delta,
        "delta_unit": unit,
        "zscore_20d": compute_zscore(vals, 20, 12),
        "zscore_60d": compute_zscore(vals, 60, 25),
        "observations_count": len(rows),
        "is_fresh": is_fresh,
        "freshness_status": "FRESH" if is_fresh else "STALE",
        "previous_latest_date": prior_latest_date,
    }


def compute_net_liquidity(
    parsed_fred: dict[str, list[tuple[str, float]]]
) -> dict[str, Any] | None:
    walcl = parsed_fred.get("WALCL", [])
    tga = parsed_fred.get("WDTGAL") or parsed_fred.get("WTREGEN") or []
    rrp = parsed_fred.get("RRPONTSYD", [])
    if not (walcl and tga and rrp):
        return None

    rrp_by_date = dict(rrp)
    tga_by_date = dict(tga)
    series_bn: list[tuple[str, float]] = []
    for d, w_val in walcl:
        if d not in tga_by_date:
            continue
        rrp_val = rrp_by_date.get(d)
        if rrp_val is None:
            prior = [v for rd, v in rrp if rd <= d]
            if not prior:
                continue
            rrp_val = prior[-1]
        net_liq = (w_val / 1000.0) - (tga_by_date[d] / 1000.0) - rrp_val
        series_bn.append((d, round(net_liq, 2)))

    if not series_bn:
        return None
    latest_date, latest_val = series_bn[-1]
    prev_val = series_bn[-2][1] if len(series_bn) >= 2 else None
    wow_bn = round(latest_val - prev_val, 2) if prev_val is not None else None
    return {
        "latest_date": latest_date,
        "latest_value_bn": latest_val,
        "wow_delta_bn": wow_bn,
    }


def compute_rate_velocity(
    rows: list[tuple[str, float]], series_id: str
) -> dict[str, Any] | None:
    """5D change Z-score + available-history percentile (v3.1 rate-velocity axis)."""
    if len(rows) < 30:
        return None
    changes: list[tuple[str, float]] = []
    for i in range(5, len(rows)):
        changes.append((rows[i][0], round((rows[i][1] - rows[i - 5][1]) * 100.0, 1)))
    latest_date, latest_chg = changes[-1]
    vals = [c[1] for c in changes]
    z = compute_zscore(vals, 60, 25)
    pctile = round(sum(1 for v in vals if v <= latest_chg) / len(vals) * 100.0, 1)
    return {
        "latest_date": latest_date,
        "chg_5d_bps": latest_chg,
        "zscore_60d_of_5d_chg": z,
        "pctile_available_pct": pctile,
        "history_obs": len(vals),
        "series": series_id,
        "is_fresh": True,
    }


def compute_derived_metrics(
    parsed_fred: dict[str, list[tuple[str, float]]],
    indicators: dict[str, Any],
) -> dict[str, Any]:
    out: dict[str, Any] = {}

    def all_fresh(*ids: str) -> bool:
        return bool(ids) and all(indicators.get(i, {}).get("is_fresh", False) for i in ids)

    def _max_latest(*ids: str) -> str | None:
        dates = [indicators.get(i, {}).get("latest_date") for i in ids]
        dates = [d for d in dates if d]
        return max(dates) if dates else None

    d10 = indicators.get("DGS10", {})
    real = indicators.get("DFII10", {})
    d2 = indicators.get("DGS2", {})
    d3 = indicators.get("DGS3MO", {})
    curve = indicators.get("T10Y2Y", {})
    rrp = indicators.get("RRPONTSYD", {})
    reserves = indicators.get("WRESBAL", {})
    hy = indicators.get("BAMLH0A0HYM2", {})
    ccc = indicators.get("BAMLH0A3HYC", {})

    # v3.0.4: every spread is computed on the latest COMMON date, never on mismatched prints.
    be_pair = _latest_common_pair(parsed_fred, "DGS10", "DFII10")
    if be_pair:
        d10_step = (
            round((be_pair["a"] - be_pair["a_prev"]) * 100.0, 1)
            if be_pair["a_prev"] is not None else None
        )
        real_step = (
            round((be_pair["b"] - be_pair["b_prev"]) * 100.0, 1)
            if be_pair["b_prev"] is not None else None
        )
        d10_wow = (
            round((be_pair["a"] - be_pair["a_wow"]) * 100.0, 1)
            if be_pair["a_wow"] is not None else None
        )
        real_wow = (
            round((be_pair["b"] - be_pair["b_wow"]) * 100.0, 1)
            if be_pair["b_wow"] is not None else None
        )
        be_step = (
            round(d10_step - real_step, 1)
            if d10_step is not None and real_step is not None else None
        )
        be_wow = (
            round(d10_wow - real_wow, 1)
            if d10_wow is not None and real_wow is not None else None
        )

        if d10_step is not None and abs(d10_step) < REAL_SHARE_NOISE_FLOOR_BPS:
            step_regime = "NOISE_FLOOR"
            real_share: Any = "NOISE_FLOOR"
        else:
            step_regime = "SIGNAL"
            real_share = (
                round(abs(real_step / d10_step) * 100.0, 1)
                if d10_step not in (None, 0) and real_step is not None
                else None
            )

        wow_share = (
            round(abs(real_wow / d10_wow) * 100.0, 1)
            if d10_wow not in (None, 0) and real_wow is not None
            else None
        )
        out["IMPLIED_10Y_BREAKEVEN"] = {
            "latest_date": be_pair["latest_date"],
            "latest_value": round(be_pair["a"] - be_pair["b"], 4),
            "step_delta_bps": be_step,
            "wow_delta_bps": be_wow,
            "step_regime": step_regime,
            "real_share_of_10y_move_pct": real_share,
            "real_share_of_10y_wow_pct": wow_share,
            "noise_floor_bps": REAL_SHARE_NOISE_FLOOR_BPS,
            "aligned_on_common_date": True,
            "is_fresh": (
                all_fresh("DGS10", "DFII10")
                and be_pair["latest_date"] == _max_latest("DGS10", "DFII10")
            ),
        }

    if d2.get("latest_value") is not None:
        out["NATIVE_2Y"] = {
            "latest_date": d2.get("latest_date"),
            "latest_value": d2["latest_value"],
            "step_delta_bps": d2.get("step_delta"),
            "wow_delta_bps": d2.get("wow_delta"),
            "is_fresh": all_fresh("DGS2"),
        }
    elif d10.get("latest_value") is not None and curve.get("latest_value") is not None:
        fallback = _latest_common_pair(parsed_fred, "DGS10", "T10Y2Y")
        if fallback:
            out["NATIVE_2Y"] = {
                "latest_date": fallback["latest_date"],
                "latest_value": round(fallback["a"] - fallback["b"], 4),
                "basis": "FALLBACK DGS10 - T10Y2Y (common date)",
                "is_fresh": (
                    all_fresh("DGS10", "T10Y2Y")
                    and fallback["latest_date"] == _max_latest("DGS10", "T10Y2Y")
                ),
            }

    gap_pair = _latest_common_pair(parsed_fred, "DGS3MO", "DFEDTARU")
    if gap_pair:
        gap_bps = round((gap_pair["a"] - gap_pair["b"]) * 100.0, 1)
        out["FED_FUNDS_UPPER_GAP"] = {
            "latest_date": gap_pair["latest_date"],
            "dgs3mo_pct": gap_pair["a"],
            "fed_target_upper_pct": gap_pair["b"],
            "gap_bps": gap_bps,
            "alert_threshold_bps": FRONT_END_GAP_ALERT_BPS,
            "aligned_on_common_date": True,
            "is_fresh": (
                all_fresh("DGS3MO", "DFEDTARU")
                and gap_pair["latest_date"] == _max_latest("DGS3MO", "DFEDTARU")
            ),
        }

    repo_pair = _latest_common_pair(parsed_fred, "SOFR", "IORB")
    if repo_pair:
        spread_bps = round((repo_pair["a"] - repo_pair["b"]) * 100.0, 1)
        out["SOFR_IORB_SPREAD"] = {
            "latest_date": repo_pair["latest_date"],
            "sofr_pct": repo_pair["a"],
            "iorb_pct": repo_pair["b"],
            "spread_bps": spread_bps,
            "status": "STRESS" if spread_bps >= SOFR_IORB_ALERT_BPS else ("TIGHT" if spread_bps > 0 else "AMPLE"),
            "alert_threshold_bps": SOFR_IORB_ALERT_BPS,
            "aligned_on_common_date": True,
            "is_fresh": (
                all_fresh("SOFR", "IORB")
                and repo_pair["latest_date"] == _max_latest("SOFR", "IORB")
            ),
        }

    tail_pair = _latest_common_pair(parsed_fred, "BAMLH0A3HYC", "BAMLH0A0HYM2")
    if tail_pair:
        ccc_wow = (
            round((tail_pair["a"] - tail_pair["a_wow"]) * 100.0, 1)
            if tail_pair["a_wow"] is not None else None
        )
        out["CCC_HY_SPREAD"] = {
            "latest_date": tail_pair["latest_date"],
            "ccc_pct": tail_pair["a"],
            "hy_pct": tail_pair["b"],
            "tail_gap_pct": round(tail_pair["a"] - tail_pair["b"], 2),
            "ccc_wow_bps": ccc_wow,
            "aligned_on_common_date": True,
            "is_fresh": (
                all_fresh("BAMLH0A3HYC", "BAMLH0A0HYM2")
                and tail_pair["latest_date"] == _max_latest("BAMLH0A3HYC", "BAMLH0A0HYM2")
            ),
        }

    if rrp.get("latest_value") is not None:
        v = rrp["latest_value"]
        out["RRP_BUFFER_STATUS"] = {
            "latest_date": rrp.get("latest_date"),
            "latest_value_bn": v,
            "status": "EXHAUSTED" if v < RRP_EXHAUSTED_THRESHOLD_BN else "NORMAL",
            "threshold_bn": RRP_EXHAUSTED_THRESHOLD_BN,
            "is_fresh": all_fresh("RRPONTSYD"),
        }

    if reserves.get("latest_value") is not None:
        # WRESBAL is in millions of dollars on FRED
        val_bn = round(reserves["latest_value"] / 1000.0, 2)
        out["BANK_RESERVES_STATUS"] = {
            "latest_date": reserves.get("latest_date"),
            "latest_value_bn": val_bn,
            "wow_delta_pct": reserves.get("wow_delta"),
            "status": "TIGHT" if val_bn < BANK_RESERVES_TIGHT_BN else "AMPLE",
            "threshold_bn": BANK_RESERVES_TIGHT_BN,
            "is_fresh": all_fresh("WRESBAL"),
        }

    if hy.get("latest_value") is not None:
        out["HY_CREDIT_SPREAD"] = {
            "latest_date": hy.get("latest_date"),
            "latest_value_pct": hy["latest_value"],
            "step_delta_bps": hy.get("step_delta"),
            "wow_delta_bps": hy.get("wow_delta"),
            "zscore_60d": hy.get("zscore_60d"),
            "is_fresh": all_fresh("BAMLH0A0HYM2"),
        }

    for series_id in ("DGS10", "DFII10"):
        vel = compute_rate_velocity(parsed_fred.get(series_id, []), series_id)
        if vel:
            out[f"{series_id}_VELOCITY"] = vel

    return out


def _bar_date(bar: dict[str, Any]) -> str:
    return str(bar.get("t", ""))[:10]


def _log_returns_by_date(bars: list[dict[str, Any]]) -> dict[str, float]:
    out: dict[str, float] = {}
    for i in range(1, len(bars)):
        c0 = float(bars[i - 1]["c"])
        c1 = float(bars[i]["c"])
        if c0 > 0 and c1 > 0:
            out[_bar_date(bars[i])] = math.log(c1 / c0)
    return out


def _pearson(xs: list[float], ys: list[float], min_obs: int = 12) -> float | None:
    if len(xs) != len(ys) or len(xs) < min_obs:
        return None
    mx = statistics.fmean(xs)
    my = statistics.fmean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx <= 1e-12 or dy <= 1e-12:
        return None
    return round(num / (dx * dy), 3)


def compute_alpaca_analytics(
    alpaca_data: dict[str, Any] | None,
    indicators: dict[str, Any],
    prior_alpaca_dates: dict[str, str],
) -> dict[str, Any]:
    """Compute returns, SMA20, volume ratio, 60D drawdown, 21D RV, correlations & proxy ratios."""
    if not alpaca_data or alpaca_data.get("status") in (None, "SKIPPED_NO_CREDENTIALS", "ERROR"):
        return {
            "available": False,
            "status": (alpaca_data or {}).get("status", "MISSING"),
            "tickers": {},
            "ratios": {},
            "correlations": {},
            "vol_gap": {},
            "price_alerts": [],
            "data_quality_flags": [],
            "latest_dates": {},
        }

    all_bars: dict[str, list[dict[str, Any]]] = {}
    for sym, rows in (alpaca_data.get("stock_bars") or {}).items():
        if rows:
            all_bars[sym] = sorted(rows, key=lambda b: b.get("t", ""))
    for sym, rows in (alpaca_data.get("crypto_bars") or {}).items():
        if rows:
            all_bars[sym] = sorted(rows, key=lambda b: b.get("t", ""))

    tickers_out: dict[str, Any] = {}
    ret_series: dict[str, dict[str, float]] = {}
    price_alerts: list[str] = []
    data_quality_flags: list[dict[str, Any]] = []
    latest_dates: dict[str, str] = {}

    for sym, bars in all_bars.items():
        closes = [float(b["c"]) for b in bars]
        vols = [float(b.get("v", 0.0)) for b in bars]
        is_crypto = "/" in sym
        latest_dt = _bar_date(bars[-1])
        latest_dates[sym] = latest_dt
        prior_dt = prior_alpaca_dates.get(sym)
        is_fresh = prior_dt is None or latest_dt > prior_dt

        def _ret(n: int) -> float | None:
            if len(closes) <= n or closes[-(n + 1)] <= 0:
                return None
            return round(((closes[-1] / closes[-(n + 1)]) - 1.0) * 100.0, 2)

        sma_20 = round(statistics.fmean(closes[-20:]), 2) if len(closes) >= 20 else None
        pct_from_sma20 = (
            round(((closes[-1] / sma_20) - 1.0) * 100.0, 2) if sma_20 else None
        )
        high_60 = max(closes[-60:]) if closes else closes[-1]
        dd_60 = round(((closes[-1] / high_60) - 1.0) * 100.0, 2) if high_60 > 0 else 0.0

        # Do NOT trust Alpaca crypto volume as market-wide volume
        vol_ratio = None
        if not is_crypto and len(vols) >= 21:
            avg_prev20 = statistics.fmean(vols[-21:-1])
            if avg_prev20 > 0:
                vol_ratio = round(vols[-1] / avg_prev20, 2)

        lrets_map = _log_returns_by_date(bars)
        ret_series[sym] = lrets_map
        lrets = list(lrets_map.values())
        ann = math.sqrt(365.0 if is_crypto else 252.0)
        rv_21 = round(statistics.stdev(lrets[-21:]) * ann * 100.0, 2) if len(lrets) >= 21 else None
        rv_5 = round(statistics.stdev(lrets[-5:]) * ann * 100.0, 2) if len(lrets) >= 5 else None
        rv_term = round(rv_5 / rv_21, 3) if (rv_5 is not None and rv_21 not in (None, 0)) else None

        r1 = _ret(1)
        r5 = _ret(5)
        r20 = _ret(20)
        below_sma20 = (sma_20 is not None) and (closes[-1] < sma_20)

        # v3.0.4: prior 15-day single-day extremes must be grounded in the engine, not chat memory.
        daily_moves: list[tuple[str, float, dict[str, Any]]] = []
        for i in range(1, len(bars)):
            c0 = float(bars[i - 1]["c"])
            c1 = float(bars[i]["c"])
            if c0 > 0 and c1 > 0:
                daily_moves.append((_bar_date(bars[i]), round(((c1 / c0) - 1.0) * 100.0, 2), bars[i]))
        recent15 = daily_moves[-15:]
        max_drop = min(recent15, key=lambda x: x[1]) if recent15 else None
        max_jump = max(recent15, key=lambda x: x[1]) if recent15 else None

        tickers_out[sym] = {
            "latest_date": latest_dt,
            "close": round(closes[-1], 2),
            "ret_1d_pct": r1,
            "ret_5d_pct": r5,
            "ret_20d_pct": r20,
            "sma_20": sma_20,
            "above_sma_20": (not below_sma20) if sma_20 is not None else None,
            "pct_from_sma_20": pct_from_sma20,
            "drawdown_60d_pct": dd_60,
            "vol_ratio_20d": vol_ratio,
            "rv_5d_ann_pct": rv_5,
            "rv_21d_ann_pct": rv_21,
            "rv5_over_rv21": rv_term,
            "max_1d_drop_15d": (
                {"date": max_drop[0], "pct": max_drop[1]} if max_drop else None
            ),
            "max_1d_jump_15d": (
                {"date": max_jump[0], "pct": max_jump[1]} if max_jump else None
            ),
            "is_fresh": is_fresh,
        }

        # v3.0.4 sanity guard: scan the FULL 21D window and verify close against VWAP/high-low.
        if not is_crypto:
            reasons: list[str] = []
            suspect: list[str] = []
            for move_date, pct, bar in daily_moves[-21:]:
                if abs(pct) < 12.0:
                    continue
                high = float(bar.get("h", bar.get("c", 0.0)) or 0.0)
                low = float(bar.get("l", bar.get("c", 0.0)) or 0.0)
                close = float(bar.get("c", 0.0) or 0.0)
                vw = bar.get("vw")
                issues: list[str] = []
                if high > 0 and low > 0 and (close > high * 1.001 or close < low * 0.999):
                    issues.append("close outside high-low range")
                if vw not in (None, 0) and close > 0:
                    dev = abs(close / float(vw) - 1.0) * 100.0
                    if dev > 8.0:
                        issues.append(f"close vs VWAP deviation {dev:.1f}%")
                label = f"{move_date} {pct:+.2f}%"
                if issues:
                    suspect.append(f"{label} ({'; '.join(issues)})")
                else:
                    reasons.append(f"{label} verified inside high-low and near VWAP")
            if rv_21 is not None and rv_21 > 80.0:
                reasons.append(f"21D annualized RV {rv_21:.2f}% exceeds 80%")
            if suspect:
                data_quality_flags.append({
                    "kind": "PRICE_OUTLIER_CHECK",
                    "symbol": sym,
                    "latest_date": latest_dt,
                    "verification": "SUSPECT_TICK",
                    "detail": (
                        f"{sym} bad-tick suspect in 21D window: " + "; ".join(suspect) +
                        ". Do not narrate until raw bars are reconciled."
                    ),
                })
            elif reasons:
                data_quality_flags.append({
                    "kind": "PRICE_OUTLIER_CHECK",
                    "symbol": sym,
                    "latest_date": latest_dt,
                    "verification": "REAL_SHOCK",
                    "detail": (
                        f"{sym} sanity check: " + "; ".join(reasons) +
                        ". Moves are internally consistent; narrate as real volatility, not a bad tick."
                    ),
                })

        if (
            is_fresh
            and sym in {"QQQ", "NVDA", "CIBR", "SOFI"}
            and r1 is not None
            and r1 <= -3.0
            and vol_ratio is not None
            and vol_ratio >= 1.8
            and below_sma20
        ):
            price_alerts.append(
                f"{sym} high-volume breakdown: {r1:+.2f}% on {vol_ratio:.2f}x 20D volume, below SMA20 ({sma_20})"
            )
        elif (
            is_fresh
            and sym in {"QQQ", "NVDA", "CIBR", "SOFI", "GLD"}
            and r1 is not None
            and r1 >= 3.0
            and vol_ratio is not None
            and vol_ratio >= 1.6
            and not below_sma20
        ):
            price_alerts.append(
                f"{sym} high-volume breakout/reclaim: {r1:+.2f}% on {vol_ratio:.2f}x 20D volume, above SMA20 ({sma_20})"
            )

    # Cross-asset proxy ratios
    ratios: dict[str, Any] = {}
    for name, num_s, den_s, meaning in [
        ("SMH_IGV", "SMH", "IGV", "Semis vs Software internal split inside IQQ"),
        ("HYG_IEF", "HYG", "IEF", "Real-time credit appetite proxy (leads FRED HY by 1-2d)"),
        ("CPER_GLD", "CPER", "GLD", "Real-time Copper/Gold growth vs safe-haven ratio"),
        # v3.1.0 cross-validation ratios
        ("NVDA_SMH", "NVDA", "SMH", "NVDA idiosyncratic risk vs semiconductor beta"),
        ("CIBR_IGV", "CIBR", "IGV", "Security alpha vs software beta"),
        ("SOFI_KRE", "SOFI", "KRE", "Fintech credit quality vs regional-bank beta"),
        ("RSP_SPY", "RSP", "SPY", "Equal-weight breadth vs cap-weight index"),
        ("IWM_QQQ", "IWM", "QQQ", "Small-cap breadth vs mega-cap leadership"),
        ("LQD_IEF", "LQD", "IEF", "Investment-grade credit appetite vs duration"),
    ]:
        if num_s in all_bars and den_s in all_bars:
            m_num = {_bar_date(b): float(b["c"]) for b in all_bars[num_s]}
            m_den = {_bar_date(b): float(b["c"]) for b in all_bars[den_s]}
            common = sorted(set(m_num) & set(m_den))
            if len(common) >= 6:
                series = [m_num[d] / m_den[d] for d in common if m_den[d] > 0]
                if len(series) >= 6:
                    ratios[name] = {
                        "latest_date": common[-1],
                        "latest_ratio": round(series[-1], 4),
                        "chg_1d_pct": round(((series[-1] / series[-2]) - 1.0) * 100.0, 2),
                        "chg_5d_pct": round(((series[-1] / series[-6]) - 1.0) * 100.0, 2),
                        "meaning": meaning,
                    }

    # Rolling 20D & 60D Correlations vs QQQ
    correlations: dict[str, Any] = {}
    qqq_rets = ret_series.get("QQQ", {})
    for sym in ("NVDA", "GLD", "SOFI", "CIBR", "BTC/USD", "TLT", "KRE", "IBIT"):
        other = ret_series.get(sym, {})
        common = sorted(set(qqq_rets) & set(other))
        if len(common) >= 15:
            xs = [qqq_rets[d] for d in common]
            ys = [other[d] for d in common]
            x20, y20 = xs[-20:], ys[-20:]
            downside = [(x, y) for x, y in zip(x20, y20) if x < 0]
            correlations[f"{sym}_vs_QQQ"] = {
                "corr_20d": _pearson(x20, y20),
                "corr_60d": _pearson(xs[-60:], ys[-60:]) if len(common) >= 35 else None,
                "downside_corr_20d": (
                    _pearson([p[0] for p in downside], [p[1] for p in downside], min_obs=8)
                    if len(downside) >= 8 else None
                ),
                "downside_obs_20d": len(downside),
                "spearman_20d": _spearman(x20, y20),
                "common_obs": len(common),
            }

    # Volatility risk premium proxy (index VXN vs QQQ 21-trading-day RV)
    vol_gap: dict[str, Any] = {}
    vxn = indicators.get("VXNCLS", {}).get("latest_value")
    qqq_info = tickers_out.get("QQQ", {})
    qqq_rv = qqq_info.get("rv_21d_ann_pct")
    qqq_rv5 = qqq_info.get("rv_5d_ann_pct")
    if vxn is not None and qqq_rv is not None:
        vol_gap["VXN_MINUS_QQQ_RV21_PROXY"] = {
            "vxn_iv_pct": vxn,
            "qqq_rv_5d_pct": qqq_rv5,
            "qqq_rv_21d_pct": qqq_rv,
            "gap_pts": round(vxn - qqq_rv, 2),
            "rv5_over_rv21": qqq_info.get("rv5_over_rv21"),
            "term_structure": (
                "EXPANDING" if (qqq_rv5 is not None and qqq_rv5 > qqq_rv)
                else ("COLLAPSING" if qqq_rv5 is not None else "UNKNOWN")
            ),
            "note": "30D NDX IV proxy minus 21-trading-day QQQ RV (subject to index/skew basis)",
        }
    tlt_info = tickers_out.get("TLT", {})
    if tlt_info.get("rv_21d_ann_pct") is not None:
        vol_gap["TLT_RV21_BOND_STRESS_PROXY"] = {
            "tlt_rv_21d_pct": tlt_info["rv_21d_ann_pct"],
            "tlt_ret_5d_pct": tlt_info.get("ret_5d_pct"),
            "note": "Free MOVE proxy; rising TLT RV with falling TLT price = duration stress",
        }

    tactical_radar = compute_portfolio_tactical_radar(
        alpaca_data,
        watch_symbols=["QQQ", "NVDA", "CIBR", "SOFI", "GLD", "IBIT", "TSM", "SMH", "GRID", "BTC/USD"],
        mock=bool(alpaca_data.get("mock")),
    )

    return {
        "available": True,
        "status": alpaca_data.get("status", "OK"),
        "end_window_utc": alpaca_data.get("end_window_utc"),
        "tickers": tickers_out,
        "ratios": ratios,
        "correlations": correlations,
        "vol_gap": vol_gap,
        "tactical_radar": tactical_radar,
        "price_alerts": price_alerts,
        "data_quality_flags": data_quality_flags,
        "latest_dates": latest_dates,
    }


def _cov(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) != len(ys) or len(xs) < 12:
        return None
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (len(xs) - 1)


def compute_portfolio_diagnostics(
    alpaca_data: dict[str, Any] | None,
    weights: dict[str, float] | None,
    indicators: dict[str, Any],
) -> dict[str, Any]:
    """v3.2 portfolio-level risk: DR, effective beta, MRC, cash-drag hurdle.

    Weights live only in state and are never emitted to Deliverables B/C.
    """
    weights = {k: float(v) for k, v in (weights or DEFAULT_PORTFOLIO_WEIGHTS).items() if float(v) > 0}
    if not alpaca_data or not weights:
        return {"available": False, "reason": "no_weights_or_alpaca"}

    all_bars: dict[str, list[dict[str, Any]]] = {}
    for sym, rows in (alpaca_data.get("stock_bars") or {}).items():
        if rows:
            all_bars[sym] = sorted(rows, key=lambda b: b.get("t", ""))
    for sym, rows in (alpaca_data.get("crypto_bars") or {}).items():
        if rows:
            all_bars[sym] = sorted(rows, key=lambda b: b.get("t", ""))

    rets: dict[str, dict[str, float]] = {
        sym: _log_returns_by_date(bars) for sym, bars in all_bars.items()
    }
    holdings = [s for s in weights if s in rets]
    if len(holdings) < 2:
        return {"available": False, "reason": "insufficient_holdings"}

    common = sorted(set.intersection(*(set(rets[s]) for s in holdings)))
    common = common[-60:]
    if len(common) < 21:
        return {"available": False, "reason": "insufficient_common_history"}

    w = {s: weights[s] for s in holdings}
    total_w = sum(w.values())
    w = {s: v / total_w for s, v in w.items()}

    series = {s: [rets[s][d] for d in common] for s in holdings}
    sigmas = {s: statistics.stdev(series[s][-20:]) for s in holdings}
    port = [sum(w[s] * series[s][i] for s in holdings) for i in range(len(common))]
    port20 = port[-20:]
    sigma_p = statistics.stdev(port20)

    dr = round(sum(w[s] * sigmas[s] for s in holdings) / sigma_p, 3) if sigma_p > 0 else None

    def _beta(bench: str) -> float | None:
        if bench not in rets:
            return None
        bser = [rets[bench][d] for d in common][-20:]
        cov = _cov(port20, bser)
        var = _cov(bser, bser)
        return round(cov / var, 3) if (cov is not None and var not in (None, 0)) else None

    mrc: dict[str, float] = {}
    if sigma_p > 0:
        for s in holdings:
            cov_ip = _cov(series[s][-20:], port20)
            if cov_ip is not None:
                mrc[s] = round((w[s] * cov_ip) / (sigma_p ** 2), 3)

    top_mrc = max(mrc.items(), key=lambda kv: abs(kv[1])) if mrc else (None, None)
    dgs3mo = indicators.get("DGS3MO", {}).get("latest_value")
    qqq_rv = None
    btc_rv = None
    if "QQQ" in all_bars:
        qqq_rets = list(rets["QQQ"].values())
        qqq_rv = round(statistics.stdev(qqq_rets[-21:]) * math.sqrt(252.0) * 100.0, 2) if len(qqq_rets) >= 21 else None
    if "BTC/USD" in all_bars:
        btc_rets = list(rets["BTC/USD"].values())
        btc_rv = round(statistics.stdev(btc_rets[-21:]) * math.sqrt(365.0) * 100.0, 2) if len(btc_rets) >= 21 else None

    cash_drag = {}
    if dgs3mo is not None:
        cash_drag = {
            "sgov_carry_pct": dgs3mo,
            "carry_over_qqq_rv21": round(dgs3mo / qqq_rv, 3) if qqq_rv else None,
            "carry_over_btc_rv21": round(dgs3mo / btc_rv, 3) if btc_rv else None,
            "note": "Carry/RV risk-reward; higher means cash pays a credible patience hurdle",
        }

    warnings: list[str] = []
    if dr is not None and dr < 1.2:
        warnings.append(f"Diversification ratio {dr:.2f} near 1.0 — book is effectively one directional bet")
    if top_mrc[0] and top_mrc[1] is not None and abs(top_mrc[1]) >= 0.45:
        warnings.append(f"{top_mrc[0]} drives {abs(top_mrc[1])*100:.0f}% of portfolio variance")
    beta_q = _beta("QQQ")
    if beta_q is not None and beta_q >= 1.2:
        warnings.append(f"Effective QQQ beta {beta_q:.2f} — hidden equity leverage")

    return {
        "available": True,
        "weights_used": {k: round(v, 3) for k, v in w.items()},
        "window_obs": len(common),
        "diversification_ratio": dr,
        "effective_beta": {"QQQ": _beta("QQQ"), "TLT": _beta("TLT")},
        "marginal_risk_contribution": mrc,
        "top_risk_contributor": {"symbol": top_mrc[0], "share": top_mrc[1]},
        "cash_drag": cash_drag,
        "warnings": warnings,
    }


def detect_divergences(
    indicators: dict[str, Any],
    btc_summary: dict[str, Any] | None,
    alpaca: dict[str, Any],
    canaries: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Detect Macro-vs-Price and cross-asset divergences (v3.1 six orthogonal checks)."""
    divs: list[dict[str, Any]] = []
    if not alpaca.get("available"):
        return divs
    tk = alpaca.get("tickers", {})
    ratios = alpaca.get("ratios", {})
    corrs = alpaca.get("correlations", {})
    canaries = canaries or {}

    # 1. BTC ETF flow vs BTC spot price
    btc_px = tk.get("BTC/USD", {})
    if (
        btc_summary
        and btc_summary.get("verified_3d_m") is not None
        and btc_px.get("ret_5d_pct") is not None
    ):
        v3d = float(btc_summary["verified_3d_m"])
        r5 = float(btc_px["ret_5d_pct"])
        if v3d <= -500.0 and r5 >= 1.5:
            divs.append({
                "kind": "BTC_OFFSHORE_ABSORPTION",
                "detail": f"Verified BTC ETF 3D flow {v3d:+.1f}M, yet BTC/USD 5D {r5:+.2f}% — offshore/spot absorption offsetting US ETF outflows",
            })
        elif v3d <= -500.0 and r5 <= -5.0:
            divs.append({
                "kind": "BTC_CONFIRMED_DISTRIBUTION",
                "detail": f"Verified BTC ETF 3D flow {v3d:+.1f}M confirmed by BTC/USD 5D {r5:+.2f}%",
            })

    # 2. GLD hedge erosion: Pearson alone confuses upside co-rallies with downside liquidation.
    gld = corrs.get("GLD_vs_QQQ", {})
    gld_corr = gld.get("corr_20d")
    gld_down = gld.get("downside_corr_20d")
    gld_spear = gld.get("spearman_20d")
    qqq = tk.get("QQQ", {})
    qqq_r5 = qqq.get("ret_5d_pct")
    qqq_dd60 = qqq.get("drawdown_60d_pct")
    qqq_above = qqq.get("above_sma_20")
    recent_selloff = qqq_r5 is not None and qqq_r5 <= -1.5
    deep_drawdown_below_sma = (
        qqq_dd60 is not None and qqq_dd60 <= -10.0 and qqq_above is False
    )
    downside_failure = gld_down is not None and gld_down >= 0.45
    rank_failure = gld_spear is not None and gld_spear >= 0.45
    if (
        (downside_failure or rank_failure)
        and (recent_selloff or deep_drawdown_below_sma)
    ):
        context = (
            f"QQQ 5D {qqq_r5:+.2f}%"
            if recent_selloff
            else f"QQQ 60D drawdown {qqq_dd60:+.2f}% below SMA20"
        )
        divs.append({
            "kind": "GLD_HEDGE_EROSION",
            "detail": (
                f"Pearson 20D {gld_corr:+.2f}, downside-conditional {gld_down if gld_down is not None else 'NA'}, "
                f"Spearman {gld_spear if gld_spear is not None else 'NA'} during {context} — "
                "gold fails specifically on down days, a genuine hedge failure rather than an upside co-rally"
            ),
        })
    elif (
        gld_corr is not None and gld_corr >= 0.35
        and gld_down is not None and gld_down < 0.20
        and (recent_selloff or deep_drawdown_below_sma)
    ):
        divs.append({
            "kind": "GLD_HEDGE_INTACT",
            "detail": (
                f"Pearson 20D {gld_corr:+.2f} looks alarming, but downside-conditional correlation is only "
                f"{gld_down:+.2f} (Spearman {gld_spear if gld_spear is not None else 'NA'}) — the co-move is "
                "an upside co-rally artifact, not a down-day hedge failure"
            ),
        })

    # 3. Semis vs Software internal split inside IQQ
    smh_igv = ratios.get("SMH_IGV", {})
    if smh_igv.get("chg_5d_pct") is not None and abs(smh_igv["chg_5d_pct"]) >= 3.0:
        direction = "Semis leading Software" if smh_igv["chg_5d_pct"] > 0 else "Software leading Semis"
        divs.append({
            "kind": "IQQ_INTERNAL_SPLIT",
            "detail": f"SMH/IGV 5D {smh_igv['chg_5d_pct']:+.2f}% ({direction})",
        })

    # 4. Real-time credit proxy leading FRED HY
    hyg_ief = ratios.get("HYG_IEF", {})
    hy_step = indicators.get("HY_CREDIT_SPREAD", {}).get("step_delta_bps")
    if (
        hyg_ief.get("chg_1d_pct") is not None
        and hyg_ief["chg_1d_pct"] <= -0.6
        and (hy_step is None or abs(hy_step) < 5.0)
    ):
        divs.append({
            "kind": "CREDIT_PROXY_LEAD",
            "detail": f"Real-time HYG/IEF dropped {hyg_ief['chg_1d_pct']:+.2f}% before FRED HY spread updated",
        })

    # 5. Idiosyncratic risk vs sector beta
    for ratio_name, label in (
        ("NVDA_SMH", "NVDA vs SMH"),
        ("CIBR_IGV", "CIBR vs IGV"),
        ("SOFI_KRE", "SOFI vs KRE"),
    ):
        r = ratios.get(ratio_name, {})
        chg = r.get("chg_5d_pct")
        if chg is not None and abs(chg) >= 4.0:
            direction = "outperforming" if chg > 0 else "underperforming"
            divs.append({
                "kind": "SECTOR_BETA_DIVERGENCE",
                "detail": f"{label} 5D {chg:+.2f}% ({direction} its sector beta) — separate idiosyncratic alpha from plain beta",
            })

    # 6. Vol complacency vs event decay + bond vol
    qqq_rv5 = qqq.get("rv_5d_ann_pct")
    qqq_rv21 = qqq.get("rv_21d_ann_pct")
    vxn = indicators.get("VXNCLS", {}).get("latest_value")
    if qqq_rv5 is not None and qqq_rv21 not in (None, 0):
        if qqq_rv5 > qqq_rv21 * 1.10 and vxn is not None and vxn < qqq_rv21:
            divs.append({
                "kind": "VOL_COMPLACENCY_RISING",
                "detail": (
                    f"QQQ RV5 {qqq_rv5:.1f}% > RV21 {qqq_rv21:.1f}% while VXN {vxn:.1f} sits below RV21 — "
                    "realized vol is re-accelerating faster than options price it"
                ),
            })
        elif qqq_rv5 < qqq_rv21 * 0.80:
            divs.append({
                "kind": "VOL_POST_SHOCK_DECAY",
                "detail": (
                    f"QQQ RV5 {qqq_rv5:.1f}% < RV21 {qqq_rv21:.1f}% — realized vol is mean-reverting, "
                    "not a fresh complacency signal"
                ),
            })
    tlt = tk.get("TLT", {})
    if tlt.get("rv_21d_ann_pct") is not None and tlt["rv_21d_ann_pct"] >= 18.0:
        divs.append({
            "kind": "BOND_VOL_STRESS",
            "detail": f"TLT RV21 {tlt['rv_21d_ann_pct']:.1f}% with 5D {tlt.get('ret_5d_pct')}% — duration stress before equity vol reprices",
        })

    # 7. US-session ETF sellers vs offshore spot / stablecoin minting
    ibit = tk.get("IBIT", {})
    btc_r5 = btc_px.get("ret_5d_pct")
    ibit_r5 = ibit.get("ret_5d_pct")
    stable_7d = canaries.get("stablecoin_7d_chg_bn")
    if ibit_r5 is not None and btc_r5 is not None and ibit_r5 <= -3.0 and btc_r5 >= 1.0:
        divs.append({
            "kind": "US_OFFSHORE_CRYPTO_SPLIT",
            "detail": (
                f"IBIT 5D {ibit_r5:+.2f}% vs BTC/USD 5D {btc_r5:+.2f}% — US ETF sellers absorbed offshore"
                + (f"; stablecoin 7D {stable_7d:+.2f}B" if stable_7d is not None else "")
            ),
        })
    if stable_7d is not None and stable_7d <= -2.0:
        divs.append({
            "kind": "STABLECOIN_LIQUIDITY_DRAIN",
            "detail": f"Stablecoin supply 7D {stable_7d:+.2f}B — crypto-native liquidity is contracting, not just ETF outflows",
        })

    # 8. Live Yen carry unwind (FXY leads stale DEXJPUS)
    fxy = tk.get("FXY", {})
    fxy_r1 = fxy.get("ret_1d_pct")
    fxy_r5 = fxy.get("ret_5d_pct")
    if (fxy_r1 is not None and fxy_r1 >= 1.0) or (fxy_r5 is not None and fxy_r5 >= 2.0):
        divs.append({
            "kind": "YEN_CARRY_UNWIND_LIVE",
            "detail": (
                f"FXY 1D {fxy_r1 if fxy_r1 is not None else 'NA'}% / 5D {fxy_r5 if fxy_r5 is not None else 'NA'}% — "
                "live Yen strength warns of cross-asset deleveraging before FRED DEXJPUS updates"
            ),
        })

    # 9. Narrow mega-cap rally vs weak breadth
    rsp_spy = ratios.get("RSP_SPY", {}).get("chg_5d_pct")
    iwm_qqq = ratios.get("IWM_QQQ", {}).get("chg_5d_pct")
    if qqq_r5 is not None and qqq_r5 >= 3.0 and (
        (rsp_spy is not None and rsp_spy <= -1.0)
        or (iwm_qqq is not None and iwm_qqq <= -2.0)
    ):
        divs.append({
            "kind": "NARROW_RALLY_BREADTH",
            "detail": (
                f"QQQ 5D {qqq_r5:+.2f}% but RSP/SPY 5D {rsp_spy if rsp_spy is not None else 'NA'}% "
                f"and IWM/QQQ 5D {iwm_qqq if iwm_qqq is not None else 'NA'}% — rally is mega-cap hiding, not risk-on repair"
            ),
        })

    # 10. Rate velocity vs rate level
    for sid in ("DGS10", "DFII10"):
        vel = indicators.get(f"{sid}_VELOCITY", {})
        z = vel.get("zscore_60d_of_5d_chg")
        if z is not None and abs(z) >= 2.0:
            divs.append({
                "kind": "RATE_VELOCITY_SHOCK",
                "detail": (
                    f"{sid} 5D change {vel.get('chg_5d_bps'):+.1f} bps, Z60 {z:+.2f}, "
                    f"percentile {vel.get('pctile_available_pct')}% — speed, not level, is the equity risk"
                ),
            })

    return divs


def _clip(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def compute_regime_matrix(
    indicators: dict[str, Any], alpaca: dict[str, Any], today: datetime | None = None
) -> dict[str, Any]:
    """Continuous three-axis regime (v3.2) with stale-input gates.

    Axes run -2..+2: positive = supportive growth / ample liquidity / easing duration;
    negative = contraction / tightening / rate pressure.
    """
    d10_wow = indicators.get("DGS10", {}).get("wow_delta")
    hy_wow = indicators.get("HY_CREDIT_SPREAD", {}).get("wow_delta_bps")
    net_liq_info = indicators.get("FED_NET_LIQUIDITY", {})
    net_liq_wow = net_liq_info.get("wow_delta_bn")
    net_liq_age = _age_days(net_liq_info.get("latest_date"), today)
    net_liq_used = net_liq_wow is not None and net_liq_age is not None and net_liq_age <= WEEKLY_SERIES_MAX_AGE_DAYS
    sofr_info = indicators.get("SOFR_IORB_SPREAD", {})
    sofr_spread = sofr_info.get("spread_bps")
    sofr_age = _age_days(sofr_info.get("latest_date"), today)
    sofr_used = sofr_spread is not None and sofr_age is not None and sofr_age <= DAILY_SERIES_MAX_AGE_DAYS
    rrp_exhausted = indicators.get("RRP_BUFFER_STATUS", {}).get("status") == "EXHAUSTED"
    reserves_tight = indicators.get("BANK_RESERVES_STATUS", {}).get("status") == "TIGHT"
    cper_gld_5d = alpaca.get("ratios", {}).get("CPER_GLD", {}).get("chg_5d_pct")
    hyg_ief_5d = alpaca.get("ratios", {}).get("HYG_IEF", {}).get("chg_5d_pct")
    iwm_qqq_5d = alpaca.get("ratios", {}).get("IWM_QQQ", {}).get("chg_5d_pct")
    uup_5d = alpaca.get("tickers", {}).get("UUP", {}).get("ret_5d_pct")
    tlt_5d = alpaca.get("tickers", {}).get("TLT", {}).get("ret_5d_pct")
    tlt_rv = alpaca.get("tickers", {}).get("TLT", {}).get("rv_21d_ann_pct")
    curve = indicators.get("T10Y2Y", {}).get("latest_value")
    d10_vel = indicators.get("DGS10_VELOCITY", {})

    growth_parts: list[float] = []
    if cper_gld_5d is not None:
        growth_parts.append(_clip(cper_gld_5d / 3.0, -1.2, 1.2))
    if hyg_ief_5d is not None:
        growth_parts.append(_clip(hyg_ief_5d / 1.5, -1.2, 1.2))
    if iwm_qqq_5d is not None:
        growth_parts.append(_clip(iwm_qqq_5d / 3.0, -1.2, 1.2))
    growth_score = round(sum(growth_parts) / len(growth_parts), 2) if growth_parts else 0.0

    liq_parts: list[float] = []
    if net_liq_used:
        # Carried-forward weekly print gets half weight: no new information, no full vote.
        factor = 1.0 if net_liq_info.get("is_fresh") else 0.5
        liq_parts.append(_clip(net_liq_wow / 60.0, -1.5, 1.5) * factor)
    if sofr_used:
        factor = 1.0 if sofr_info.get("is_fresh") else 0.6
        liq_parts.append(_clip(-sofr_spread / 10.0, -1.5, 0.5) * factor)
    if rrp_exhausted:
        liq_parts.append(-0.5)
    if reserves_tight:
        liq_parts.append(-0.25 if indicators.get("BANK_RESERVES_STATUS", {}).get("is_fresh") is False else -0.5)
    if uup_5d is not None:
        liq_parts.append(_clip(-uup_5d / 2.0, -1.0, 1.0))
    liquidity_score = round(sum(liq_parts) / len(liq_parts), 2) if liq_parts else 0.0

    duration_parts: list[float] = []
    d10_5d_bps = d10_vel.get("chg_5d_bps")
    if d10_5d_bps is not None:
        # Yields UP -> negative duration_score (rate pressure); Yields DOWN -> positive (easing)
        duration_parts.append(_clip(-d10_5d_bps / 25.0, -1.5, 1.5))
    if curve is not None:
        # Bear steepening (long yields surging) is NOT easing; only treat steeper curve as supportive when 10Y isn't spiking.
        if d10_5d_bps is not None and d10_5d_bps >= 10.0:
            duration_parts.append(_clip(-abs(curve - 0.20) / 0.30, -1.0, 0.0))
        else:
            duration_parts.append(_clip((curve - 0.20) / 0.30, -1.2, 1.2))
    if tlt_5d is not None:
        # TLT UP (yields DOWN) -> positive duration_score; TLT DOWN -> negative
        duration_parts.append(_clip(tlt_5d / 3.0, -1.2, 1.2))
    if tlt_rv is not None and tlt_rv >= 18.0:
        duration_parts.append(-0.4)
    duration_score = round(sum(duration_parts) / len(duration_parts), 2) if duration_parts else 0.0

    def _clip2(x: float) -> float:
        return round(_clip(x, -2.0, 2.0), 2)

    growth_score, liquidity_score, duration_score = (
        _clip2(growth_score), _clip2(liquidity_score), _clip2(duration_score)
    )

    credit_widening = (hy_wow is not None and hy_wow >= 15.0) or (
        hyg_ief_5d is not None and hyg_ief_5d <= -0.8
    )

    # v7.0 fix: positive duration_score = yields FALLING (TLT UP); negative duration_score = yields RISING (TLT DOWN).
    if liquidity_score <= -0.8 and growth_score <= -0.4:
        regime = "LIQUIDITY_AND_CREDIT_SQUEEZE"
        meaning = "流動性收縮疊加信用定價惡化：高 Beta（IQQ/NVDA/BTC）與授信（SOFI）雙重承壓，優先守住現金與風險紀律。"
    elif duration_score >= 0.8 and (growth_score <= -0.3 or credit_widening):
        regime = "RECESSION_FLIGHT_TO_SAFETY"
        meaning = "衰退避險型利率下行：長債殖利率走低但信用利差走闊或成長軸轉弱，並非成長股順風，對 SOFI 尤為不利。"
    elif duration_score >= 0.8 and growth_score > -0.3:
        regime = "GOLDILOCKS_EASING"
        meaning = "溫和寬鬆順風：長端利率下行且信用與成長軸穩定，有利估值修復。"
    elif duration_score <= -0.8:
        regime = "REFLATION_OR_FISCAL_PRESSURE"
        meaning = "長端利率上行擠壓：折現率墊高，壓抑高估值成長股與黃金機會成本。"
    elif liquidity_score <= -0.8:
        regime = "LIQUIDITY_AIR_POCKET"
        meaning = "流動性空窗期：資金緩衝見底且財政部抽水或回購吃緊，價格對拋壓敏感度非線性放大。"
    else:
        regime = "NEUTRAL_TRANSITION"
        meaning = "宏觀暫處區間過渡，勝負由個股基本面與 AI 產業催化主導。"

    disagreement = (
        (growth_score >= 0.5 and liquidity_score <= -0.8)
        or (growth_score <= -0.5 and liquidity_score >= 0.8)
        or (duration_score <= -0.8 and growth_score <= -0.5)
    )
    confidence = round(
        min(1.0, (abs(growth_score) + abs(liquidity_score) + abs(duration_score)) / 6.0),
        2,
    )

    return {
        "regime": regime,
        "meaning": meaning,
        "axis_scores": {
            "growth_cycle": growth_score,
            "liquidity_plumbing": liquidity_score,
            "duration_rates": duration_score,
        },
        "confidence": confidence,
        "disagreement_flag": disagreement,
        "inputs": {
            "dgs10_wow_bps": d10_wow,
            "dgs10_5d_chg_bps": d10_vel.get("chg_5d_bps"),
            "hy_wow_bps": hy_wow,
            "net_liq_wow_bn": net_liq_wow,
            "net_liq_age_days": net_liq_age,
            "net_liq_used_in_regime": net_liq_used,
            "sofr_iorb_bps": sofr_spread,
            "sofr_age_days": sofr_age,
            "sofr_used_in_regime": sofr_used,
            "cper_gld_5d_pct": cper_gld_5d,
            "hyg_ief_5d_pct": hyg_ief_5d,
            "iwm_qqq_5d_pct": iwm_qqq_5d,
            "uup_5d_pct": uup_5d,
            "tlt_5d_pct": tlt_5d,
            "tlt_rv21_pct": tlt_rv,
        },
    }


def validate_farside_rows(flows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    validated: list[dict[str, Any]] = []
    for raw in flows:
        row = dict(raw)
        total_raw = row.get("total_m")
        reasons: list[str] = []
        total: float | None = None
        if total_raw is None or str(total_raw).strip() == "":
            reasons.append("rightmost grand total missing")
        else:
            try:
                total = float(total_raw)
            except (TypeError, ValueError):
                reasons.append("non-numeric rightmost grand total")
        present = [k for k in FARSIDE_FUND_KEYS if row.get(k) is not None]
        if "ibit_m" not in present:
            reasons.append("IBIT cell missing")
        fund_sum = 0.0
        for k in present:
            try:
                fund_sum += float(row[k])
            except (TypeError, ValueError):
                reasons.append(f"non-numeric {k}")
        if present and total is not None and abs(fund_sum - total) >= FARSIDE_SUM_TOLERANCE_M:
            reasons.append(f"fund sum {fund_sum:+.1f}M != total {total:+.1f}M")
        if total is None:
            total = fund_sum
        row["total_m"] = round(total, 1)
        row["fund_columns_present"] = len(present)
        row["fund_sum_m"] = round(fund_sum, 1)
        row["validation_status"] = "PROVISIONAL" if reasons else "VERIFIED"
        row["validation_reasons"] = reasons
        validated.append(row)
    return validated


def compute_trigger_distances_and_vetoes(
    indicators: dict[str, Any],
    btc_summary: dict[str, Any] | None,
    alpaca: dict[str, Any],
    config: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    rows: list[dict[str, Any]] = []
    vetoes: list[dict[str, str]] = []

    # 1. BTC ETF flow — strictly use verified_3d_m so provisional rows NEVER pollute action table
    btc_cfg = config.get("btc_etf_flow", {})
    if btc_summary:
        v3d = btc_summary.get("verified_3d_m")
        threshold = float(btc_cfg.get("threshold_m", -100.0))
        if v3d is not None:
            gap = round(v3d - threshold, 1)
            rows.append({
                "rule": btc_cfg.get("rule", "BTC 止血加倉條件（僅計已驗證）"),
                "holdings": "BTC",
                "current": f"已驗證 3 日 {v3d:+.1f}M",
                "threshold": f">{threshold:+.0f}M 或連 2 日已驗證轉正",
                "distance_status": "MET" if v3d >= threshold else f"距門檻 {gap:+.1f}M（維持不動）",
            })
        if btc_summary.get("validation_status") != "VERIFIED":
            vetoes.append({
                "code": "VETO_BTC_PROVISIONAL",
                "scope": "BTC",
                "reason": "最新 Farside 欄位未驗證（PROVISIONAL），禁止依據該日數據做出止血或加倉結論。",
            })

    # 2. Growth redlines (10Y & 2s10s)
    growth = config.get("growth_stop", {})
    d10 = indicators.get("DGS10", {}).get("latest_value")
    curve = indicators.get("T10Y2Y", {}).get("latest_value")
    if d10 is not None:
        ceiling = float(growth.get("dgs10_ceiling_pct", 5.05))
        gap = round((ceiling - d10) * 100.0, 1)
        breached = d10 > ceiling
        rows.append({
            "rule": "成長股停買紅線（10Y 上緣）",
            "holdings": "IQQ / NVDA",
            "current": f"{d10:.2f}%",
            "threshold": f"> {ceiling:.2f}%",
            "distance_status": "🛑 已觸發" if breached else f"距 {gap:+.1f} bps",
        })
        if breached:
            vetoes.append({"code": "VETO_DGS10_CEILING", "scope": "IQQ / NVDA", "reason": f"10Y {d10:.2f}% 突破 {ceiling:.2f}% 紅線"})

    if curve is not None:
        floor = float(growth.get("t10y2y_floor_pct", 0.20))
        gap = round((curve - floor) * 100.0, 1)
        breached = curve < floor
        warn = (not breached) and (gap <= 5.0)
        rows.append({
            "rule": "成長股停買紅線（2s10s 下緣）",
            "holdings": "IQQ / NVDA",
            "current": f"{curve:.2f}%",
            "threshold": f"< {floor:.2f}%",
            "distance_status": "🛑 已觸發" if breached else (f"距 {gap:+.1f} bps ⚠️ 貼近警戒" if warn else f"距 {gap:+.1f} bps"),
        })
        if breached:
            vetoes.append({"code": "VETO_CURVE_FLOOR", "scope": "IQQ / NVDA", "reason": f"2s10s {curve:.2f}% 跌破 {floor:.2f}% 下緣"})

    # 3. SOFI credit & curve check
    sofi = config.get("sofi_tailwind", {})
    hy_val = indicators.get("HY_CREDIT_SPREAD", {}).get("latest_value_pct")
    if curve is not None:
        target = float(sofi.get("t10y2y_target_pct", 0.35))
        gap = round((target - curve) * 100.0, 1)
        rows.append({
            "rule": sofi.get("rule", "金融利差順風線"),
            "holdings": "SOFI",
            "current": f"{curve:.2f}%",
            "threshold": f"> {target:.2f}%",
            "distance_status": "MET" if curve > target else f"尚差 {gap:+.1f} bps",
        })
    if hy_val is not None:
        hy_ceil = float(sofi.get("hy_ceiling_pct", 4.00))
        gap_hy = round((hy_ceil - hy_val) * 100.0, 1)
        breached = hy_val > hy_ceil
        rows.append({
            "rule": "信用風險防線（HY 利差）",
            "holdings": "SOFI / IQQ / BTC",
            "current": f"{hy_val:.2f}%",
            "threshold": f"> {hy_ceil:.2f}%",
            "distance_status": "🛑 已觸發" if breached else (f"距 {gap_hy:+.1f} bps ⚠️ 偏緊" if gap_hy <= 25.0 else f"距 {gap_hy:+.1f} bps"),
        })
        if breached:
            vetoes.append({"code": "VETO_HY_STRESS", "scope": "SOFI / BTC", "reason": f"高收益債利差 {hy_val:.2f}% 突破 {hy_ceil:.2f}% 防線"})

    # 4. Repo stress (SOFR - IORB)
    sofr_info = indicators.get("SOFR_IORB_SPREAD", {})
    sofr_age = _age_days(sofr_info.get("latest_date"))
    if (
        sofr_info.get("spread_bps") is not None
        and sofr_age is not None
        and sofr_age <= DAILY_SERIES_MAX_AGE_DAYS
    ):
        sp = sofr_info["spread_bps"]
        lim = float(config.get("repo_stress", {}).get("threshold_bps", SOFR_IORB_ALERT_BPS))
        breached = sp >= lim
        rows.append({
            "rule": "回購流動性警戒（SOFR − IORB）",
            "holdings": "SGOV / BTC / IQQ",
            "current": f"{sp:+.1f} bps",
            "threshold": f">= +{lim:.0f} bps",
            "distance_status": "🛑 已觸發（回購缺水）" if breached else f"距 {lim - sp:+.1f} bps",
        })
        if breached:
            vetoes.append({"code": "VETO_REPO_STRESS", "scope": "ALL_RISK", "reason": f"SOFR − IORB 達 {sp:+.1f} bps，貨幣市場出現資金擠壓"})

    # 5. Front-end pricing gap
    gap_info = indicators.get("FED_FUNDS_UPPER_GAP", {})
    gap_age = _age_days(gap_info.get("latest_date"))
    if (
        gap_info.get("gap_bps") is not None
        and gap_age is not None
        and gap_age <= DAILY_SERIES_MAX_AGE_DAYS
    ):
        g = gap_info["gap_bps"]
        lim = float(gap_info.get("alert_threshold_bps", FRONT_END_GAP_ALERT_BPS))
        rows.append({
            "rule": "短端定價異常（需 Why-Chain）",
            "holdings": "SGOV / SOFI / IQQ",
            "current": f"DGS3MO − DFEDTARU = {g:+.1f} bps",
            "threshold": f"> +{lim:.0f} bps",
            "distance_status": "已觸發" if g > lim else f"距 {g - lim:+.1f} bps",
        })

    # 6. Alpaca price discipline veto — ONLY downside breakdowns trigger VETO_BREAKDOWN_*
    # Upward high-volume breakouts/reclaims are momentum signals, NOT breakdown vetoes.
    for alert in alpaca.get("price_alerts", []):
        sym = alert.split()[0]
        low = alert.lower()
        is_upward_breakout = ("breakout" in low or "reclaim" in low) and ("breakdown" not in low)
        if is_upward_breakout:
            rows.append({
                "rule": f"放量突破動能提醒（非破位 Veto）",
                "holdings": sym,
                "current": alert,
                "threshold": "20D 均線上方放量突破",
                "distance_status": "🚀 突破觀察（勿追高）",
            })
            continue
        vetoes.append({
            "code": f"VETO_BREAKDOWN_{sym}",
            "scope": sym,
            "reason": alert,
        })

    return rows, vetoes


def extract_leakable_thresholds(trigger_distances: list[dict[str, Any]]) -> list[str]:
    found: list[str] = []
    for row in trigger_distances:
        for match in re.findall(r"\d+(?:\.\d+)?%", str(row.get("threshold", ""))):
            if match not in found:
                found.append(match)
    return found


def build_price_pain_hook(
    alpaca: dict[str, Any],
    divergences: list[dict[str, Any]],
) -> dict[str, Any]:
    """v3.0.3: turn Alpaca price damage into B/C pain material.

    Priority: BTC/USD, NVDA, QQQ, GLD. If every ticker was already consumed by a prior
    run, still return the current 60D drawdown / RV21 / hedge-erosion snapshot as
    CONTEXT_ONLY. The writer may quote "currently down X% from the high" as account
    context, but must NOT describe it as a fresh single-day move.
    """
    tickers = (alpaca or {}).get("tickers") or {}
    hook: dict[str, Any] = {
        "available": False,
        "freshness": "NONE",
        "is_today_move_allowed": False,
        "primary": None,
        "supporting": [],
        "stale_only": [],
        "candidates": [],
        "context_candidates": [],
        "fallback": (
            "打開帳戶還是會痛，但今天沒有新的單日暴跌可以講，別硬編一個。"
        ),
        "note": (
            "Tone-only material. Never copy verbatim. For CONTEXT_ONLY, only use "
            "current drawdown/RV/hedge snapshot as background, never as today's move."
        ),
    }

    hedge_erosion = any(
        str(d.get("kind", "")) == "GLD_HEDGE_EROSION" for d in (divergences or [])
    )
    btc_absorption = any(
        str(d.get("kind", "")) == "BTC_OFFSHORE_ABSORPTION" for d in (divergences or [])
    )

    priority = (
        ("BTC/USD", "BTC"),
        ("NVDA", "NVDA"),
        ("QQQ", "納指"),
        ("GLD", "黃金"),
    )

    for sym, label in priority:
        t = tickers.get(sym)
        if not t:
            continue

        is_fresh = bool(t.get("is_fresh", True))
        if not is_fresh:
            hook["stale_only"].append(sym)

        def _as_float(value: Any) -> float | None:
            try:
                if value is None:
                    return None
                return float(value)
            except (TypeError, ValueError):
                return None

        context_parts: list[str] = []
        fresh_parts: list[str] = []

        dd = _as_float(t.get("drawdown_60d_pct"))
        if dd is not None and dd <= -5.0:
            context_parts.append(f"目前從 60 日高點回撤 {dd:.1f}%")

        rv = _as_float(t.get("rv_21d_ann_pct"))
        if rv is not None and rv >= 40.0:
            context_parts.append(f"21 日年化晃動仍達 {rv:.0f}%")

        if sym == "GLD" and hedge_erosion:
            context_parts.append("連拿來壓驚的黃金都跟納指一起晃")
        if sym == "BTC/USD" and btc_absorption:
            context_parts.append("資金流和價格往不同方向走")

        if is_fresh:
            r1 = _as_float(t.get("ret_1d_pct"))
            if r1 is not None and abs(r1) >= 2.5:
                fresh_parts.append(f"單日 {r1:+.1f}%")

            r5 = _as_float(t.get("ret_5d_pct"))
            if r5 is not None and abs(r5) >= 4.0:
                fresh_parts.append(f"五天 {r5:+.1f}%")

        if is_fresh and (fresh_parts or context_parts):
            pain = f"我盯著{label}，{'，'.join(context_parts + fresh_parts)}。"
            hook["candidates"].append({
                "symbol": sym,
                "label": label,
                "pain": pain,
                "latest_date": t.get("latest_date"),
                "max_1d_drop_15d": t.get("max_1d_drop_15d"),
                "max_1d_jump_15d": t.get("max_1d_jump_15d"),
            })
        elif context_parts:
            hook["context_candidates"].append({
                "symbol": sym,
                "label": label,
                "pain": f"{label}{'，'.join(context_parts)}。",
                "latest_date": t.get("latest_date"),
            })

    if hook["candidates"]:
        hook["available"] = True
        hook["freshness"] = "FRESH"
        hook["is_today_move_allowed"] = True
        hook["primary"] = hook["candidates"][0]["pain"]
        hook["supporting"] = [c["pain"] for c in hook["candidates"][1:3]]
    elif hook["context_candidates"]:
        hook["available"] = True
        hook["freshness"] = "CONTEXT_ONLY"
        hook["primary"] = hook["context_candidates"][0]["pain"]
        hook["supporting"] = [c["pain"] for c in hook["context_candidates"][1:3]]

    # v3.0.4: grounded 15D extremes so B/C never quote chat-memory numbers.
    hook["prior_extremes"] = {
        c["symbol"]: {
            "max_1d_drop_15d": c.get("max_1d_drop_15d"),
            "max_1d_jump_15d": c.get("max_1d_jump_15d"),
        }
        for c in (hook["candidates"] + hook["context_candidates"])
        if c.get("max_1d_drop_15d") or c.get("max_1d_jump_15d")
    }

    return hook


def build_viral_hooks(
    alpaca: dict[str, Any],
    btc_summary: dict[str, Any] | None,
    new_signals: list[dict[str, Any]],
    holdings_attribution: dict[str, Any] | None = None,
    world_situation: dict[str, Any] | None = None,
    alpaca_news: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """v7.2 Social Media Viral Debate Hook Miner (strictly grounded in live API facts).

    Replaces dry bond/rate/plumbing recaps with high-engagement debate topics:
      1. WASHINGTON_VS_NVDA_CHOKE — US export controls / antitrust timing vs NVDA idiosyncratic plunge
      2. AI_BUBBLE_OR_ROTATION — GPU hype cracking while cybersecurity/power bottlenecks surge
      3. WALL_STREET_BTC_LIQUIDATION — Institutional ETF dump (e.g. BlackRock IBIT) vs retail pain
      4. AGI_SHADOW_ARMS_RACE — Active CISA exploits + autonomous agent breakthroughs
      5. FED_HIKE_SHOCK_TRAP — Only when Polymarket prices a dramatic non-consensus shock (>=85% hike)
    """
    hooks: list[dict[str, Any]] = []
    tickers = (alpaca or {}).get("tickers") or {}
    ha_holdings = (holdings_attribution or {}).get("holdings") or {}
    news = list(alpaca_news or [])

    def _f(v: Any) -> float | None:
        try:
            return None if v is None else float(v)
        except (TypeError, ValueError):
            return None

    nvda = tickers.get("NVDA") or {}
    nvda_r1 = _f(nvda.get("ret_1d_pct"))
    nvda_r5 = _f(nvda.get("ret_5d_pct"))
    nvda_dd = _f(nvda.get("drawdown_60d_pct"))
    nvda_ha = (ha_holdings.get("NVDA") or {}).get("attribution") or {}
    nvda_idio5 = _f(((nvda_ha.get("decomp_5d") or {}).get("contributions_pct") or {}).get("idiosyncratic"))
    nvda_idio20 = _f(((nvda_ha.get("decomp_20d") or {}).get("contributions_pct") or {}).get("idiosyncratic"))

    nvda_reg_news = [
        str(n.get("headline") or "")
        for n in news
        if (
            "NVDA" in [str(s).upper() for s in (n.get("symbols") or [])]
            or "nvidia" in str(n.get("headline") or "").lower()
        )
        and re.search(r"export|rule|antitrust|mellanox|china|doj|ban|probe|tariff|restrict|investigat", str(n.get("headline") or ""), re.I)
    ]

    # 1. Washington vs Nvidia geopolitical/antitrust intrigue
    if nvda_reg_news or (nvda_r1 is not None and nvda_r1 <= -4.0) or (nvda_idio5 is not None and nvda_idio5 <= -5.0):
        facts = []
        if nvda_r1 is not None:
            facts.append(f"Nvidia 單日下跌 {abs(nvda_r1):.1f}%" if nvda_r1 < 0 else f"Nvidia 單日上漲 {nvda_r1:.1f}%")
        if nvda_idio20 is not None and nvda_idio20 <= -8.0:
            facts.append(f"扣掉大盤和半導體板塊的影響，過去 20 天自己還多跌了約 {abs(nvda_idio20):.0f}%")
        elif nvda_idio5 is not None and nvda_idio5 <= -4.0:
            facts.append(f"扣掉大盤和板塊的影響，這 5 天自身還多跌了約 {abs(nvda_idio5):.0f}%")
        elif nvda_dd is not None and nvda_dd <= -15.0:
            facts.append(f"距離 60 日高點已回撤 {abs(nvda_dd):.0f}%")
        # Translate raw English headlines into neutral, accurately attributed Chinese event facts
        reg_blob = " ".join(nvda_reg_news).lower()
        has_export = bool(re.search(r"export|restrict|\bban\b", reg_blob))
        has_mellanox = "mellanox" in reg_blob
        has_antitrust = bool(re.search(r"antitrust|probe|investigat|\bdoj\b", reg_blob))
        reg_events = []
        if has_export:
            reg_events.append("美國新的晶片出口規則")
        if has_mellanox:
            # Mellanox approval conditions were imposed by China's market regulator in 2020, NOT Washington
            reg_events.append("Mellanox 收購案當年在中國過關時附帶的條件被重新翻出")
        if has_antitrust and not has_mellanox:
            reg_events.append("新的反壟斷審查消息")
        if reg_events:
            facts.append("同一時間接連傳出" + "，以及".join(reg_events))

        if has_export and has_mellanox:
            topic = "Nvidia 是不是已經被夾在中美之間當籌碼"
            question = (
                "一邊是美國新的出口規則，一邊是 Mellanox 舊案在中國的審批條件被翻出，"
                "Nvidia 跌的到底是估值，還是它已經變成中美兩邊喊價的籌碼？"
            )
        else:
            topic = "Nvidia 跌的是估值，還是政治風險"
            question = "Nvidia 這波跌幅遠超同業，市場在定價的到底是估值過高，還是越來越難預測的政策風險？"
        hooks.append({
            "id": "WASHINGTON_VS_NVDA_CHOKE",
            "score": 98 if (nvda_reg_news or (nvda_r1 is not None and nvda_r1 <= -5.0)) else 86,
            "topic": topic,
            "facts": facts,
            "debate_question": question,
            "news_anchors": nvda_reg_news[:2],
        })

    # 2. AI Bubble Debate: GPU Hype Cracking vs Physical Security / Power Tollbooths Surging
    cibr = tickers.get("CIBR") or {}
    cibr_r5 = _f(cibr.get("ret_5d_pct"))
    cibr_r1 = _f(cibr.get("ret_1d_pct"))
    grid = tickers.get("GRID") or {}
    grid_r5 = _f(grid.get("ret_5d_pct"))
    cisa_hits = [
        str(s.get("title") or "")
        for s in (new_signals or [])
        if "cisa" in str(s.get("source") or "").lower() or "cve-" in str(s.get("title") or "").lower()
    ]
    if (
        (nvda_r1 is not None and nvda_r1 <= -3.0 and cibr_r5 is not None and cibr_r5 >= 5.0)
        or (cibr_r5 is not None and cibr_r5 >= 8.0)
        or (grid_r5 is not None and grid_r5 >= 6.0)
    ):
        facts = []
        if nvda_r1 is not None:
            facts.append(f"Nvidia 單日重摔 {nvda_r1:+.1f}%")
        if cibr_r5 is not None:
            facts.append(f"資安板塊這 5 天卻逆勢大漲 {cibr_r5:+.1f}%")
        if grid_r5 is not None and grid_r5 >= 4.0:
            facts.append(f"電力電網板塊 5 天飆漲 {grid_r5:+.1f}%")
        if cisa_hits:
            facts.append("美國網安局同期又新增已遭利用的高危漏洞")
        hooks.append({
            "id": "AI_BUBBLE_OR_ROTATION",
            "score": 95 if (nvda_r1 is not None and nvda_r1 <= -4.0 and cibr_r5 is not None and cibr_r5 >= 8.0) else 84,
            "topic": "AI 泡沫到底破了沒，還是熱錢偷跑去收過路費",
            "facts": facts,
            "debate_question": (
                "如果 AI 泡沫真的破了，資金應該全面撤出，"
                "為什麼同一時間資安和電力反而有人買？這是泡沫破裂，還是資金在 AI 內部換位置？"
            ),
            "news_anchors": cisa_hits[:2],
        })

    # 3. Wall Street BTC ETF Institutional Dump / Capitulation
    btc = tickers.get("BTC/USD") or {}
    btc_r5 = _f(btc.get("ret_5d_pct"))
    ibit_m = _f(((btc_summary or {}).get("details") or {}).get("ibit_m"))
    v3d = _f((btc_summary or {}).get("verified_3d_m"))
    if (v3d is not None and v3d <= -500.0) or (btc_r5 is not None and btc_r5 <= -10.0):
        facts = []
        if ibit_m is not None and ibit_m <= -150.0:
            # ETF outflow = investor redemptions, NOT the issuer choosing to dump
            facts.append(f"BlackRock 旗下的 IBIT 單日遭贖回約 {abs(ibit_m) / 100.0:.1f} 億美元")
        if v3d is not None and v3d <= -300.0:
            facts.append(f"美國 BTC 現貨 ETF 三天累計淨流出約 {abs(v3d) / 100.0:.1f} 億美元")
        if btc_r5 is not None:
            facts.append(f"BTC 五天下跌 {abs(btc_r5):.0f}%")
        hooks.append({
            "id": "WALL_STREET_BTC_LIQUIDATION",
            "score": 92 if (v3d is not None and v3d <= -800.0) else 82,
            "topic": "華爾街把 BTC 帶進主流，現在也帶頭離場",
            "facts": facts,
            "debate_question": (
                "當初讓 BTC 走進一般人帳戶的是華爾街的 ETF，現在帶頭撤的也是這批資金，"
                "這是信仰退潮，還是機構資金本來就只是過客？"
            ),
            "news_anchors": [],
        })

    # 4. Non-consensus Polymarket shock (ONLY extreme >=85% hike surprise, framed as debate NOT bond class)
    ws_tracks = (world_situation or {}).get("tracks") or []
    for tr in ws_tracks:
        for pr in tr.get("top_probabilities") or []:
            title = str(pr.get("title") or "")
            prob = _f(pr.get("prob_pct"))
            if prob is not None and prob >= 85.0 and re.search(r"increase|hike", title, re.I):
                hooks.append({
                    "id": "FED_HIKE_SHOCK_TRAP",
                    "score": 80,
                    "topic": "科技跟幣圈都在流血，預測市場卻押注 96% 還要升息",
                    "facts": [f"預測市場押注下次會議升息的機率高達 {prob:.0f}%"],
                    "debate_question": (
                        "科技股和 BTC 都跌成這樣了，賭盤卻用超過九成機率押注還要硬升息，"
                        "到底是市場集體瘋了，還是華府打算用緊縮強行戳破 AI 泡沫？"
                    ),
                    "news_anchors": [],
                })
                break

    hooks.sort(key=lambda h: h["score"], reverse=True)
    return hooks


def compute_bc_angle(
    alerts: list[str],
    indicators: dict[str, Any],
    btc_summary: dict[str, Any] | None,
    alpaca: dict[str, Any],
    divergences: list[dict[str, Any]],
    new_signals: list[dict[str, Any]],
    trigger_distances: list[dict[str, Any]],
    holdings_attribution: dict[str, Any] | None = None,
    world_situation: dict[str, Any] | None = None,
    alpaca_news: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    v7.2 Viral-Debate-First B/C Router:
    - Prioritizes high-engagement hot-topic market debates (AI Bubble, Washington vs Nvidia
      export/antitrust intrigue, Wall Street BTC ETF dump) over dry interest-rate / plumbing recaps.
    - Rate/bond plumbing stats (RRP, SOFR, TGA, HY) NEVER hijack the social post headline
      when an active tech/geopolitical/crypto narrative exists.
    """
    viral_hooks = build_viral_hooks(
        alpaca=alpaca,
        btc_summary=btc_summary,
        new_signals=new_signals,
        holdings_attribution=holdings_attribution,
        world_situation=world_situation,
        alpaca_news=alpaca_news,
    )

    fresh_shocks: list[str] = []

    if (
        btc_summary
        and btc_summary.get("validation_status") == "VERIFIED"
        and btc_summary.get("verified_3d_m") is not None
        and abs(float(btc_summary["verified_3d_m"])) >= 800.0
    ):
        fresh_shocks.append(
            f"US spot BTC ETF verified 3-day flow {btc_summary['verified_3d_m']:+.1f}M USD"
        )

    for a in alerts:
        if any(k in a for k in ("VIXCLS", "VXNCLS", "DEXJPUS", "high-volume breakdown")):
            fresh_shocks.append(a)

    # Deduplicate shocks
    fresh_shocks = list(dict.fromkeys(fresh_shocks))

    mode = "QUIET_CONTRARIAN"
    intensity = "CALM_CONTRARIAN"
    proof: list[str] = []

    if viral_hooks and viral_hooks[0]["score"] >= 85:
        mode = "VIRAL_DEBATE_HOOK"
        intensity = "HIGH"
        for h in viral_hooks[:2]:
            proof.extend(h.get("facts") or [])
    elif fresh_shocks:
        mode = "MACRO_SHOCK_WARNING"
        intensity = "HIGH"
        proof.extend(fresh_shocks[:2])
    else:
        ranked = sorted(new_signals, key=lambda s: float(s.get("score", 0)), reverse=True)
        for sig in ranked:
            score = float(sig.get("score", 0))
            mech = str(sig.get("mechanism", ""))
            if score >= 9 or (
                score >= 8 and any(t in mech.upper() for t in ("AI_AGENT_TECH", "SECURITY", "POWER_GRID"))
            ):
                mode = "AI_POWER_SHIFT"
                intensity = "SHARP_OPINION"
                proof.append(f"{sig.get('title')} [{sig.get('source')}, {sig.get('published_date')}]")
                if len(proof) >= 2:
                    break

        if mode == "QUIET_CONTRARIAN":
            if divergences:
                proof.append(divergences[0]["detail"])
            if not proof and ranked:
                proof.append(f"{ranked[0].get('title')} [{ranked[0].get('source')}]")
            if not proof and alpaca.get("ratios", {}).get("SMH_IGV"):
                r = alpaca["ratios"]["SMH_IGV"]
                proof.append(f"Chip vs Software 5-day relative shift {r['chg_5d_pct']:+.2f}%")

    pain_hook = build_price_pain_hook(alpaca, divergences)
    lead_angle = viral_hooks[0] if viral_hooks else None

    return {
        "mode": mode,
        "intensity": intensity,
        "lead_angle": lead_angle,
        "viral_hooks": viral_hooks[:3],
        "rate_jargon_ban": True,
        "primary_proof_facts": proof[:4],
        "price_pain_hook": pain_hook,
        "do_not_leak_thresholds": extract_leakable_thresholds(trigger_distances),
        "instruction": {
            "VIRAL_DEBATE_HOOK": (
                "Write Deliverable B as a natural, sharp social media event-discussion post (like a viral Threads / X post), "
                "NOT a market report and NOT fake emotional trader venting. Pick ONE central event from lead_angle "
                "(e.g. Nvidia caught between US export rules and old Mellanox scrutiny, or the AI bubble vs power/security shift), "
                "use at most 1-2 numbers, unpack the deeper political/industry motive in plain human prose, and close with a genuine debate question."
            ),
            "MACRO_SHOCK_WARNING": "Write a calm, sharp social media post unpacking the single biggest institutional move today (e.g. ETF redemptions) and what it reveals about big-money behavior. No fake tantrums, no multi-asset recap.",
            "AI_POWER_SHIFT": "Write an insightful social media discussion post about ONE tech/AI power shift today, unpacking who actually holds leverage and why.",
            "QUIET_CONTRARIAN": "Write a conversational observation on one overlooked market contradiction today without hyping a crash or listing stats.",
        }[mode],
        "anti_parroting": (
            "NEVER pretend to vent emotions (no 剛打開帳戶, 心臟漏一拍, 摔滑鼠, 手機扣桌上, 縮手不扛單) and NEVER list 4-5 assets like a disguised daily briefing. "
            "Focus Deliverable B on ONE event, write like a thoughtful human starting a discussion on X/Threads, and use <= 3 numbers total."
        ),
    }


def _dynamic_privacy_terms(trigger_config: dict[str, Any] | None) -> list[str]:
    cfg = trigger_config or DEFAULT_TRIGGER_CONFIG
    growth = cfg.get("growth_stop", {})
    sofi = cfg.get("sofi_tailwind", {})
    values = [
        growth.get("dgs10_ceiling_pct"),
        growth.get("t10y2y_floor_pct"),
        sofi.get("t10y2y_target_pct"),
        sofi.get("hy_ceiling_pct"),
    ]
    terms: list[str] = []
    for value in values:
        try:
            term = f"{float(value):.2f}%"
        except (TypeError, ValueError):
            continue
        if term not in terms:
            terms.append(term)
    return terms


def validate_bc_files(
    file_b: Path,
    file_c: Path,
    trigger_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    b_raw = file_b.read_text(encoding="utf-8") if file_b.exists() else ""
    c_raw = file_c.read_text(encoding="utf-8") if file_c.exists() else ""

    headings = [line[2:].strip() for line in b_raw.splitlines() if line.startswith("# ")]
    b_lines = [
        line.strip() for line in b_raw.splitlines()
        if line.strip() and not line.strip().startswith("# ")
    ]
    b_body = "".join(b_lines)
    c_body = c_raw.strip()
    b_chars, c_chars = len(b_body), len(c_body)

    if not (240 <= b_chars <= 650):
        errors.append(f"B character count {b_chars} outside 240-650")
    if c_chars > 280:
        errors.append(f"C character count {c_chars} over hard cap 280")
    elif not (90 <= c_chars <= 220):
        errors.append(f"C character count {c_chars} outside recommended 90-220")

    # Hook punchiness check: first sentence of B should be <= 55 chars
    first_sentence = re.split(r"[。！？]", b_body, maxsplit=1)[0] if b_body else ""
    if len(first_sentence) > 55:
        errors.append(f"B opening sentence too long ({len(first_sentence)} chars > 55); sharpen the hook")

    # v3.0.4: the H1 title must not be recycled as sentence 1.
    if headings and first_sentence.strip():
        h1 = headings[0]
        if (
            first_sentence.strip() == h1
            or (len(h1) >= 8 and first_sentence.strip().startswith(h1))
            or (len(first_sentence.strip()) >= 8 and h1.startswith(first_sentence.strip()))
        ):
            errors.append("B first sentence duplicates the H1 title; open with a lived moment instead")

    jargon = [
        "基點", "bps", "2s10s", "殖利率曲線", "利差走闊", "利差收窄", "政策區間",
        "隔夜附買回", "ON RRP", "實質利率", "隱含通膨", "發債擠壓", "去槓桿",
        "風險權重", "real_share", "SOFR", "IORB", "Z-Score",
    ]
    privacy = [
        "SGOV", "IQQ", "CIBR", "SOFI", "你的持倉", "你的持仓", "停買紅線",
        "漏算", "漏讀", "改寫", "爬蟲", "欄位", "Alpaca",
    ] + _dynamic_privacy_terms(trigger_config)
    cliches = [
        "說白了", "意味著什麼", "這意味著", "本質上", "換句話說", "不可否認",
        "綜上所述", "首先", "其次", "最後", "值得注意的是", "不難發現",
        "讓我們來看看", "在當今", "不僅僅是", "最溫和的一件", "中間那件",
        "最意外的是", "回到早上那條", "把底層數字拆開", "看似平靜",
        "與此同時", "這也說明為什麼", "所以別只看", "歸根結底", "換言之",
        "更早告訴你", "最危險的不是", "你以為的反彈", "還能撐幾次", "你怎麼看",
        "反而更不舒服", "承認自己又被情緒", "少了平常那點安全感",
        "沒有得到底層的確認", "別人想脫手的流動性", "把動作卡在",
        "讓帳戶留在旁邊", "近期平均成本", "差點認錯方向",
        "我需要重新審視自己的判斷",
        # v7.3 Ban fake theatrical AI venting & disguised-recap transitions
        "剛打開帳戶", "剛點開帳戶", "剛開帳戶", "剛把看盤軟體", "剛點開看盤軟體",
        "心臟直接漏一拍", "心臟漏一拍", "心臟漏了一拍", "心跳先撞到喉嚨",
        "差點把滑鼠", "手機扣在桌上", "下單的手縮回來", "下單的手徹底縮回來",
        "氣到去翻帳本", "替華爾街扛單", "替人扛單", "劇本太髒", "背脊發涼",
        "更魔幻的畫面在隔壁", "同時間場外也沒閒著",
    ]
    combined_lower = (b_body + " " + c_body).lower()
    for label, terms in [("jargon", jargon), ("privacy", privacy), ("cliche", cliches)]:
        for term in terms:
            if term.lower() in combined_lower:
                errors.append(f"{label} blacklist hit: {term}")

    # v7.3 Anti-disguised-report guard on B: a social discussion post argues ONE thesis, not a 6-number market roundup
    pct_hits_b = re.findall(r"\d+(?:\.\d+)?%", b_body)
    if len(pct_hits_b) > 3:
        errors.append(
            f"B reads like a disguised market report ({len(pct_hits_b)} percentage stats > 3); keep <=3 numbers and focus on ONE event discussion"
        )

    # v3.0.2 anti-parroting: copied few-shot skeletons are forbidden
    parrot_patterns = [
        "那指一天彈了快",
        "底下的水還在往外抽",
        "市場原本拿來吸震的閒錢幾乎歸零",
        "連黃金都開始跟科技股同漲同跌",
        "先別急著喊見底",
        "接下來一週很簡單",
        "我差點在反彈前一天認賠",
        "我盯著加密貨幣從高點掉了",
        "科技指數一天彈了",
        "我把這兩筆帳擺在一起看",
        "只讓帳戶留在旁邊",
        "睡天橋",
        "先去超商蹲打折麵包",
        "先把雙手綁起來啃吐司",
    ]
    for label, text in [("B", b_body), ("C", c_body)]:
        hits = [p for p in parrot_patterns if p in text]
        if hits:
            errors.append(f"{label} few-shot parroting detected: {hits}")

    # v3.0.1 anti-AI-ism checks
    ai_pattern = r"不是.{1,24}而是|不會是.{1,24}而是"
    for label, text, limit in [("B", b_body, 1), ("C", c_body, 0)]:
        hits = re.findall(ai_pattern, text)
        if len(hits) > limit:
            errors.append(f"{label} AI-ism overuse: 不是...而是... ({len(hits)} hits, limit {limit})")

    metaphors = ["地板", "蓄水池", "減震墊", "安全氣囊", "氧氣", "飛刀", "降落傘", "海嘯"]
    for label, text in [("B", b_body), ("C", c_body)]:
        hits = [m for m in metaphors if m in text]
        if len(hits) > 2:
            errors.append(f"{label} Metaphor salad detected: {hits}")

    # v7.2 Rate-boilerplate guard: social media B/C must NOT turn into a dry bond/interest-rate report
    rate_filler = [
        "借款成本", "財政部搬走", "財政部抽走", "吸閒錢", "隔夜拆款",
        "央行資產負債表", "美債殖利率", "十年期美債", "兩年期美債", "利率曲線",
    ]
    viral_anchors = [
        "AI", "NVDA", "Nvidia", "輝達", "晶片", "泡沫", "華府", "美國政府",
        "出口", "反壟斷", "巨頭", "資安", "電力", "BTC", "比特幣", "華爾街",
        "機構", "BlackRock", "貝萊德", "IBIT", "算力", "機器人", "陰謀", "洗盤",
    ]
    for label, text in [("B", b_body), ("C", c_body)]:
        rate_hits = [w for w in rate_filler if w in text]
        has_viral = any(a.lower() in text.lower() for a in viral_anchors)
        if len(rate_hits) >= 2 or (len(rate_hits) >= 1 and not has_viral):
            errors.append(
                f"{label} rate/macro boilerplate overload ({rate_hits}); lead with a viral AI/Nvidia/geopolitical/crypto debate hook instead"
            )

    # Accidental English leak check (e.g. 'already', 'step', 'wow')
    allowed_lower = {w.lower() for w in ALLOWED_ENGLISH_IN_BC}
    for label, text in [("B", b_body), ("C", c_body)]:
        for word in re.findall(r"\b[A-Za-z]{3,}\b", text):
            if word.lower() not in allowed_lower:
                errors.append(f"{label} unexpected English word leak: {word}")

    banned_punct = ["：", "—", '"', "“", "”"]
    for label, text in [("B", b_body), ("C", c_body)]:
        for ch in banned_punct:
            if ch in text:
                errors.append(f"{label} banned punctuation: {ch}")

    # v7.3: Deliverable B is a native social media event-discussion post (no forced newsletter disclaimer).
    if "不構成投資建議" in c_body or "免責聲明" in c_body:
        errors.append("C must not contain a disclaimer")
    if any(
        line.startswith("#") or line.startswith("- ") or line.startswith("* ")
        or re.match(r"^\d+\.\s", line)
        for line in c_body.splitlines()
    ):
        errors.append("C must be plain text with no heading or bullets")

    return {"passed": not errors, "errors": errors, "b_chars": b_chars, "c_chars": c_chars}


def append_decision_log(
    log_path: Path,
    date_str: str,
    verdict: str,
    regime: str,
    thesis: str,
    invalidation: str,
    prices: dict[str, float],
    vetoes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Idempotent same-day upsert: rerunning intraday never corrupts hit-rate stats."""
    entry = {
        "date": date_str,
        "logged_utc": datetime.now(timezone.utc).isoformat(),
        "verdict": verdict,
        "regime": regime,
        "thesis": thesis,
        "invalidation": invalidation,
        "prices": prices,
        "veto_conditions": [
            {"code": v.get("code"), "scope": v.get("scope")} for v in (vetoes or [])
        ],
    }
    log_path.parent.mkdir(parents=True, exist_ok=True)
    existing: list[dict[str, Any]] = []
    if log_path.exists():
        for line in log_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                existing.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    replaced = False
    for idx, item in enumerate(existing):
        if item.get("date") == date_str:
            existing[idx] = entry
            replaced = True
            break
    if not replaced:
        existing.append(entry)
    existing.sort(key=lambda x: x.get("date", ""))
    log_path.write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in existing) + "\n",
        encoding="utf-8",
    )
    return entry


def _bar_index_on_or_after(bars: list[dict[str, Any]], date_str: str) -> int | None:
    for idx, bar in enumerate(bars):
        if _bar_date(bar) >= date_str:
            return idx
    return None


def grade_decision_log(
    log_path: Path,
    current_prices: dict[str, float],
    bars_by_symbol: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Fixed-horizon T+5/10/20 grading with MAE plus veto-rule attribution."""
    if not log_path.exists():
        return {"entries": 0, "graded": [], "veto_attribution": {}}
    today = datetime.now(timezone.utc).date()
    graded: list[dict[str, Any]] = []
    veto_stats: dict[str, dict[str, list[float]]] = {}
    bars_by_symbol = bars_by_symbol or {}

    for line in log_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        try:
            d0 = datetime.strptime(item["date"], "%Y-%m-%d").date()
        except Exception:
            continue
        age_days = (today - d0).days
        if age_days < 5:
            continue

        horizons: dict[str, Any] = {}
        for h in (5, 10, 20):
            per_sym: dict[str, Any] = {}
            for sym, p0 in (item.get("prices") or {}).items():
                if not p0:
                    continue
                bars = bars_by_symbol.get(sym)
                if bars:
                    start = _bar_index_on_or_after(bars, item["date"])
                    if start is None or start + h >= len(bars):
                        continue
                    base = float(bars[start]["c"])
                    p1 = float(bars[start + h]["c"])
                    window = bars[start:start + h + 1]
                    lows = [float(b.get("l", b["c"])) for b in window]
                    mae = round((min(lows) / base - 1.0) * 100.0, 2)
                    per_sym[sym] = {
                        "ret_pct": round((p1 / base - 1.0) * 100.0, 2),
                        "mae_pct": mae,
                    }
                else:
                    p1 = current_prices.get(sym)
                    if p1:
                        per_sym[sym] = {
                            "ret_pct": round((p1 / float(p0) - 1.0) * 100.0, 2),
                            "mae_pct": None,
                        }
            if per_sym:
                avg = round(statistics.fmean(v["ret_pct"] for v in per_sym.values()), 2)
                horizons[f"T+{h}d"] = {"avg_ret_pct": avg, "by_symbol": per_sym}

        # Veto attribution: what did QQQ vs SGOV do after this veto fired?
        for v in item.get("veto_conditions", []) or []:
            code = v.get("code")
            if not code:
                continue
            qqq = bars_by_symbol.get("QQQ")
            sgov = bars_by_symbol.get("SGOV")
            if qqq and sgov:
                start = _bar_index_on_or_after(qqq, item["date"])
                if start is not None and start + 10 < len(qqq):
                    q0, q1 = float(qqq[start]["c"]), float(qqq[start + 10]["c"])
                    s0_idx = _bar_index_on_or_after(sgov, item["date"])
                    s1 = float(sgov[s0_idx + 10]["c"]) if s0_idx is not None and s0_idx + 10 < len(sgov) else None
                    s0 = float(sgov[s0_idx]["c"]) if s0_idx is not None else None
                    q_ret = (q1 / q0 - 1.0) * 100.0
                    s_ret = ((s1 / s0 - 1.0) * 100.0) if (s0 and s1) else None
                    bucket = veto_stats.setdefault(code, {"qqq": [], "sgov": [], "excess": []})
                    bucket["qqq"].append(q_ret)
                    if s_ret is not None:
                        bucket["sgov"].append(s_ret)
                        bucket["excess"].append(q_ret - s_ret)

        graded.append({
            "date": item["date"],
            "age_days": age_days,
            "verdict": item.get("verdict"),
            "regime": item.get("regime"),
            "vetoes": [v.get("code") for v in (item.get("veto_conditions") or [])],
            "horizons": horizons,
        })

    attribution: dict[str, Any] = {}
    for code, bucket in veto_stats.items():
        attribution[code] = {
            "n": len(bucket["qqq"]),
            "avg_qqq_ret_10d_pct": round(statistics.fmean(bucket["qqq"]), 2) if bucket["qqq"] else None,
            "avg_sgov_ret_10d_pct": round(statistics.fmean(bucket["sgov"]), 2) if bucket["sgov"] else None,
            "avg_excess_vs_sgov_pct": round(statistics.fmean(bucket["excess"]), 2) if bucket["excess"] else None,
        }

    return {
        "entries": len(graded),
        "graded": graded[-10:],
        "veto_attribution": attribution,
    }


def item_fingerprint(item: dict[str, Any]) -> str:
    raw = f"{item.get('url', '').strip().lower()}|{item.get('title', '').strip().lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def score_band(score: float) -> str:
    if score >= 9:
        return "PRICING_9_10"
    if score >= 7:
        return "STRUCTURAL_7_8"
    return "RADAR_BELOW_7"


def evaluate_event_calendar(
    events: list[dict[str, Any]] | None,
    now: datetime | None = None,
    window_hours: int = BINARY_EVENT_WINDOW_HOURS,
) -> dict[str, Any]:
    """v3.2: flag Tier-1 binary catalysts inside the next 48 hours."""
    now = now or datetime.now(timezone.utc)
    upcoming: list[dict[str, Any]] = []
    for ev in events or []:
        try:
            dt = datetime.strptime(str(ev.get("date"))[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
        delta_h = (dt - now).total_seconds() / 3600.0
        if -24.0 <= delta_h <= window_hours:
            upcoming.append({
                "date": ev.get("date"),
                "name": ev.get("name"),
                "tier": ev.get("tier", 2),
                "symbols": ev.get("symbols", []),
                "hours_until": round(delta_h, 1),
            })
    tier1 = [e for e in upcoming if int(e.get("tier", 2)) <= 1]
    return {
        "binary_event_window": bool(tier1),
        "window_hours": window_hours,
        "upcoming": upcoming,
        "tier1": tier1,
    }


def _domain_matches(host: str, domain_set: set[str]) -> bool:
    return any(host == d or host.endswith("." + d) for d in domain_set)


def _has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def classify_source_tier(url: str, source_name: str = "") -> dict[str, Any]:
    """v3.3.0 Primary-Source Hygiene Gate.

    - TIER_1_PRIMARY: official agencies, central banks, company IR, arXiv/NBER/Epoch/Metaculus.
    - TIER_2_WIRE_RESEARCH: Reuters/Bloomberg/FT/WSJ/Economist/CSIS/Bruegel/PIIE.
    - TIER_3_SECONDARY_BLOCKED: Chinese financial/tech/crypto aggregators & rewrites -> REJECT.
    - UNKNOWN_UNVERIFIED: unknown blogs/wires -> CAP_SCORE_8 with needs_primary_verify=True.
    """
    raw_url = (url or "").strip()
    parsed = urlparse(raw_url if "://" in raw_url else f"https://{raw_url}") if raw_url else None
    host = (parsed.hostname or "").lower() if parsed else ""
    if host.startswith("www."):
        host = host[4:]

    if host and _domain_matches(host, BLOCKED_SECONDARY_DOMAINS):
        return {
            "tier": "TIER_3_SECONDARY_BLOCKED",
            "domain": host,
            "action": "REJECT",
            "reason": f"blocked secondary/aggregator domain ({host}); trace back to primary English/official URL",
        }
    if host and _domain_matches(host, TIER_1_PRIMARY_DOMAINS):
        return {"tier": "TIER_1_PRIMARY", "domain": host, "action": "ALLOW", "reason": "primary allowlist"}
    if host and (host.endswith(".gov") or ".gov." in host or host.endswith(".edu")):
        return {"tier": "TIER_1_PRIMARY", "domain": host, "action": "ALLOW", "reason": "official/academic TLD"}
    if host and _domain_matches(host, TIER_2_WIRE_DOMAINS):
        return {"tier": "TIER_2_WIRE_RESEARCH", "domain": host, "action": "ALLOW", "reason": "tier-2 wire/think-tank"}

    # Heuristic: localized Chinese portal subdomain on non-allowlisted host
    if host and any(host.startswith(prefix) for prefix in ("cn.", "tw.", "hk.", "zh.")):
        return {
            "tier": "TIER_3_SECONDARY_BLOCKED",
            "domain": host,
            "action": "REJECT",
            "reason": f"localized CJK portal subdomain ({host}); find primary original source",
        }
    if not host and _has_cjk(source_name):
        return {
            "tier": "TIER_3_SECONDARY_BLOCKED",
            "domain": "",
            "action": "REJECT",
            "reason": f"Chinese-labeled source without primary URL ({source_name})",
        }

    return {
        "tier": "UNKNOWN_UNVERIFIED",
        "domain": host,
        "action": "CAP_SCORE_8",
        "reason": "unverified domain; capped at STRUCTURAL_7_8 until verified against primary source",
    }


def horizon_score_band(score: float) -> str:
    if score >= 9:
        return "STRUCTURAL_INFLECTION"
    if score >= 7:
        return "TRAJECTORY_SIGNAL"
    return "COMMENTARY_NOISE"


def filter_signals_with_hygiene(
    raw_signals: list[dict[str, Any]],
    prior_seen: dict[str, str],
    now: datetime,
    ttl_days: int,
    band_fn: Any,
) -> tuple[list[dict[str, Any]], dict[str, str], dict[str, Any]]:
    cutoff = now - timedelta(days=ttl_days)
    seen: dict[str, str] = {}
    for fp, ts in (prior_seen or {}).items():
        try:
            if datetime.fromisoformat(ts) >= cutoff:
                seen[fp] = ts
        except ValueError:
            continue

    kept: list[dict[str, Any]] = []
    suppressed_duplicates = 0
    dropped_low_score = 0
    blocked_secondary = 0
    unverified_capped = 0
    tier1_count = 0
    tier2_count = 0
    rejected_items: list[dict[str, Any]] = []

    for sig in raw_signals or []:
        raw_score = float(sig.get("score", 0))
        if raw_score < MIN_MATERIALITY_SCORE:
            dropped_low_score += 1
            continue

        hygiene = classify_source_tier(str(sig.get("url", "")), str(sig.get("source", "")))
        if hygiene["action"] == "REJECT":
            blocked_secondary += 1
            rejected_items.append({
                "title": sig.get("title", ""),
                "source": sig.get("source", ""),
                "url": sig.get("url", ""),
                "domain": hygiene["domain"],
                "reason": hygiene["reason"],
            })
            continue

        fp = item_fingerprint(sig)
        if fp in seen:
            suppressed_duplicates += 1
            continue
        seen[fp] = now.isoformat()

        enriched = dict(sig)
        enriched["source_tier"] = hygiene["tier"]
        enriched["source_domain"] = hygiene["domain"]
        eff_score = raw_score
        if hygiene["action"] == "CAP_SCORE_8" and eff_score > 8.0:
            eff_score = 8.0
            enriched["score"] = 8.0
            enriched["original_score"] = raw_score
            enriched["needs_primary_verify"] = True
            unverified_capped += 1
        elif hygiene["action"] == "CAP_SCORE_8":
            enriched["needs_primary_verify"] = True
            unverified_capped += 1
        else:
            enriched["needs_primary_verify"] = False

        if hygiene["tier"] == "TIER_1_PRIMARY":
            tier1_count += 1
        elif hygiene["tier"] == "TIER_2_WIRE_RESEARCH":
            tier2_count += 1

        enriched["score_band"] = band_fn(eff_score)
        kept.append(enriched)

    kept.sort(key=lambda x: float(x.get("score", 0)), reverse=True)
    primary_share = round(((tier1_count + tier2_count) / len(kept)) * 100.0, 1) if kept else 100.0
    hygiene_report = {
        "kept": len(kept),
        "tier1_count": tier1_count,
        "tier2_count": tier2_count,
        "unverified_capped_count": unverified_capped,
        "blocked_secondary_count": blocked_secondary,
        "duplicates_suppressed": suppressed_duplicates,
        "low_signal_dropped": dropped_low_score,
        "primary_share_pct": primary_share,
        "hygiene_passed": (blocked_secondary == 0 and primary_share >= MIN_PRIMARY_SHARE_PCT),
        "rejected_items": rejected_items,
    }
    return kept, seen, hygiene_report


def load_active_forecasts(log_path: Path) -> list[dict[str, Any]]:
    if not log_path.exists():
        return []
    out: list[dict[str, Any]] = []
    for line in log_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if item.get("status", "OPEN") == "OPEN":
            out.append(item)
    return out


def upsert_forecast_log(
    log_path: Path,
    date_str: str,
    forecast_id: str,
    pillar: str,
    horizon: str,
    claim: str,
    prob_pct: float,
    base_rate_source: str,
    signposts: str,
    invalidation: str,
    status: str = "OPEN",
) -> dict[str, Any]:
    """Idempotent Bayesian upsert by forecast_id in forecast_log.jsonl."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    existing: list[dict[str, Any]] = []
    if log_path.exists():
        for line in log_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                existing.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    norm_pillar = pillar.upper() if pillar else "GEOPOLITICS_ORDER"
    if norm_pillar not in VALID_HORIZON_PILLARS:
        norm_pillar = "GEOPOLITICS_ORDER"

    now_iso = datetime.now(timezone.utc).isoformat()
    prob_val = round(_clip(float(prob_pct), 0.0, 100.0), 1)
    updated_entry: dict[str, Any] | None = None

    for idx, item in enumerate(existing):
        if item.get("forecast_id") == forecast_id:
            prev_prob = item.get("prob_pct")
            history = list(item.get("history") or [])
            if not history or history[-1].get("date") != date_str:
                history.append({"date": date_str, "prob_pct": prob_val})
            else:
                history[-1] = {"date": date_str, "prob_pct": prob_val}
            delta_pp = round(prob_val - float(prev_prob), 1) if prev_prob is not None else 0.0
            updated_entry = {
                "forecast_id": forecast_id,
                "created_date": item.get("created_date", date_str),
                "updated_date": date_str,
                "updated_utc": now_iso,
                "pillar": norm_pillar,
                "horizon": horizon or item.get("horizon", "1-3Y"),
                "claim": claim or item.get("claim", ""),
                "prob_pct": prob_val,
                "prior_prob_pct": prev_prob,
                "delta_pp": delta_pp,
                "base_rate_source": base_rate_source or item.get("base_rate_source", ""),
                "signposts": signposts or item.get("signposts", ""),
                "invalidation": invalidation or item.get("invalidation", ""),
                "status": status or item.get("status", "OPEN"),
                "history": history[-20:],
            }
            existing[idx] = updated_entry
            break

    if updated_entry is None:
        updated_entry = {
            "forecast_id": forecast_id,
            "created_date": date_str,
            "updated_date": date_str,
            "updated_utc": now_iso,
            "pillar": norm_pillar,
            "horizon": horizon or "1-3Y",
            "claim": claim,
            "prob_pct": prob_val,
            "prior_prob_pct": None,
            "delta_pp": 0.0,
            "base_rate_source": base_rate_source,
            "signposts": signposts,
            "invalidation": invalidation,
            "status": status or "OPEN",
            "history": [{"date": date_str, "prob_pct": prob_val}],
        }
        existing.append(updated_entry)

    existing.sort(key=lambda x: x.get("forecast_id", ""))
    log_path.write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in existing) + "\n",
        encoding="utf-8",
    )
    return updated_entry


def evaluate_horizon_analytics(
    ingest: dict[str, Any],
    state: dict[str, Any],
    now: datetime,
    forecast_log_path: Path,
) -> tuple[dict[str, Any], dict[str, str], dict[str, Any]]:
    """v3.3.0 World Horizon engine: 30D dedup, source hygiene, probability delta alerts."""
    horizon_signals, seen_horizon, horizon_hygiene = filter_signals_with_hygiene(
        ingest.get("horizon_signals", []),
        state.get("seen_horizon_signals", {}),
        now,
        HORIZON_DEDUP_TTL_DAYS,
        horizon_score_band,
    )

    prior_tracked = dict(state.get("tracked_forecasts") or {})
    updated_tracked = dict(prior_tracked)
    prob_shifts: list[dict[str, Any]] = []
    significant_shifts: list[dict[str, Any]] = []

    for snap in ingest.get("forecast_market_snapshots", []) or []:
        qid = str(snap.get("id") or "").strip()
        if not qid:
            continue
        try:
            curr_p = round(_clip(float(snap.get("prob_pct")), 0.0, 100.0), 1)
        except (TypeError, ValueError):
            continue
        prev = prior_tracked.get(qid)
        prev_p = float(prev["prob_pct"]) if prev and prev.get("prob_pct") is not None else None
        delta_pp = round(curr_p - prev_p, 1) if prev_p is not None else None
        entry = {
            "id": qid,
            "title": snap.get("title", ""),
            "source": snap.get("source", ""),
            "url": snap.get("url", ""),
            "pillar": str(snap.get("pillar", "GEOPOLITICS_ORDER")).upper(),
            "horizon": snap.get("horizon", "6-12M"),
            "prob_pct": curr_p,
            "prior_prob_pct": prev_p,
            "delta_pp": delta_pp,
            "as_of": snap.get("as_of") or now.strftime("%Y-%m-%d"),
            "significant_shift": (delta_pp is not None and abs(delta_pp) >= FORECAST_SHIFT_ALERT_PP),
        }
        prob_shifts.append(entry)
        if entry["significant_shift"]:
            significant_shifts.append(entry)
        updated_tracked[qid] = {
            "title": entry["title"],
            "source": entry["source"],
            "pillar": entry["pillar"],
            "prob_pct": curr_p,
            "as_of": entry["as_of"],
        }

    inflections = [s for s in horizon_signals if s.get("score_band") == "STRUCTURAL_INFLECTION"]
    active_forecasts = load_active_forecasts(forecast_log_path)

    analytics = {
        "daily_section8_triggered": bool(inflections or significant_shifts),
        "structural_inflections_count": len(inflections),
        "significant_prob_shifts_count": len(significant_shifts),
        "new_horizon_signals": horizon_signals,
        "prob_shifts": prob_shifts,
        "significant_prob_shifts": significant_shifts,
        "active_forecasts": active_forecasts,
        "horizon_hygiene_report": horizon_hygiene,
    }
    return analytics, seen_horizon, updated_tracked


def load_state(state_path: Path) -> dict[str, Any]:
    if state_path.exists():
        data = json.loads(state_path.read_text(encoding="utf-8"))
        data.setdefault("alpaca_dates", {})
        data.setdefault("trigger_config", dict(DEFAULT_TRIGGER_CONFIG))
        data.setdefault("portfolio_weights", dict(DEFAULT_PORTFOLIO_WEIGHTS))
        data.setdefault("event_calendar", [])
        data.setdefault("seen_horizon_signals", {})
        data.setdefault("tracked_forecasts", {})
        return data
    return {
        "last_run_utc": None,
        "indicators": {},
        "alpaca_dates": {},
        "seen_signals": {},
        "trigger_config": dict(DEFAULT_TRIGGER_CONFIG),
        "portfolio_weights": dict(DEFAULT_PORTFOLIO_WEIGHTS),
        "event_calendar": [],
        "seen_horizon_signals": {},
        "tracked_forecasts": {},
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ingest", type=Path)
    parser.add_argument("--state", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--validate-bc", action="store_true")
    parser.add_argument("--file-b", type=Path)
    parser.add_argument("--file-c", type=Path)
    parser.add_argument("--log-decision", action="store_true")
    parser.add_argument("--decision-log", type=Path, default=Path(".workbuddy-ai/state/decision_log.jsonl"))
    parser.add_argument("--verdict", type=str, default="")
    parser.add_argument("--thesis", type=str, default="")
    parser.add_argument("--invalidation", type=str, default="")
    parser.add_argument("--log-forecast", action="store_true")
    parser.add_argument("--forecast-log", type=Path, default=Path(".workbuddy-ai/state/forecast_log.jsonl"))
    parser.add_argument("--forecast-id", type=str, default="")
    parser.add_argument("--pillar", type=str, default="GEOPOLITICS_ORDER")
    parser.add_argument("--horizon", type=str, default="1-3Y")
    parser.add_argument("--claim", type=str, default="")
    parser.add_argument("--prob", type=float, default=50.0)
    parser.add_argument("--base-rate-source", type=str, default="")
    parser.add_argument("--signposts", type=str, default="")
    parser.add_argument("--forecast-status", type=str, default="OPEN")
    args = parser.parse_args()

    if args.validate_bc:
        if not args.file_b or not args.file_c:
            parser.error("--validate-bc requires --file-b and --file-c")
        vstate = load_state(args.state) if args.state else {}
        print(json.dumps(
            validate_bc_files(args.file_b, args.file_c, vstate.get("trigger_config")),
            indent=2, ensure_ascii=False,
        ))
        return

    if not args.ingest or not args.state:
        parser.error("--ingest and --state are required unless --validate-bc is used")

    ingest = json.loads(args.ingest.read_text(encoding="utf-8"))
    state = load_state(args.state)
    now = datetime.now(timezone.utc)
    prior_indicators = state.get("indicators", {})

    # 1. Parse & summarize FRED CSVs
    parsed_fred: dict[str, list[tuple[str, float]]] = {}
    indicators_out: dict[str, Any] = {}
    for series_id, csv_text in ingest.get("fred_csvs", {}).items():
        rows = parse_fred_csv(csv_text)
        parsed_fred[series_id] = rows
        prior_date = prior_indicators.get(series_id, {}).get("latest_date")
        indicators_out[series_id] = summarize_series(series_id, rows, prior_date)

    # 2. Net Liquidity + Derived Metrics
    net_liq = compute_net_liquidity(parsed_fred)
    if net_liq:
        # v3.0.4: freshness tracks its OWN weekly print, not a same-run daily RRP tick.
        prior_net_date = prior_indicators.get("FED_NET_LIQUIDITY", {}).get("latest_date")
        net_liq["is_fresh"] = (
            prior_net_date is None or net_liq.get("latest_date") > prior_net_date
        )
        net_liq["freshness_status"] = "FRESH" if net_liq["is_fresh"] else "STALE"
        net_liq["age_days"] = _age_days(net_liq.get("latest_date"), now)
        net_liq["max_age_days"] = WEEKLY_SERIES_MAX_AGE_DAYS
        indicators_out["FED_NET_LIQUIDITY"] = net_liq
    indicators_out.update(compute_derived_metrics(parsed_fred, indicators_out))

    # 3. Alpaca offline analytics
    alpaca_analytics = compute_alpaca_analytics(
        ingest.get("alpaca_data"),
        indicators_out,
        state.get("alpaca_dates", {}),
    )
    portfolio_diagnostics = compute_portfolio_diagnostics(
        ingest.get("alpaca_data"),
        state.get("portfolio_weights"),
        indicators_out,
    )

    # 4. Farside BTC ETF flows (clean separation of VERIFIED vs PROVISIONAL 3-day sums)
    btc_flows = validate_farside_rows(ingest.get("btc_etf_flows", []))
    btc_summary = None
    if btc_flows:
        latest_btc = btc_flows[0]
        verified_rows = [x for x in btc_flows if x.get("validation_status") == "VERIFIED"]
        verified_3d = round(sum(float(x.get("total_m", 0.0)) for x in verified_rows[:3]), 1) if verified_rows else None
        provisional_3d = round(sum(float(x.get("total_m", 0.0)) for x in btc_flows[:3]), 1)
        prior_flow = state.get("btc_etf_summary") or {}
        prior_total = prior_flow.get("latest_total_m")
        btc_summary = {
            "latest_date": latest_btc.get("date"),
            "latest_total_m": float(latest_btc.get("total_m", 0.0)),
            "verified_3d_m": verified_3d,
            "verified_rows_used": len(verified_rows[:3]),
            "provisional_3d_m": provisional_3d,
            "validation_status": latest_btc.get("validation_status"),
            "validation_reasons": latest_btc.get("validation_reasons", []),
            "is_revised": prior_total is not None
            and abs(float(prior_total) - float(latest_btc.get("total_m", 0.0))) >= 0.05,
            "prior_total_m": prior_total,
            "details": latest_btc,
        }

    # 5. Alerts (1D + WoW + Plumbing + Price) vs Persistent Regime Flags
    alerts: list[str] = list(alpaca_analytics.get("price_alerts", []))
    regime_flags: list[dict[str, Any]] = []
    why_chain_triggers: list[str] = []

    if not alpaca_analytics.get("available"):
        regime_flags.append({
            "kind": "ALPACA_UNAVAILABLE",
            "detail": f"Alpaca status={alpaca_analytics.get('status')}; running in FRED-only degraded mode",
        })

    regime_flags.extend(alpaca_analytics.get("data_quality_flags", []))

    for sid, limit in THRESHOLDS_1D.items():
        info = indicators_out.get(sid, {})
        step = info.get("step_delta")
        if not info.get("is_fresh", False) or step is None:
            continue
        if abs(step) >= limit:
            unit = info.get("delta_unit", "bps")
            alerts.append(f"{sid} 1D move {step:+.1f} {unit} (threshold ±{limit:.1f} {unit})")

    for sid, limit in THRESHOLDS_WOW.items():
        if sid == "NET_LIQ_wow_bn":
            continue
        info = indicators_out.get(sid, {})
        wow = info.get("wow_delta")
        if not info.get("is_fresh", False) or wow is None:
            continue
        if abs(wow) >= limit:
            unit = info.get("delta_unit", "bps")
            extra = " [Yen carry unwind watch]" if sid == "DEXJPUS" and wow <= -limit else ""
            alerts.append(f"{sid} WoW move {wow:+.1f} {unit} (threshold ±{limit:.1f} {unit}){extra}")

    if net_liq and net_liq.get("is_fresh") and net_liq.get("wow_delta_bn") is not None:
        if abs(net_liq["wow_delta_bn"]) >= THRESHOLDS_WOW["NET_LIQ_wow_bn"]:
            alerts.append(
                f"Fed Net Liquidity shifted {net_liq['wow_delta_bn']:+.1f}B WoW "
                f"(threshold ±${THRESHOLDS_WOW['NET_LIQ_wow_bn']:.0f}B)"
            )

    sofr_sp = indicators_out.get("SOFR_IORB_SPREAD", {})
    sofr_age = _age_days(sofr_sp.get("latest_date"), now)
    if (
        sofr_age is not None
        and sofr_age <= DAILY_SERIES_MAX_AGE_DAYS
        and (sofr_sp.get("spread_bps") or 0) >= SOFR_IORB_ALERT_BPS
    ):
        alerts.append(
            f"Repo funding stress: SOFR − IORB = {sofr_sp['spread_bps']:+.1f} bps (threshold +{SOFR_IORB_ALERT_BPS:.0f} bps)"
        )

    if btc_summary and btc_summary["validation_status"] == "VERIFIED":
        if abs(btc_summary["latest_total_m"]) >= BTC_ETF_1D_ALERT_M:
            alerts.append(
                f"US Spot BTC ETF verified daily flow {btc_summary['latest_total_m']:+.1f}M "
                f"(threshold ±${BTC_ETF_1D_ALERT_M:.0f}M)"
            )
    elif btc_summary:
        regime_flags.append({
            "kind": "BTC_FLOW_PROVISIONAL",
            "detail": "Farside validation failed; excluded from verified_3d_m action threshold",
            "reasons": btc_summary["validation_reasons"],
        })

    rrp_status = indicators_out.get("RRP_BUFFER_STATUS", {})
    if rrp_status.get("status") == "EXHAUSTED":
        prior_status = prior_indicators.get("RRP_BUFFER_STATUS", {}).get("status")
        tga_rows = parsed_fred.get("WDTGAL", [])
        tga_rebuild_bn = None
        if tga_rows:
            obs = find_value_days_ago(tga_rows, tga_rows[-1][0], 7)
            if obs is not None:
                tga_rebuild_bn = round((tga_rows[-1][1] - obs[1]) / 1000.0, 2)
        if prior_status != "EXHAUSTED":
            alerts.append(
                f"ON RRP buffer FIRST breached ${rrp_status['latest_value_bn']:.2f}B (< ${RRP_EXHAUSTED_THRESHOLD_BN:.0f}B)"
            )
        if (
            indicators_out.get("WDTGAL", {}).get("is_fresh", False)
            and tga_rebuild_bn is not None
            and tga_rebuild_bn > TGA_REBUILD_ALERT_BN
        ):
            alerts.append(
                f"TGA rebuilt ${tga_rebuild_bn:+.1f}B WoW while RRP exhausted (threshold > ${TGA_REBUILD_ALERT_BN:.0f}B)"
            )
        regime_flags.append({
            "kind": "RRP_EXHAUSTED_BACKGROUND",
            "detail": f"ON RRP ${rrp_status['latest_value_bn']:.2f}B remains below ${RRP_EXHAUSTED_THRESHOLD_BN:.0f}B (background context only)",
            "tga_wow_change_bn": tga_rebuild_bn,
        })

    res_status = indicators_out.get("BANK_RESERVES_STATUS", {})
    if res_status.get("status") == "TIGHT":
        regime_flags.append({
            "kind": "BANK_RESERVES_TIGHT",
            "detail": f"Bank reserves ${res_status['latest_value_bn']}B below ${BANK_RESERVES_TIGHT_BN:.0f}B comfort floor",
        })

    for sid, info in indicators_out.items():
        if info.get("freshness_status") == "STALE" and "latest_date" in info:
            regime_flags.append({
                "kind": "STALE_DATA",
                "detail": f"{sid} last printed {info['latest_date']} (dashboard only, never narrate as today's move)",
            })

    gap_info = indicators_out.get("FED_FUNDS_UPPER_GAP", {})
    gap_age = _age_days(gap_info.get("latest_date"), now)
    if (
        (gap_info.get("gap_bps") or 0) > FRONT_END_GAP_ALERT_BPS
        and gap_age is not None
        and gap_age <= DAILY_SERIES_MAX_AGE_DAYS
    ):
        sofr_note = (
            f" Cross-check SOFR-IORB = {sofr_sp.get('spread_bps'):+.1f} bps."
            if sofr_sp.get("spread_bps") is not None else ""
        )
        why_chain_triggers.append(
            f"DGS3MO − DFEDTARU = {gap_info['gap_bps']:+.1f} bps (>{FRONT_END_GAP_ALERT_BPS:.0f}): "
            f"respect bond physics (higher yield = selling/excess T-bill supply/funding tightness/hike pricing, NEVER buying rush).{sofr_note}"
        )
    be = indicators_out.get("IMPLIED_10Y_BREAKEVEN", {})
    if be.get("step_regime") == "NOISE_FLOOR":
        why_chain_triggers.append(
            f"10Y daily move below 5 bps noise floor: use weekly real_share ({be.get('real_share_of_10y_wow_pct')}%)"
        )

    # 6. Divergences, Macro Regime Matrix & Binary Event Window
    structured_canaries = ingest.get("structured_canaries", {})
    divergences = detect_divergences(
        indicators_out, btc_summary, alpaca_analytics, structured_canaries
    )
    regime_matrix = compute_regime_matrix(indicators_out, alpaca_analytics, now)
    event_risk = evaluate_event_calendar(state.get("event_calendar", []), now)
    if event_risk.get("binary_event_window"):
        names = ", ".join(e.get("name", "") for e in event_risk["tier1"])
        regime_flags.append({
            "kind": "FLAG_BINARY_EVENT_WINDOW",
            "detail": f"Tier-1 binary catalyst within {BINARY_EVENT_WINDOW_HOURS}h: {names}. Suppress aggressive add-on verdicts.",
        })

    # 7. Signal deduplication, materiality scoring & v3.3 Primary-Source Hygiene Gate
    new_signals, seen, source_hygiene_report = filter_signals_with_hygiene(
        ingest.get("candidate_signals", []),
        state.get("seen_signals", {}),
        now,
        DEDUP_TTL_DAYS,
        score_band,
    )
    suppressed_duplicates = source_hygiene_report["duplicates_suppressed"]
    dropped_low_score = source_hygiene_report["low_signal_dropped"]

    # 7b. v3.3 World Horizon analytics (30D dedup, source hygiene, forecast prob deltas)
    horizon_analytics, seen_horizon, updated_tracked_forecasts = evaluate_horizon_analytics(
        ingest, state, now, args.forecast_log
    )
    total_blocked_secondary = (
        source_hygiene_report["blocked_secondary_count"]
        + horizon_analytics["horizon_hygiene_report"]["blocked_secondary_count"]
    )
    if (
        total_blocked_secondary > 0
        or source_hygiene_report["primary_share_pct"] < MIN_PRIMARY_SHARE_PCT
    ):
        regime_flags.append({
            "kind": "SOURCE_HYGIENE_WARNING",
            "detail": (
                f"Blocked {total_blocked_secondary} secondary/aggregator items; "
                f"market primary share {source_hygiene_report['primary_share_pct']:.1f}% "
                f"(target >= {MIN_PRIMARY_SHARE_PCT:.0f}%)."
            ),
        })

    # 8. Trigger Distances + Veto Conditions
    trigger_config = state.get("trigger_config") or dict(DEFAULT_TRIGGER_CONFIG)
    trigger_distances, veto_conditions = compute_trigger_distances_and_vetoes(
        indicators_out, btc_summary, alpaca_analytics, trigger_config
    )

    # 9. Optional Decision Log append & auto-grading
    current_prices = {
        sym: info["close"]
        for sym, info in alpaca_analytics.get("tickers", {}).items()
        if sym in {"SGOV", "GLD", "QQQ", "NVDA", "CIBR", "SOFI", "BTC/USD"}
    }
    logged_entry = None
    if args.log_decision and not args.dry_run:
        logged_entry = append_decision_log(
            args.decision_log,
            now.strftime("%Y-%m-%d"),
            args.verdict,
            regime_matrix["regime"],
            args.thesis,
            args.invalidation,
            current_prices,
            vetoes=veto_conditions,
        )
    bars_by_symbol: dict[str, list[dict[str, Any]]] = {}
    alpaca_raw = ingest.get("alpaca_data") or {}
    for sym, rows in (alpaca_raw.get("stock_bars") or {}).items():
        if rows:
            bars_by_symbol[sym] = sorted(rows, key=lambda b: b.get("t", ""))
    for sym, rows in (alpaca_raw.get("crypto_bars") or {}).items():
        if rows:
            bars_by_symbol[sym] = sorted(rows, key=lambda b: b.get("t", ""))
    decision_grades = grade_decision_log(args.decision_log, current_prices, bars_by_symbol)
    logged_forecast = None
    if args.log_forecast and not args.dry_run:
        if not args.forecast_id:
            parser.error("--log-forecast requires --forecast-id")
        logged_forecast = upsert_forecast_log(
            args.forecast_log,
            now.strftime("%Y-%m-%d"),
            args.forecast_id,
            args.pillar,
            args.horizon,
            args.claim,
            args.prob,
            args.base_rate_source,
            args.signposts,
            args.invalidation,
            status=args.forecast_status,
        )
        horizon_analytics["active_forecasts"] = load_active_forecasts(args.forecast_log)

    # 10b. v7.0 Holdings causal price attribution + World Situation S-curve model
    holdings_attribution = compute_holdings_analysis(
        ingest.get("alpaca_data"),
        weights=state.get("portfolio_weights", dict(DEFAULT_PORTFOLIO_WEIGHTS)),
        tactical_radar=alpaca_analytics.get("tactical_radar"),
    )
    world_situation = evaluate_world_situation(
        new_signals=new_signals,
        horizon_signals=horizon_analytics.get("new_horizon_signals", []),
        prob_shifts=horizon_analytics.get("prob_shifts", []),
        indicators=indicators_out,
        alpaca=alpaca_analytics,
        canaries=structured_canaries,
    )

    # 10c. v7.2 Viral-Debate-First B/C angle routing (enriched with live news, holdings 4-factor & world situation)
    bc_angle = compute_bc_angle(
        alerts, indicators_out, btc_summary, alpaca_analytics,
        divergences, new_signals, trigger_distances,
        holdings_attribution=holdings_attribution,
        world_situation=world_situation,
        alpaca_news=(ingest.get("alpaca_data") or {}).get("news") or [],
    )

    # 11. Persist state unless --dry-run
    if not args.dry_run:
        args.state.parent.mkdir(parents=True, exist_ok=True)
        updated_state = {
            "last_run_utc": now.isoformat(),
            "indicators": indicators_out,
            "alpaca_dates": alpaca_analytics.get("latest_dates") or state.get("alpaca_dates", {}),
            "btc_etf_summary": btc_summary,
            "seen_signals": seen,
            "seen_horizon_signals": seen_horizon,
            "tracked_forecasts": updated_tracked_forecasts,
            "trigger_config": trigger_config,
            "portfolio_weights": state.get("portfolio_weights", dict(DEFAULT_PORTFOLIO_WEIGHTS)),
            "event_calendar": state.get("event_calendar", []),
        }
        args.state.write_text(json.dumps(updated_state, indent=2, ensure_ascii=False), encoding="utf-8")

    output = {
        "run_utc": now.isoformat(),
        "previous_run_utc": state.get("last_run_utc"),
        "dry_run": args.dry_run,
        "regime_matrix": regime_matrix,
        "bc_angle": bc_angle,
        "veto_conditions": veto_conditions,
        "alerts": alerts,
        "regime_flags": regime_flags,
        "divergences": divergences,
        "why_chain_triggers": why_chain_triggers,
        "trigger_distances": trigger_distances,
        "indicators": indicators_out,
        "alpaca_analytics": alpaca_analytics,
        "holdings_attribution": holdings_attribution,
        "portfolio_diagnostics": portfolio_diagnostics,
        "event_risk": event_risk,
        "structured_canaries": structured_canaries,
        "btc_etf_summary": btc_summary,
        "new_signals": new_signals,
        "source_hygiene_report": source_hygiene_report,
        "horizon_analytics": horizon_analytics,
        "world_situation": world_situation,
        "decision_log_grades": decision_grades,
        "logged_decision": logged_entry,
        "logged_forecast": logged_forecast,
        "audit_counts": {
            "kept": len(new_signals),
            "duplicates_suppressed": suppressed_duplicates,
            "low_signal_dropped": dropped_low_score,
            "blocked_secondary_sources": total_blocked_secondary,
            "primary_share_pct": source_hygiene_report["primary_share_pct"],
        },
    }
    print(json.dumps(output, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
