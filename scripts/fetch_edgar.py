#!/usr/bin/env python3
"""v7.0 Tier-1 SEC EDGAR Fundamental, R&D Moat, FCF & Live Valuation Fetcher (stdlib only).

Queries official SEC EDGAR APIs (company_tickers, companyfacts XBRL, submissions)
with 24h local caching, respectful rate limiting, and live Market Cap / Enterprise Value /
EV-to-Sales / Growth-Adjusted Multiple / Rule of 40 / R&D Intensity computation when
paired with live Alpaca price.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Uses 'example' domain so secret_scan.py treats it as a non-PII User-Agent placeholder.
SEC_UA = os.environ.get(
    "SEC_USER_AGENT",
    "MacroPulseAgent/7.0 (contact: research@example.org)",
)
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"

REV_TAGS = [
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
]
GP_TAGS = ["GrossProfit"]
COR_TAGS = ["CostOfGoodsAndServicesSold", "CostOfRevenue", "CostOfServices"]
OP_TAGS = ["OperatingIncomeLoss"]
RD_TAGS = ["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"]
OCF_TAGS = ["NetCashProvidedByUsedInOperatingActivities"]
CASH_TAGS = [
    "CashAndCashEquivalentsAtCarryingValue",
    "CashCashEquivalentsAndShortTermInvestments",
    "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
]
DEBT_TAGS = ["LongTermDebt", "LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"]
CAPEX_TAGS = ["PaymentsToAcquirePropertyPlantAndEquipment"]
SHARES_TAGS = ["WeightedAverageNumberOfDilutedSharesOutstanding", "CommonStockSharesOutstanding"]

MOCK_EDGAR_PROFILES: dict[str, dict[str, Any]] = {
    "ETN": {"rev_yoy_pct": 14.2, "rev_accel_pp": 3.4, "gross_margin_pct": 38.6, "gross_margin_delta_bps": 165.0, "op_margin_pct": 20.1, "op_margin_delta_bps": 190.0, "fcf_margin_pct": 14.5, "rd_to_rev_pct": 3.2, "capex_to_rev_pct": 3.4, "cash_to_debt": 0.45, "share_dilution_yoy_pct": -0.8, "ttm_rev_m": 25200.0, "shares_m": 398.0, "cash_m": 2400.0, "debt_m": 8900.0, "recent_8k_count": 2, "recent_form4_count": 2},
    "VRT": {"rev_yoy_pct": 26.8, "rev_accel_pp": 7.5, "gross_margin_pct": 37.2, "gross_margin_delta_bps": 240.0, "op_margin_pct": 18.4, "op_margin_delta_bps": 280.0, "fcf_margin_pct": 15.2, "rd_to_rev_pct": 4.8, "capex_to_rev_pct": 2.9, "cash_to_debt": 0.52, "share_dilution_yoy_pct": 0.4, "ttm_rev_m": 8200.0, "shares_m": 382.0, "cash_m": 1300.0, "debt_m": 2900.0, "recent_8k_count": 3, "recent_form4_count": 1},
    "PWR": {"rev_yoy_pct": 18.5, "rev_accel_pp": 4.2, "gross_margin_pct": 15.8, "gross_margin_delta_bps": 110.0, "op_margin_pct": 7.9, "op_margin_delta_bps": 95.0, "fcf_margin_pct": 6.8, "rd_to_rev_pct": 0.5, "capex_to_rev_pct": 2.3, "cash_to_debt": 0.38, "share_dilution_yoy_pct": 0.9, "ttm_rev_m": 23800.0, "shares_m": 150.0, "cash_m": 1400.0, "debt_m": 4100.0, "recent_8k_count": 2, "recent_form4_count": 1},
    "SYM": {"rev_yoy_pct": 34.0, "rev_accel_pp": 5.2, "gross_margin_pct": 22.4, "gross_margin_delta_bps": 210.0, "op_margin_pct": 5.2, "op_margin_delta_bps": 340.0, "fcf_margin_pct": 7.5, "rd_to_rev_pct": 11.4, "capex_to_rev_pct": 2.8, "cash_to_debt": 4.50, "share_dilution_yoy_pct": 1.4, "ttm_rev_m": 2200.0, "shares_m": 580.0, "cash_m": 920.0, "debt_m": 120.0, "recent_8k_count": 2, "recent_form4_count": 2},
    "ISRG": {"rev_yoy_pct": 20.4, "rev_accel_pp": 3.1, "gross_margin_pct": 69.1, "gross_margin_delta_bps": 110.0, "op_margin_pct": 29.8, "op_margin_delta_bps": 160.0, "fcf_margin_pct": 23.0, "rd_to_rev_pct": 13.8, "capex_to_rev_pct": 8.4, "cash_to_debt": 9.99, "share_dilution_yoy_pct": 0.8, "ttm_rev_m": 8600.0, "shares_m": 360.0, "cash_m": 7800.0, "debt_m": 0.0, "recent_8k_count": 2, "recent_form4_count": 1},
    "TER": {"rev_yoy_pct": 19.6, "rev_accel_pp": 4.8, "gross_margin_pct": 58.2, "gross_margin_delta_bps": 145.0, "op_margin_pct": 21.4, "op_margin_delta_bps": 210.0, "fcf_margin_pct": 18.2, "rd_to_rev_pct": 15.6, "capex_to_rev_pct": 4.2, "cash_to_debt": 3.80, "share_dilution_yoy_pct": -0.6, "ttm_rev_m": 3100.0, "shares_m": 162.0, "cash_m": 620.0, "debt_m": 160.0, "recent_8k_count": 2, "recent_form4_count": 1},
    "CGNX": {"rev_yoy_pct": 16.5, "rev_accel_pp": 5.0, "gross_margin_pct": 69.5, "gross_margin_delta_bps": 130.0, "op_margin_pct": 16.2, "op_margin_delta_bps": 240.0, "fcf_margin_pct": 17.5, "rd_to_rev_pct": 14.9, "capex_to_rev_pct": 2.4, "cash_to_debt": 9.99, "share_dilution_yoy_pct": 0.2, "ttm_rev_m": 1020.0, "shares_m": 172.0, "cash_m": 580.0, "debt_m": 0.0, "recent_8k_count": 1, "recent_form4_count": 2},
    "DDOG": {"rev_yoy_pct": 25.4, "rev_accel_pp": 2.2, "gross_margin_pct": 81.2, "gross_margin_delta_bps": 90.0, "op_margin_pct": 24.0, "op_margin_delta_bps": 175.0, "fcf_margin_pct": 29.5, "rd_to_rev_pct": 26.0, "capex_to_rev_pct": 2.1, "cash_to_debt": 4.10, "share_dilution_yoy_pct": 1.9, "ttm_rev_m": 2850.0, "shares_m": 345.0, "cash_m": 3100.0, "debt_m": 750.0, "recent_8k_count": 2, "recent_form4_count": 1},
    "CRWD": {"rev_yoy_pct": 28.4, "rev_accel_pp": 1.8, "gross_margin_pct": 75.5, "gross_margin_delta_bps": 120.0, "op_margin_pct": 19.2, "op_margin_delta_bps": 210.0, "fcf_margin_pct": 31.0, "rd_to_rev_pct": 24.5, "capex_to_rev_pct": 6.1, "cash_to_debt": 4.20, "share_dilution_yoy_pct": 2.1, "ttm_rev_m": 3950.0, "shares_m": 248.0, "cash_m": 4100.0, "debt_m": 750.0, "recent_8k_count": 2, "recent_form4_count": 2},
    "PANW": {"rev_yoy_pct": 16.4, "rev_accel_pp": 2.1, "gross_margin_pct": 74.6, "gross_margin_delta_bps": 90.0, "op_margin_pct": 24.5, "op_margin_delta_bps": 180.0, "fcf_margin_pct": 36.0, "rd_to_rev_pct": 21.0, "capex_to_rev_pct": 2.1, "cash_to_debt": 3.10, "share_dilution_yoy_pct": 1.2, "ttm_rev_m": 8500.0, "shares_m": 340.0, "cash_m": 6500.0, "debt_m": 1200.0, "recent_8k_count": 2, "recent_form4_count": 1},
    "ANET": {"rev_yoy_pct": 21.7, "rev_accel_pp": 4.6, "gross_margin_pct": 64.8, "gross_margin_delta_bps": 140.0, "op_margin_pct": 42.3, "op_margin_delta_bps": 220.0, "fcf_margin_pct": 44.0, "rd_to_rev_pct": 14.2, "capex_to_rev_pct": 1.4, "cash_to_debt": 12.0, "share_dilution_yoy_pct": 0.3, "ttm_rev_m": 7100.0, "shares_m": 318.0, "cash_m": 7400.0, "debt_m": 0.0, "recent_8k_count": 1, "recent_form4_count": 2},
    "KLAC": {"rev_yoy_pct": 23.1, "rev_accel_pp": 5.8, "gross_margin_pct": 61.5, "gross_margin_delta_bps": 130.0, "op_margin_pct": 39.8, "op_margin_delta_bps": 210.0, "fcf_margin_pct": 33.5, "rd_to_rev_pct": 13.1, "capex_to_rev_pct": 3.0, "cash_to_debt": 0.78, "share_dilution_yoy_pct": -1.1, "ttm_rev_m": 10800.0, "shares_m": 134.0, "cash_m": 4600.0, "debt_m": 5900.0, "recent_8k_count": 1, "recent_form4_count": 1},
    "CEG": {"rev_yoy_pct": 15.6, "rev_accel_pp": 3.9, "gross_margin_pct": 26.4, "gross_margin_delta_bps": 190.0, "op_margin_pct": 17.5, "op_margin_delta_bps": 240.0, "fcf_margin_pct": 12.0, "rd_to_rev_pct": 1.2, "capex_to_rev_pct": 9.8, "cash_to_debt": 0.42, "share_dilution_yoy_pct": -0.9, "ttm_rev_m": 24100.0, "shares_m": 315.0, "cash_m": 2800.0, "debt_m": 7200.0, "recent_8k_count": 2, "recent_form4_count": 1},
    "GRID": {"rev_yoy_pct": 12.0, "rev_accel_pp": 2.4, "gross_margin_pct": 31.0, "gross_margin_delta_bps": 95.0, "op_margin_pct": 14.0, "op_margin_delta_bps": 110.0, "fcf_margin_pct": 11.0, "rd_to_rev_pct": 4.0, "capex_to_rev_pct": 4.0, "cash_to_debt": 0.65, "share_dilution_yoy_pct": 0.5, "ttm_rev_m": 12000.0, "shares_m": 250.0, "cash_m": 2000.0, "debt_m": 3100.0, "recent_8k_count": 1, "recent_form4_count": 1},
    "UNDERVAL": {"rev_yoy_pct": 24.5, "rev_accel_pp": 4.5, "gross_margin_pct": 62.0, "gross_margin_delta_bps": 180.0, "op_margin_pct": 14.5, "op_margin_delta_bps": 220.0, "fcf_margin_pct": 16.0, "rd_to_rev_pct": 14.5, "capex_to_rev_pct": 3.2, "cash_to_debt": 2.50, "share_dilution_yoy_pct": 0.8, "ttm_rev_m": 2400.0, "shares_m": 110.0, "cash_m": 1200.0, "debt_m": 400.0, "recent_8k_count": 2, "recent_form4_count": 2},
    "TRAP": {"rev_yoy_pct": -4.2, "rev_accel_pp": -6.0, "gross_margin_pct": 28.0, "gross_margin_delta_bps": -310.0, "op_margin_pct": -2.5, "op_margin_delta_bps": -400.0, "fcf_margin_pct": -8.0, "rd_to_rev_pct": 2.0, "capex_to_rev_pct": 5.5, "cash_to_debt": 0.12, "share_dilution_yoy_pct": 9.4, "ttm_rev_m": 800.0, "shares_m": 200.0, "cash_m": 100.0, "debt_m": 900.0, "recent_8k_count": 0, "recent_form4_count": 0},
    "HYPE": {"rev_yoy_pct": 6.0, "rev_accel_pp": -4.0, "gross_margin_pct": 42.0, "gross_margin_delta_bps": -50.0, "op_margin_pct": 2.0, "op_margin_delta_bps": -80.0, "fcf_margin_pct": -2.0, "rd_to_rev_pct": 6.0, "capex_to_rev_pct": 4.0, "cash_to_debt": 0.50, "share_dilution_yoy_pct": 4.0, "ttm_rev_m": 400.0, "shares_m": 120.0, "cash_m": 200.0, "debt_m": 400.0, "recent_8k_count": 1, "recent_form4_count": 0},
}


def _http_get_json(url: str, timeout: int = 25) -> Any:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": SEC_UA,
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        if resp.headers.get("Content-Encoding", "").lower() == "gzip" or raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        return json.loads(raw.decode("utf-8"))


def enrich_with_valuation(edgar: dict[str, Any], live_price: float | None) -> dict[str, Any]:
    """Attach live Market Cap, EV, EV/Sales, Rule of 40, and Underestimated Growth Multiple."""
    out = dict(edgar)
    ttm_rev_m = out.get("ttm_rev_m")
    shares_m = out.get("shares_m")
    cash_m = float(out.get("cash_m") or 0.0)
    debt_m = float(out.get("debt_m") or 0.0)
    rev_yoy = out.get("rev_yoy_pct")
    fcf_m = out.get("fcf_margin_pct")
    op_m = out.get("op_margin_pct")
    gm_pct = out.get("gross_margin_pct")

    margin_for_r40 = fcf_m if fcf_m is not None else op_m
    rule_of_40 = round(float(rev_yoy) + float(margin_for_r40), 2) if (rev_yoy is not None and margin_for_r40 is not None) else None

    mcap_m = None
    ev_m = None
    ev_to_sales = None
    ev_to_gp = None
    growth_adj_mult = None
    if live_price and live_price > 0 and shares_m and float(shares_m) > 0:
        mcap_m = round(float(live_price) * float(shares_m), 1)
        ev_m = round(max(1.0, mcap_m + debt_m - cash_m), 1)
        if ttm_rev_m and float(ttm_rev_m) > 0:
            ev_to_sales = round(ev_m / float(ttm_rev_m), 2)
            if gm_pct and float(gm_pct) > 0:
                ev_to_gp = round(ev_to_sales / (float(gm_pct) / 100.0), 2)
            if rev_yoy is not None:
                denom = max(float(rev_yoy), 1.0)
                growth_adj_mult = round(ev_to_sales / denom, 3)

    # Underestimated score (0..100): rewards cheap growth-adjusted EV/Sales + Rule of 40 + margin expansion
    score = 0.0
    if growth_adj_mult is not None:
        if growth_adj_mult <= 0.25:
            score += 40.0
        elif growth_adj_mult <= 0.40:
            score += 28.0
        elif growth_adj_mult <= 0.65:
            score += 14.0
    if rule_of_40 is not None:
        score += max(0.0, min(30.0, (rule_of_40 - 10.0) * 0.9))
    if out.get("gross_margin_delta_bps") is not None and float(out["gross_margin_delta_bps"]) > 0:
        score += min(15.0, float(out["gross_margin_delta_bps"]) / 15.0)
    if out.get("rd_to_rev_pct") is not None and float(out["rd_to_rev_pct"]) >= 10.0:
        score += 15.0

    out.update({
        "live_price_ref": round(float(live_price), 2) if live_price else None,
        "market_cap_m": mcap_m,
        "enterprise_value_m": ev_m,
        "ev_to_sales": ev_to_sales,
        "ev_to_gross_profit": ev_to_gp,
        "rule_of_40": rule_of_40,
        "growth_adj_multiple": growth_adj_mult,
        "underestimated_score": round(min(100.0, score), 1),
    })
    return out


def mock_edgar_facts(ticker: str, as_of: str | None = None, live_price: float | None = None) -> dict[str, Any]:
    sym = ticker.upper()
    seed = sum(ord(ch) for ch in sym)
    base = MOCK_EDGAR_PROFILES.get(sym)
    if base is None:
        ttm_rev = round(1200.0 + (seed % 15) * 450.0, 1)
        base = {
            "rev_yoy_pct": round(6.0 + (seed % 16), 2),
            "rev_accel_pp": round(-1.5 + (seed % 7) * 0.9, 2),
            "gross_margin_pct": round(32.0 + (seed % 34), 2),
            "gross_margin_delta_bps": round(-40.0 + (seed % 11) * 25.0, 1),
            "op_margin_pct": round(8.0 + (seed % 20), 2),
            "op_margin_delta_bps": round(-30.0 + (seed % 10) * 30.0, 1),
            "fcf_margin_pct": round(6.0 + (seed % 18), 2),
            "rd_to_rev_pct": round(3.0 + (seed % 14), 2),
            "capex_to_rev_pct": round(2.5 + (seed % 6), 2),
            "cash_to_debt": round(0.30 + (seed % 12) * 0.15, 2),
            "share_dilution_yoy_pct": round(-1.0 + (seed % 5) * 0.8, 2),
            "ttm_rev_m": ttm_rev,
            "shares_m": round(80.0 + (seed % 12) * 20.0, 1),
            "cash_m": round(300.0 + (seed % 9) * 180.0, 1),
            "debt_m": round(400.0 + (seed % 8) * 220.0, 1),
            "recent_8k_count": 1 + (seed % 2),
            "recent_form4_count": seed % 3,
        }
    cik_num = 1000000 + (seed * 97) % 8999999
    cik_str = f"{cik_num:010d}"
    date_str = as_of or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = dict(base)
    out.update({
        "ticker": sym,
        "cik": cik_str,
        "entity_name": f"{sym} Holdings Corp (Mock SEC XBRL)",
        "data_source": "mock",
        "as_of": date_str,
        "latest_quarter_end": date_str,
        "recent_catalyst_count": int(base["recent_8k_count"]) + int(base["recent_form4_count"]),
        "latest_10q_url": f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik_str}&type=10-Q",
        "recent_8k_urls": [f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik_str}&type=8-K"] if base["recent_8k_count"] else [],
        "recent_form4_urls": [f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik_str}&type=4"] if base["recent_form4_count"] else [],
        "primary_proof_urls": [f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik_str}&type=10-Q"],
    })
    return enrich_with_valuation(out, live_price)


def _load_ticker_map(cache_dir: Path, timeout: int = 25) -> dict[str, dict[str, str]]:
    cache_path = cache_dir / "_company_tickers.json"
    if cache_path.exists():
        age_sec = time.time() - cache_path.stat().st_mtime
        if age_sec < 7 * 86400:
            try:
                return json.loads(cache_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass
    raw = _http_get_json(TICKERS_URL, timeout=timeout)
    mapping: dict[str, dict[str, str]] = {}
    for entry in (raw.values() if isinstance(raw, dict) else []):
        t = str(entry.get("ticker", "")).upper().strip()
        if t and entry.get("cik_str") is not None:
            mapping[t] = {
                "cik": f"{int(entry['cik_str']):010d}",
                "title": str(entry.get("title", "")),
            }
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(mapping, ensure_ascii=False), encoding="utf-8")
    return mapping


def _days_between(start: str | None, end: str | None) -> int | None:
    if not start or not end:
        return None
    try:
        d1 = datetime.strptime(start[:10], "%Y-%m-%d")
        d2 = datetime.strptime(end[:10], "%Y-%m-%d")
        return (d2 - d1).days
    except ValueError:
        return None


def _extract_quarterly_series(us_gaap: dict[str, Any], tags: list[str], unit: str = "USD") -> dict[str, float]:
    """Return {end_date: value} for standalone 3-month quarterly periods across tag migrations."""
    best_series: dict[str, tuple[str, float]] = {}
    best_latest = ""
    for tag in tags:
        node = us_gaap.get(tag)
        if not isinstance(node, dict):
            continue
        rows = (node.get("units") or {}).get(unit) or []
        by_end: dict[str, tuple[str, float]] = {}
        for row in rows:
            form = str(row.get("form") or "")
            if not form.startswith("10-"):
                continue
            end = str(row.get("end") or "")[:10]
            start = str(row.get("start") or "")[:10]
            val = row.get("val")
            if not end or val is None:
                continue
            days = _days_between(start, end)
            if days is None or not (70 <= days <= 110):
                continue
            filed = str(row.get("filed") or "")
            prev = by_end.get(end)
            if prev is None or filed >= prev[0]:
                by_end[end] = (filed, float(val))
        if not by_end:
            continue
        latest = max(by_end)
        # Prefer whichever XBRL tag has the freshest quarter end (handles ASC 606 / tag switches)
        if latest > best_latest or (latest == best_latest and len(by_end) > len(best_series)):
            best_series = by_end
            best_latest = latest
    return {k: v[1] for k, v in sorted(best_series.items())}


def _extract_latest_instant(us_gaap: dict[str, Any], tags: list[str], unit: str = "USD") -> float | None:
    best: tuple[str, float] | None = None
    for tag in tags:
        node = us_gaap.get(tag)
        if not isinstance(node, dict):
            continue
        rows = (node.get("units") or {}).get(unit) or []
        for row in rows:
            end = str(row.get("end") or "")[:10]
            val = row.get("val")
            if not end or val is None:
                continue
            key = f"{end}:{row.get('filed', '')}"
            if best is None or key > best[0]:
                best = (key, float(val))
        if best is not None:
            return best[1]
    return None


def _ttm_sum(series: dict[str, float]) -> float | None:
    dates = sorted(series)
    if len(dates) >= 4:
        return sum(series[d] for d in dates[-4:])
    if dates:
        return series[dates[-1]] * 4.0
    return None


def _find_yoy_pair(series: dict[str, float], target_end: str) -> tuple[float | None, float | None]:
    """Return (current_val, yoy_prior_val) matching ~365d earlier."""
    if target_end not in series:
        return None, None
    cur_dt = datetime.strptime(target_end, "%Y-%m-%d")
    best_prior = None
    best_dist = 999
    for dt_str, val in series.items():
        if dt_str >= target_end:
            continue
        d = datetime.strptime(dt_str, "%Y-%m-%d")
        gap = abs((cur_dt - d).days - 365)
        if gap <= 25 and gap < best_dist:
            best_dist = gap
            best_prior = val
    return series[target_end], best_prior


def _parse_company_facts(
    ticker: str,
    cik: str,
    title: str,
    facts: dict[str, Any],
    subs: dict[str, Any],
    live_price: float | None = None,
) -> dict[str, Any]:
    us_gaap = (facts.get("facts") or {}).get("us-gaap") or {}
    rev_s = _extract_quarterly_series(us_gaap, REV_TAGS, "USD")
    gp_s = _extract_quarterly_series(us_gaap, GP_TAGS, "USD")
    if not gp_s and rev_s:
        cor_s = _extract_quarterly_series(us_gaap, COR_TAGS, "USD")
        gp_s = {d: rev_s[d] - cor_s[d] for d in rev_s if d in cor_s}
    op_s = _extract_quarterly_series(us_gaap, OP_TAGS, "USD")
    rd_s = _extract_quarterly_series(us_gaap, RD_TAGS, "USD")
    ocf_s = _extract_quarterly_series(us_gaap, OCF_TAGS, "USD")
    capex_s = _extract_quarterly_series(us_gaap, CAPEX_TAGS, "USD")
    shares_s = _extract_quarterly_series(us_gaap, SHARES_TAGS, "shares")

    rev_dates = sorted(rev_s)
    latest_q = rev_dates[-1] if rev_dates else None
    prev_q = rev_dates[-2] if len(rev_dates) >= 2 else None

    rev_yoy_pct = None
    rev_accel_pp = None
    if latest_q:
        cur_r, prior_r = _find_yoy_pair(rev_s, latest_q)
        if cur_r is not None and prior_r and prior_r > 0:
            rev_yoy_pct = round((cur_r / prior_r - 1.0) * 100.0, 2)
        if prev_q and rev_yoy_pct is not None:
            cur_p, prior_p = _find_yoy_pair(rev_s, prev_q)
            if cur_p is not None and prior_p and prior_p > 0:
                prev_yoy = (cur_p / prior_p - 1.0) * 100.0
                rev_accel_pp = round(rev_yoy_pct - prev_yoy, 2)

    gm_pct = None
    gm_delta_bps = None
    if latest_q and latest_q in gp_s and rev_s.get(latest_q, 0) > 0:
        gm_pct = round(gp_s[latest_q] / rev_s[latest_q] * 100.0, 2)
        cur_gp, yoy_gp = _find_yoy_pair(gp_s, latest_q)
        cur_rv, yoy_rv = _find_yoy_pair(rev_s, latest_q)
        if cur_gp is not None and yoy_gp is not None and yoy_rv and yoy_rv > 0:
            gm_delta_bps = round((gm_pct - (yoy_gp / yoy_rv * 100.0)) * 100.0, 1)

    om_pct = None
    om_delta_bps = None
    if latest_q and latest_q in op_s and rev_s.get(latest_q, 0) > 0:
        om_pct = round(op_s[latest_q] / rev_s[latest_q] * 100.0, 2)
        cur_op, yoy_op = _find_yoy_pair(op_s, latest_q)
        cur_rv, yoy_rv = _find_yoy_pair(rev_s, latest_q)
        if cur_op is not None and yoy_op is not None and yoy_rv and yoy_rv > 0:
            om_delta_bps = round((om_pct - (yoy_op / yoy_rv * 100.0)) * 100.0, 1)

    ttm_rev = _ttm_sum(rev_s)
    ttm_rd = _ttm_sum(rd_s)
    ttm_ocf = _ttm_sum(ocf_s)
    ttm_capex = _ttm_sum(capex_s)

    rd_to_rev = round(abs(ttm_rd) / ttm_rev * 100.0, 2) if (ttm_rd is not None and ttm_rev and ttm_rev > 0) else None
    fcf_margin = (
        round((ttm_ocf - abs(ttm_capex or 0.0)) / ttm_rev * 100.0, 2)
        if (ttm_ocf is not None and ttm_rev and ttm_rev > 0)
        else None
    )

    capex_to_rev = None
    if latest_q and latest_q in capex_s and rev_s.get(latest_q, 0) > 0:
        capex_to_rev = round(abs(capex_s[latest_q]) / rev_s[latest_q] * 100.0, 2)

    share_dilution = None
    latest_shares = None
    if shares_s:
        sh_dates = sorted(shares_s)
        latest_shares = shares_s[sh_dates[-1]]
    if latest_shares is None:
        latest_shares = _extract_latest_instant(us_gaap, SHARES_TAGS, "shares")
    if latest_q and latest_q in shares_s:
        cur_sh, yoy_sh = _find_yoy_pair(shares_s, latest_q)
        if cur_sh and yoy_sh and yoy_sh > 0:
            share_dilution = round((cur_sh / yoy_sh - 1.0) * 100.0, 2)

    cash = _extract_latest_instant(us_gaap, CASH_TAGS, "USD")
    debt = _extract_latest_instant(us_gaap, DEBT_TAGS, "USD")
    cash_to_debt = None
    if cash is not None:
        cash_to_debt = round(cash / debt, 2) if (debt and debt > 0) else 9.99

    # Submissions: 10-Q/10-K, 8-K, Form 4 within 45 days
    recent = (subs.get("filings") or {}).get("recent") or {}
    forms = recent.get("form") or []
    dates = recent.get("filingDate") or []
    accs = recent.get("accessionNumber") or []
    docs = recent.get("primaryDocument") or []
    cik_int = str(int(cik))
    cutoff = (datetime.now(timezone.utc) - timedelta(days=45)).strftime("%Y-%m-%d")

    latest_10q = None
    urls_8k: list[str] = []
    urls_f4: list[str] = []
    for form, fdate, acc, doc in zip(forms, dates, accs, docs):
        acc_nodash = str(acc).replace("-", "")
        url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{doc}" if doc else ""
        if form in ("10-Q", "10-K", "20-F") and latest_10q is None and url:
            latest_10q = url
        if str(fdate) >= cutoff and url:
            if form == "8-K" and len(urls_8k) < 4:
                urls_8k.append(url)
            elif form == "4" and len(urls_f4) < 4:
                urls_f4.append(url)

    proof_urls = [u for u in ([latest_10q] + urls_8k[:2] + urls_f4[:1]) if u]
    if not proof_urls:
        proof_urls = [f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}"]

    parsed = {
        "ticker": ticker,
        "cik": cik,
        "entity_name": subs.get("name") or title,
        "data_source": "sec_edgar",
        "as_of": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "latest_quarter_end": latest_q,
        "rev_yoy_pct": rev_yoy_pct,
        "rev_accel_pp": rev_accel_pp,
        "gross_margin_pct": gm_pct,
        "gross_margin_delta_bps": gm_delta_bps,
        "op_margin_pct": om_pct,
        "op_margin_delta_bps": om_delta_bps,
        "fcf_margin_pct": fcf_margin,
        "rd_to_rev_pct": rd_to_rev,
        "capex_to_rev_pct": capex_to_rev,
        "cash_to_debt": cash_to_debt,
        "share_dilution_yoy_pct": share_dilution,
        "ttm_rev_m": round(ttm_rev / 1e6, 1) if ttm_rev else None,
        "shares_m": round(latest_shares / 1e6, 2) if latest_shares else None,
        "cash_m": round(cash / 1e6, 1) if cash is not None else None,
        "debt_m": round(debt / 1e6, 1) if debt is not None else None,
        "recent_8k_count": len(urls_8k),
        "recent_form4_count": len(urls_f4),
        "recent_catalyst_count": len(urls_8k) + len(urls_f4),
        "latest_10q_url": latest_10q,
        "recent_8k_urls": urls_8k,
        "recent_form4_urls": urls_f4,
        "primary_proof_urls": proof_urls,
    }
    return enrich_with_valuation(parsed, live_price)


def _unavailable_edgar_facts(ticker: str, reason: str, as_of: str | None = None) -> dict[str, Any]:
    """Zero-fabrication sentinel returned when live SEC EDGAR data is absent (e.g. ETF or network error)."""
    sym = ticker.upper().strip()
    return {
        "ticker": sym,
        "cik": None,
        "entity_name": sym,
        "data_source": f"sec_edgar_unavailable ({reason})",
        "as_of": as_of or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "latest_quarter_end": None,
        "rev_yoy_pct": None,
        "rev_accel_pp": None,
        "gross_margin_pct": None,
        "gross_margin_delta_bps": None,
        "op_margin_pct": None,
        "op_margin_delta_bps": None,
        "fcf_margin_pct": None,
        "rd_to_rev_pct": None,
        "capex_to_rev_pct": None,
        "cash_to_debt": None,
        "share_dilution_yoy_pct": None,
        "ttm_rev_m": None,
        "shares_m": None,
        "cash_m": None,
        "debt_m": None,
        "market_cap_m": None,
        "enterprise_value_m": None,
        "ev_to_sales": None,
        "rule_of_40": None,
        "growth_adj_multiple": None,
        "underestimated_score": None,
        "recent_8k_count": 0,
        "recent_form4_count": 0,
        "recent_catalyst_count": 0,
        "latest_10q_url": None,
        "recent_8k_urls": [],
        "recent_form4_urls": [],
        "primary_proof_urls": [],
    }


def fetch_edgar_for_ticker(
    ticker: str,
    cache_dir: Path,
    mock: bool = False,
    timeout: int = 25,
    as_of: str | None = None,
    live_price: float | None = None,
) -> dict[str, Any]:
    sym = ticker.upper().strip()
    if mock:
        return mock_edgar_facts(sym, as_of=as_of, live_price=live_price)

    cache_path = cache_dir / f"{sym}.json"
    if cache_path.exists():
        age_sec = time.time() - cache_path.stat().st_mtime
        if age_sec < 86400:
            try:
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
                if cached.get("data_source") == "sec_edgar":
                    return enrich_with_valuation(cached, live_price)
            except json.JSONDecodeError:
                pass

    try:
        tmap = _load_ticker_map(cache_dir, timeout=timeout)
        meta = tmap.get(sym)
        if not meta:
            return _unavailable_edgar_facts(sym, "etf_or_unmapped", as_of=as_of)
        cik = meta["cik"]
        time.sleep(0.15)
        facts = _http_get_json(FACTS_URL.format(cik=cik), timeout=timeout)
        time.sleep(0.15)
        subs = _http_get_json(SUBMISSIONS_URL.format(cik=cik), timeout=timeout)
        parsed = _parse_company_facts(sym, cik, meta.get("title", ""), facts, subs, live_price=live_price)
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")
        return parsed
    except Exception as exc:  # noqa: BLE001 - never fabricate mock financials on live runs
        return _unavailable_edgar_facts(sym, type(exc).__name__, as_of=as_of)


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch SEC EDGAR fundamentals, R&D moat & filings")
    parser.add_argument("--tickers", required=True, help="Comma-separated tickers")
    parser.add_argument("--cache-dir", default="data/state/edgar_cache")
    parser.add_argument("--out", default="data/state/edgar_facts.json")
    parser.add_argument("--mock", action="store_true")
    args = parser.parse_args()

    cache_dir = Path(args.cache_dir)
    symbols = [t.strip().upper() for t in args.tickers.split(",") if t.strip()]
    results = {sym: fetch_edgar_for_ticker(sym, cache_dir, mock=args.mock) for sym in symbols}
    payload = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "mock" if args.mock else "sec_edgar",
        "tickers": results,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"written": str(out_path), "count": len(results)}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
