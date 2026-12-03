#!/usr/bin/env python3
"""v5.0 Grounding & Physics Compiler for Deliverable A and D.

Deterministically checks that prose is grounded in report_last_run.json /
latest_ingest.json and does not violate veto, stale-data, source-hygiene or
structure rules. Emits verify_report.json and exits non-zero on failure.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from diff_and_state import BLOCKED_SECONDARY_DOMAINS  # noqa: E402

A_REQUIRED_HEADINGS = [
    "今日真正變動", "操作裁決與一票否決", "今日思維更新",
    "1. 二階宏觀", "2. 跨資產", "2b. 組合層風險",
    "4. AI 技術", "5. 持倉條件式劇本", "6. 核心指標",
    "7. 決策帳本", "8. 世界局勢",
]
D_REQUIRED_TOKENS = [
    "GEOPOLITICS_ORDER", "TECH_SUBSTRATE", "ECONOMY_PRODUCTIVITY",
    "SOCIETY_DEMOGRAPHICS", "6-12M", "1-3Y", "3-5Y",
    "forecast_id", "Signposts", "Invalidation",
    "僅供框架校準", "不覆蓋每日風控否決碼",
]
AGGRESSIVE = [
    "立即加倉", "全力買進", "準備加倉", "現在就買", "直接加碼",
    "馬上加倉", "全面加碼", "马上加仓", "全力买入",
]
NEGATIONS = ["不", "未", "無", "禁止", "不存在", "不可", "別", "暫緩", "暫不", "先別"]
STALE_CORE = [
    "DGS10", "DFII10", "DGS2", "DGS3MO", "T10Y2Y", "SOFR", "IORB",
    "BAMLH0A0HYM2", "BAMLH0A3HYC", "BAMLC0A0CM", "HY_CREDIT_SPREAD",
]
A_ALPHA_HEADING = "9. 動態 Alpha"
ALPHA_NO_CANDIDATE = "今日無符合多線索收斂的候選標的。"


def _host(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _blocked(host: str) -> bool:
    return bool(host) and any(host == d or host.endswith("." + d) for d in BLOCKED_SECONDARY_DOMAINS)


def _walk_strings(value, out: list[str]) -> None:
    if isinstance(value, str):
        out.append(value)
    elif isinstance(value, dict):
        for v in value.values():
            _walk_strings(v, out)
    elif isinstance(value, list):
        for v in value:
            _walk_strings(v, out)


def collect_allowed_urls(*docs: dict | None) -> set[str]:
    strings: list[str] = []
    for doc in docs:
        if doc is not None:
            _walk_strings(doc, strings)
    urls = set()
    for s in strings:
        for m in re.finditer(r"https?://[^\s\"'<>)\]]+", s):
            urls.add(m.group(0).rstrip(".,;:"))
    return urls


def extract_urls(text: str) -> list[str]:
    urls = []
    for m in re.finditer(r"https?://[^\s\"'<>)\]]+", text):
        url = m.group(0).rstrip(".,;:")
        if url not in urls:
            urls.append(url)
    return urls


def numeric_tokens(text: str) -> list[str]:
    tokens = []
    for m in re.finditer(r"(?<![\w.])\d{1,3}(?:,\d{3})*(?:\.\d+)?%?", text):
        raw = m.group(0)
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
            continue
        norm = raw.rstrip("%").replace(",", "")
        if "." not in norm and len(norm) <= 2:
            continue  # section numbers and tiny counts are not grounding claims
        tokens.append(norm)
    return tokens


def check_urls(text: str, allowed: set[str], label: str, errors: list, warnings: list) -> None:
    for url in extract_urls(text):
        host = _host(url)
        if _blocked(host):
            errors.append(f"{label}: blocked secondary domain in deliverable: {url}")
            continue
        if not any(url.rstrip("/") == a.rstrip("/") or url in a or a in url for a in allowed):
            warnings.append(f"{label}: URL not found verbatim in report/ingest: {url}")


def check_veto(text: str, report: dict, errors: list) -> None:
    vetoes = report.get("veto_conditions") or []
    if not vetoes:
        return
    m = re.search(r"一句話裁[^：:]*[：:]?(.{0,500})", text, re.S)
    segment = m.group(1) if m else text[:600]
    for phrase in AGGRESSIVE:
        idx = segment.find(phrase)
        if idx < 0:
            continue
        window = segment[max(0, idx - 60): idx + len(phrase) + 30]
        if not any(n in window for n in NEGATIONS):
            codes = ",".join(str(v.get("code", "")) for v in vetoes)
            errors.append(
                f"A: aggressive wording '{phrase}' appears while vetoes are active ({codes}) "
                f"without a nearby negation"
            )


def check_stale(text: str, report: dict, errors: list) -> None:
    indicators = report.get("indicators") or {}
    for sid in STALE_CORE:
        info = indicators.get(sid)
        if not isinstance(info, dict) or info.get("freshness_status") != "STALE":
            continue
        value = info.get("latest_value")
        if value is None:
            continue
        value_str = f"{value:g}"
        latest = str(info.get("latest_date") or "")
        short_date = latest[5:].replace("-", "/") if len(latest) >= 10 else ""
        for line in text.splitlines():
            if value_str not in line:
                continue
            claims_today = any(k in line for k in [
                "今日最新", "今天剛", "剛公布", "最新打印", "最新變動",
                "今日變動", "今日新增", "今日出爐",
            ])
            if not claims_today:
                continue
            safe_markers = [latest, short_date, "STALE", "舊數據", "儀表板", "不得", "只報日期", "dashboard", "不是今日"]
            if not any(k in line for k in safe_markers if k):
                errors.append(
                    f"A: stale series {sid} value {value_str} ({latest}) is described as a fresh move without its date"
                )


def check_structure(a_text: str, d_text: str | None, errors: list) -> None:
    for heading in A_REQUIRED_HEADINGS:
        if heading not in a_text:
            errors.append(f"A: missing required section containing '{heading}'")
    if d_text is not None:
        normalized_d = d_text.replace("–", "-").replace("—", "-")
        for token in D_REQUIRED_TOKENS:
            if token not in normalized_d:
                errors.append(f"D: missing required token '{token}'")


def check_grounding(text: str, corpus: str, label: str, errors: list) -> None:
    for norm in numeric_tokens(text):
        if norm in corpus:
            continue
        # Percentage variants: 47.1% may be stored as 0.471 in the report.
        try:
            num = float(norm)
        except ValueError:
            errors.append(f"{label}: numeric claim not grounded in report/ingest: {norm}")
            continue
        variants = {
            f"{num:g}", f"{num/100:.6g}", f"{num*100:.6g}",
            f"{num:,.0f}", f"{num:,.1f}",
        }
        if any(v in corpus for v in variants):
            continue
        errors.append(f"{label}: numeric claim not grounded in report/ingest: {norm}")


def check_alpha_section(
    a_text: str,
    alpha_data: dict,
    errors: list,
    alpha_verify: dict | None = None,
) -> None:
    """v5.1/v6.0: Section 9 tickers must be screened, archetype-verified, multi-source & flag-honest."""
    if A_ALPHA_HEADING not in a_text:
        errors.append("A: missing required Section 9 Dynamic Watchlist Candidates")
        return
    section = a_text.split(A_ALPHA_HEADING, 1)[1]
    if ALPHA_NO_CANDIDATE in section:
        return
    candidates = alpha_data.get("candidates") if isinstance(alpha_data, dict) else []
    by_ticker = {str(c.get("ticker", "")).upper(): c for c in candidates or []}
    verify_by_ticker = {
        str(c.get("ticker", "")).upper(): c
        for c in ((alpha_verify or {}).get("candidates") or [])
    }
    section_urls = extract_urls(section)
    if len(section_urls) < 2:
        errors.append("A Section 9: fewer than 2 primary URLs cited")
    for url in section_urls:
        if _blocked(_host(url)):
            errors.append(f"A Section 9: blocked secondary domain {url}")
    mentioned = [t for t in by_ticker if re.search(r"\b" + re.escape(t) + r"\b", section, re.I)]
    if not mentioned:
        errors.append("A Section 9: no ticker found in alpha_screen_report.json")
        return
    for ticker in mentioned:
        c = by_ticker[ticker]
        if str(c.get("status", "")).upper() == "REJECT":
            errors.append(f"A Section 9: {ticker} was REJECT by alpha_screener.py")
        clues = [u for u in (c.get("clue_urls") or []) if u]
        if len(clues) < 2:
            errors.append(f"A Section 9: {ticker} has fewer than 2 independent clue URLs")
        for flag in c.get("flags") or []:
            if flag not in section:
                errors.append(f"A Section 9: {ticker} has {flag} but the flag is not disclosed")
        v = verify_by_ticker.get(ticker)
        if v:
            if str(v.get("deterministic_verdict", "")).upper() == "WEAK_OR_FAIL":
                errors.append(f"A Section 9: {ticker} failed archetype fact verification (WEAK_OR_FAIL)")
            arch_id = str(v.get("archetype_id") or "")
            if arch_id and arch_id not in section:
                errors.append(f"A Section 9: {ticker} missing verified archetype_id '{arch_id}'")


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Deliverable A/D grounding and physics rules")
    parser.add_argument("--report", required=True)
    parser.add_argument("--ingest", required=True)
    parser.add_argument("--brief-a", required=True)
    parser.add_argument("--brief-d")
    parser.add_argument("--alpha-report", help="v5.1: alpha_screen_report.json to validate Section 9")
    parser.add_argument("--alpha-verify", help="v6.0: alpha_verify_report.json for archetype fact verification")
    parser.add_argument("--out", default="verify_report.json")
    args = parser.parse_args()

    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    ingest = json.loads(Path(args.ingest).read_text(encoding="utf-8"))
    alpha_data = (
        json.loads(Path(args.alpha_report).read_text(encoding="utf-8"))
        if args.alpha_report and Path(args.alpha_report).exists()
        else None
    )
    alpha_verify = (
        json.loads(Path(args.alpha_verify).read_text(encoding="utf-8"))
        if args.alpha_verify and Path(args.alpha_verify).exists()
        else None
    )
    a_text = Path(args.brief_a).read_text(encoding="utf-8")
    d_text = Path(args.brief_d).read_text(encoding="utf-8") if args.brief_d and Path(args.brief_d).exists() else None

    errors: list[str] = []
    warnings: list[str] = []
    allowed = collect_allowed_urls(report, ingest, alpha_data, alpha_verify)
    corpus_parts = [json.dumps(report, ensure_ascii=False), json.dumps(ingest, ensure_ascii=False)]
    if alpha_data is not None:
        corpus_parts.append(json.dumps(alpha_data, ensure_ascii=False))
    if alpha_verify is not None:
        corpus_parts.append(json.dumps(alpha_verify, ensure_ascii=False))
    corpus = "\n".join(corpus_parts)

    check_urls(a_text, allowed, "A", errors, warnings)
    if d_text:
        check_urls(d_text, allowed, "D", errors, warnings)
    check_veto(a_text, report, errors)
    check_stale(a_text, report, errors)
    check_structure(a_text, d_text, errors)
    check_grounding(a_text, corpus, "A", errors)
    if d_text:
        check_grounding(d_text, corpus, "D", errors)
    if alpha_data is not None:
        check_alpha_section(a_text, alpha_data, errors, alpha_verify=alpha_verify)

    result = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "passed": not errors,
        "errors": errors,
        "warnings": warnings,
        "counts": {"errors": len(errors), "warnings": len(warnings),
                   "allowed_urls": len(allowed), "deliverable_d_checked": bool(d_text)},
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
