#!/usr/bin/env python3
"""v6.0 Tier-1 SEC EDGAR fundamental & filing fetcher (stdlib only).

Queries official SEC EDGAR APIs (company_tickers, companyfacts XBRL, submissions)
with 24h local caching, respectful rate limiting, and deterministic mock fallback
for offline CI / replay evaluation.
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
    "MacroPulseAgent/6.0 (contact: research@example.org)",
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
CASH_TAGS = [
    "CashAndCashEquivalentsAtCarryingValue",
    "CashCashEquivalentsAndShortTermInvestments",
    "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
]
DEBT_TAGS = ["LongTermDebt", "LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"]
CAPEX_TAGS = ["PaymentsToAcquirePropertyPlantAndEquipment"]
SHARES_TAGS = ["WeightedAverageNumberOfDilutedSharesOutstanding"]

MOCK_EDGAR_PROFILES: dict[str, dict[str, Any]] = {
    "ETN": {"rev_yoy_pct": 14.2, "rev_accel_pp": 3.4, "gross_margin_pct": 38.6, "gross_margin_delta_bps": 165.0, "op_margin_pct": 20.1, "op_margin_delta_bps": 190.0, "capex_to_rev_pct": 3.4, "cash_to_debt": 0.45, "share_dilution_yoy_pct": -0.8, "recent_8k_count": 2, "recent_form4_count": 2},
    "VRT": {"rev_yoy_pct": 26.8, "rev_accel_pp": 7.5, "gross_margin_pct": 37.2, "gross_margin_delta_bps": 240.0, "op_margin_pct": 18.4, "op_margin_delta_bps": 280.0, "capex_to_rev_pct": 2.9, "cash_to_debt": 0.52, "share_dilution_yoy_pct": 0.4, "recent_8k_count": 3, "recent_form4_count": 1},
    "PWR": {"rev_yoy_pct": 18.5, "rev_accel_pp": 4.2, "gross_margin_pct": 15.8, "gross_margin_delta_bps": 110.0, "op_margin_pct": 7.9, "op_margin_delta_bps": 95.0, "capex_to_rev_pct": 2.3, "cash_to_debt": 0.38, "share_dilution_yoy_pct": 0.9, "recent_8k_count": 2, "recent_form4_count": 1},
    "CRWD": {"rev_yoy_pct": 28.4, "rev_accel_pp": 1.8, "gross_margin_pct": 75.5, "gross_margin_delta_bps": 120.0, "op_margin_pct": 19.2, "op_margin_delta_bps": 210.0, "capex_to_rev_pct": 6.1, "cash_to_debt": 4.2, "share_dilution_yoy_pct": 2.1, "recent_8k_count": 2, "recent_form4_count": 2},
    "PANW": {"rev_yoy_pct": 16.4, "rev_accel_pp": 2.1, "gross_margin_pct": 74.6, "gross_margin_delta_bps": 90.0, "op_margin_pct": 24.5, "op_margin_delta_bps": 180.0, "capex_to_rev_pct": 2.1, "cash_to_debt": 3.1, "share_dilution_yoy_pct": 1.2, "recent_8k_count": 2, "recent_form4_count": 1},
    "ANET": {"rev_yoy_pct": 21.7, "rev_accel_pp": 4.6, "gross_margin_pct": 64.8, "gross_margin_delta_bps": 140.0, "op_margin_pct": 42.3, "op_margin_delta_bps": 220.0, "capex_to_rev_pct": 1.4, "cash_to_debt": 12.0, "share_dilution_yoy_pct": 0.3, "recent_8k_count": 1, "recent_form4_count": 2},
    "KLAC": {"rev_yoy_pct": 23.1, "rev_accel_pp": 5.8, "gross_margin_pct": 61.5, "gross_margin_delta_bps": 130.0, "op_margin_pct": 39.8, "op_margin_delta_bps": 210.0, "capex_to_rev_pct": 3.0, "cash_to_debt": 0.78, "share_dilution_yoy_pct": -1.1, "recent_8k_count": 1, "recent_form4_count": 1},
    "CEG": {"rev_yoy_pct": 15.6, "rev_accel_pp": 3.9, "gross_margin_pct": 26.4, "gross_margin_delta_bps": 190.0, "op_margin_pct": 17.5, "op_margin_delta_bps": 240.0, "capex_to_rev_pct": 9.8, "cash_to_debt": 0.42, "share_dilution_yoy_pct": -0.9, "recent_8k_count": 2, "recent_form4_count": 1},
    "GRID": {"rev_yoy_pct": 12.0, "rev_accel_pp": 2.4, "gross_margin_pct": 31.0, "gross_margin_delta_bps": 95.0, "op_margin_pct": 14.0, "op_margin_delta_bps": 110.0, "capex_to_rev_pct": 4.0, "cash_to_debt": 0.65, "share_dilution_yoy_pct": 0.5, "recent_8k_count": 1, "recent_form4_count": 1},
    "TRAP": {"rev_yoy_pct": -4.2, "rev_accel_pp": -6.0, "gross_margin_pct": 28.0, "gross_margin_delta_bps": -310.0, "op_margin_pct": -2.5, "op_margin_delta_bps": -400.0, "capex_to_rev_pct": 5.5, "cash_to_debt": 0.12, "share_dilution_yoy_pct": 9.4, "recent_8k_count": 0, "recent_form4_count": 0},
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


def mock_edgar_facts(ticker: str, as_of: str | None = None) -> dict[str, Any]:
    sym = ticker.upper()
    seed = sum(ord(ch) for ch in sym)
    base = MOCK_EDGAR_PROFILES.get(sym)
    if base is None:
        base = {
            "rev_yoy_pct": round(6.0 + (seed % 14), 2),
            "rev_accel_pp": round(-1.5 + (seed % 7) * 0.9, 2),
            "gross_margin_pct": round(32.0 + (seed % 30), 2),
            "gross_margin_delta_bps": round(-40.0 + (seed % 11) * 25.0, 1),
            "op_margin_pct": round(10.0 + (seed % 20), 2),
            "op_margin_delta_bps": round(-30.0 + (seed % 10) * 30.0, 1),
            "capex_to_rev_pct": round(2.5 + (seed % 6), 2),
            "cash_to_debt": round(0.30 + (seed % 12) * 0.15, 2),
            "share_dilution_yoy_pct": round(-1.0 + (seed % 5) * 0.8, 2),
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
    return out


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
    """Return {end_date: value} for standalone 3-month quarterly periods."""
    by_end: dict[str, tuple[str, float]] = {}
    for tag in tags:
        node = us_gaap.get(tag)
        if not isinstance(node, dict):
            continue
        rows = (node.get("units") or {}).get(unit) or []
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
        if len(by_end) >= 5:
            break
    return {k: v[1] for k, v in sorted(by_end.items())}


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


def _parse_company_facts(ticker: str, cik: str, title: str, facts: dict[str, Any], subs: dict[str, Any]) -> dict[str, Any]:
    us_gaap = (facts.get("facts") or {}).get("us-gaap") or {}
    rev_s = _extract_quarterly_series(us_gaap, REV_TAGS, "USD")
    gp_s = _extract_quarterly_series(us_gaap, GP_TAGS, "USD")
    if not gp_s and rev_s:
        cor_s = _extract_quarterly_series(us_gaap, COR_TAGS, "USD")
        gp_s = {d: rev_s[d] - cor_s[d] for d in rev_s if d in cor_s}
    op_s = _extract_quarterly_series(us_gaap, OP_TAGS, "USD")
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

    capex_to_rev = None
    if latest_q and latest_q in capex_s and rev_s.get(latest_q, 0) > 0:
        capex_to_rev = round(abs(capex_s[latest_q]) / rev_s[latest_q] * 100.0, 2)

    share_dilution = None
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

    return {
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
        "capex_to_rev_pct": capex_to_rev,
        "cash_to_debt": cash_to_debt,
        "share_dilution_yoy_pct": share_dilution,
        "recent_8k_count": len(urls_8k),
        "recent_form4_count": len(urls_f4),
        "recent_catalyst_count": len(urls_8k) + len(urls_f4),
        "latest_10q_url": latest_10q,
        "recent_8k_urls": urls_8k,
        "recent_form4_urls": urls_f4,
        "primary_proof_urls": proof_urls,
    }


def fetch_edgar_for_ticker(
    ticker: str,
    cache_dir: Path,
    mock: bool = False,
    timeout: int = 25,
    as_of: str | None = None,
) -> dict[str, Any]:
    sym = ticker.upper().strip()
    if mock:
        return mock_edgar_facts(sym, as_of=as_of)

    cache_path = cache_dir / f"{sym}.json"
    if cache_path.exists():
        age_sec = time.time() - cache_path.stat().st_mtime
        if age_sec < 86400:
            try:
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
                if cached.get("data_source") == "sec_edgar":
                    return cached
            except json.JSONDecodeError:
                pass

    try:
        tmap = _load_ticker_map(cache_dir, timeout=timeout)
        meta = tmap.get(sym)
        if not meta:
            out = mock_edgar_facts(sym, as_of=as_of)
            out["data_source"] = "etf_or_unmapped_fallback"
            return out
        cik = meta["cik"]
        time.sleep(0.15)
        facts = _http_get_json(FACTS_URL.format(cik=cik), timeout=timeout)
        time.sleep(0.15)
        subs = _http_get_json(SUBMISSIONS_URL.format(cik=cik), timeout=timeout)
        parsed = _parse_company_facts(sym, cik, meta.get("title", ""), facts, subs)
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")
        return parsed
    except Exception as exc:  # noqa: BLE001 - graceful fallback for ETFs / network outages
        out = mock_edgar_facts(sym, as_of=as_of)
        out["data_source"] = f"fallback ({type(exc).__name__})"
        return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch SEC EDGAR fundamentals & filings")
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
