#!/usr/bin/env python3
"""v5.0 deterministic primary-feed fetcher (stdlib only, concurrent).

Produces akeleton JSON for latest_ingest.json. LLM Collector only enriches
open-web event signals; fixed URL/fixed format sources are handled here.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import html
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

try:
    from schemas.ingest_schema import load_simple_yaml
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from schemas.ingest_schema import load_simple_yaml

UA = {"User-Agent": "Mozilla/5.0 (compatible; MacroPulseAgent/5.0; +https://github.com/kenjeii/financial-anaylsis-agent-workflow)"}

FRED_DAILY = [
    "DGS3MO", "DGS2", "T10Y2Y", "DFEDTARU", "BAMLH0A0HYM2", "BAMLH0A3HYC",
    "BAMLC0A0CM", "RRPONTSYD", "SOFR", "IORB", "VIXCLS", "VXNCLS",
    "DEXJPUS", "DHHNGSP", "DCOILWTICO", "DTWEXBGS",
]
FRED_LONG_DAILY = ["DGS10", "DFII10"]
FRED_WEEKLY = ["WALCL", "WDTGAL", "WRESBAL", "ICSA", "CCSA"]
FRED_SLOW = ["DRCCLACBS", "DRCLACBS", "WPU1174", "PCOPPUSDM", "TRUCKD11"]

FUND_KEYS = [
    "ibit_m", "fbtc_m", "bitb_m", "arkb_m", "btco_m", "ezbc_m",
    "brrr_m", "hodl_m", "btcw_m", "msbt_m", "gbtc_m", "btc_m",
]

POLY_KEYWORDS = re.compile(
    r"fed|rate|inflation|senate|house|president|election|prime minister|"
    r"tariff|ceasefire|war|government|shutdown|oil|china|taiwan|ukraine|gaza|"
    r"\bai\b|\bagi\b|openai|anthropic|gemini|nvidia|robot|humanoid|autonomous|"
    r"nuclear|fusion|quantum|spacex|semiconductor|chip|recession|gdp",
    re.I,
)
POLY_SPORT = re.compile(r"\bvs\.?\b|map winner|match|tour|game \d|handicap|dota|counter-strike|nba|nfl|mlb|ufc", re.I)
FRONTIER_TECH_KW = re.compile(
    r"\bagi\b|reasoning|agent|agentic|robot|humanoid|embodied|\bvla\b|world model|"
    r"test-time|inference|scaling|open-weight|manipulation|dexterous|autonomous|"
    r"nuclear|smr|fusion|grid|photonics|quantum",
    re.I,
)


def fetch(url: str, timeout: int) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def cosd(now: dt.datetime, days: int) -> str:
    return (now - dt.timedelta(days=days)).strftime("%Y-%m-%d")


def _num(token: str):
    token = token.strip()
    if token in ("", "-", "—", "N/A"):
        return None
    neg = token.startswith("(") and token.endswith(")")
    value = token.strip("()").replace(",", "")
    try:
        out = float(value)
    except ValueError:
        return None
    return -out if neg else out


def parse_farside(text: str) -> list[dict]:
    plain = html.unescape(re.sub(r"<[^>]+>", "\n", text))
    lines = [ln.strip() for ln in plain.splitlines() if ln.strip()]
    date_re = re.compile(r"^(\d{1,2} [A-Za-z]{3} \d{4})$")
    value_re = re.compile(r"^(?:\([\d,]+(?:\.\d+)?\)|-?[\d,]+(?:\.\d+)?|-)$")
    rows: list[dict] = []
    i = 0
    while i < len(lines):
        m = date_re.match(lines[i])
        if not m:
            i += 1
            continue
        values: list[float | None] = []
        j = i + 1
        while j < len(lines) and len(values) < 13:
            if date_re.match(lines[j]):
                break
            if value_re.match(lines[j]):
                values.append(_num(lines[j]))
            j += 1
        if len(values) == 13:
            try:
                date_iso = dt.datetime.strptime(m.group(1), "%d %b %Y").strftime("%Y-%m-%d")
            except ValueError:
                i = j
                continue
            row = {"date": date_iso, "total_m": values[12]}
            row.update(dict(zip(FUND_KEYS, values[:12])))
            row["note"] = "Parsed by fetch_feeds.py from Farside table (12 fund columns + total)."
            rows.append(row)
        i = j if j > i else i + 1
    rows.reverse()
    return rows[:4]


def parse_rss(text: str) -> list[dict]:
    out = []
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return out

    def _strip_html(raw: str) -> str:
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw or ""))).strip()

    def _child_text(node: ET.Element, local_names: tuple[str, ...]) -> str:
        for child in node:
            tag = child.tag.split("}", 1)[-1].lower()
            if tag in local_names:
                txt = (child.text or "").strip()
                if txt:
                    return txt
                if tag == "link" and child.attrib.get("href"):
                    return str(child.attrib["href"]).strip()
        return ""

    for node in root.iter():
        local = node.tag.split("}", 1)[-1].lower()
        if local not in ("item", "entry"):
            continue
        title = _strip_html(_child_text(node, ("title",)))
        if not title:
            continue
        link = _child_text(node, ("link", "id"))
        pub = _child_text(node, ("pubdate", "date", "updated", "published"))
        desc = _strip_html(_child_text(node, ("description", "summary", "content")))
        out.append({
            "title": title,
            "url": link,
            "published_date": pub[:30] if pub else "",
            "summary": desc[:280],
        })
    return out


def _iso_date(raw: str) -> str:
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw or ""):
        return raw
    for fmt in ("%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return dt.datetime.strptime(raw[:30], fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")


def build_skeleton(base: dict, now: dt.datetime) -> dict:
    return {
        "generated_utc": now.isoformat(),
        "date": now.strftime("%Y-%m-%d"),
        "mode": "network",
        "fred_csvs": dict(base.get("fred_csvs") or {}),
        "btc_etf_flows": list(base.get("btc_etf_flows") or []),
        "candidate_signals": list(base.get("candidate_signals") or []),
        "horizon_signals": list(base.get("horizon_signals") or []),
        "forecast_market_snapshots": list(base.get("forecast_market_snapshots") or []),
        "structured_canaries": dict(base.get("structured_canaries") or {}),
        "feed_errors": [],
        "sources_status": {},
    }


def task_fred(sid: str, lookback: int, timeout: int) -> tuple[str, str | None, str | None]:
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?" + urllib.parse.urlencode(
        {"id": sid, "cosd": cosd(dt.datetime.now(dt.timezone.utc), lookback)}
    )
    try:
        text = fetch(url, timeout)
        lines = [ln for ln in text.splitlines() if ln.strip()]
        if len(lines) < 2 or not lines[0].lower().startswith("observation_date,"):
            return sid, None, "empty_or_invalid_csv"
        return sid, "\n".join(lines) + "\n", None
    except Exception as exc:  # noqa: BLE001
        return sid, None, f"{type(exc).__name__}: {exc}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch deterministic primary feeds concurrently")
    parser.add_argument("--out", default="feed_skeleton.json")
    parser.add_argument("--base-ingest")
    parser.add_argument("--config", default="agent_config.yaml")
    parser.add_argument("--date")
    parser.add_argument("--timeout", type=int, default=25)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--skip-network", action="store_true")
    args = parser.parse_args()

    now = dt.datetime.now(dt.timezone.utc)
    config = load_simple_yaml(args.config) if Path(args.config).exists() else {}
    base = {}
    if args.base_ingest and Path(args.base_ingest).exists():
        base = json.loads(Path(args.base_ingest).read_text(encoding="utf-8"))
    skeleton = build_skeleton(base, now)
    if args.date:
        skeleton["date"] = args.date

    if args.skip_network:
        skeleton["mode"] = "skip-network"
        skeleton["feed_errors"].append({"source": "ALL", "status": "SKIPPED",
                                        "error": "--skip-network: reused base ingest skeleton"})
        skeleton["sources_status"]["ALL"] = "SKIPPED"
        Path(args.out).write_text(json.dumps(skeleton, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"written": args.out, "mode": "skip-network",
                          "feed_errors": len(skeleton["feed_errors"])}, ensure_ascii=False, indent=2))
        return 0

    endpoints = (config.get("sources") or {}).get("endpoints") or {}

    # FRED — always concurrent.
    fred_jobs = [(sid, 100) for sid in FRED_DAILY]
    fred_jobs += [(sid, 450) for sid in FRED_LONG_DAILY]
    fred_jobs += [(sid, 180) for sid in FRED_WEEKLY]
    fred_jobs += [(sid, 450) for sid in FRED_SLOW]
    fred_ok = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(task_fred, sid, lookback, args.timeout) for sid, lookback in fred_jobs]
        for fut in concurrent.futures.as_completed(futures):
            sid, text, err = fut.result()
            if text:
                skeleton["fred_csvs"][sid] = text
                fred_ok += 1
            else:
                skeleton["feed_errors"].append({"source": f"FRED:{sid}", "status": "ERROR", "error": err})
    skeleton["sources_status"]["FRED"] = f"OK {fred_ok}/{len(fred_jobs)}"

    def simple_job(name: str, url: str, parser):
        try:
            return name, parser(fetch(url, args.timeout)), None
        except Exception as exc:  # noqa: BLE001
            return name, None, f"{type(exc).__name__}: {exc}"

    jobs = [
        ("FARSIDE", "https://farside.co.uk/btc/", parse_farside),
        ("FED_RSS", "https://www.federalreserve.gov/feeds/press_monetary.xml", parse_rss),
        ("CISA_KEV", "https://cve.now/feed?filter=kev", parse_rss),
        ("HN", "https://hn.algolia.com/api/v1/search_by_date?tags=story&numericFilters=points%3E150", json.loads),
        ("HF", "https://huggingface.co/api/daily_papers", json.loads),
        ("DEFI_LLAMA", "https://stablecoins.llama.fi/stablecoincharts/all", json.loads),
        ("METACULUS", endpoints.get("metaculus") or "https://www.metaculus.com/api2/questions/?status=open&order_by=-activity&limit=20", json.loads),
        ("POLYMARKET", endpoints.get("polymarket") or "https://gamma-api.polymarket.com/markets?active=true&closed=false&limit=20&order=volume24hr&ascending=false", json.loads),
        ("NBER", endpoints.get("nber") or "https://www.nber.org/rss/new.xml", parse_rss),
        ("BIS", endpoints.get("bis") or "https://www.bis.org/doclist/wppubls.rss", parse_rss),
        ("ARXIV_AI", endpoints.get("arxiv_ai") or "https://rss.arxiv.org/rss/cs.AI", parse_rss),
        ("ARXIV_ROBOTICS", endpoints.get("arxiv_robotics") or "https://rss.arxiv.org/rss/cs.RO", parse_rss),
        ("EIA_ENERGY", endpoints.get("eia_energy") or "https://www.eia.gov/rss/todayinenergy.xml", parse_rss),
    ]
    results: dict[str, object] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(simple_job, name, url, parser) for name, url, parser in jobs]
        for fut in concurrent.futures.as_completed(futures):
            name, data, err = fut.result()
            if err:
                skeleton["feed_errors"].append({"source": name, "status": "ERROR", "error": err})
                skeleton["sources_status"][name] = "ERROR"
            else:
                results[name] = data
                skeleton["sources_status"][name] = "OK"

    # Farside
    if "FARSIDE" in results:
        rows = results["FARSIDE"]
        if isinstance(rows, list) and len(rows) >= 1:
            skeleton["btc_etf_flows"] = rows[:4]
        else:
            skeleton["feed_errors"].append({"source": "FARSIDE", "status": "ERROR", "error": "parsed fewer than 1 row"})
    elif not skeleton["btc_etf_flows"]:
        skeleton["feed_errors"].append({"source": "FARSIDE", "status": "ERROR", "error": "no rows and no base fallback"})

    # Fed RSS
    if "FED_RSS" in results:
        for item in results["FED_RSS"][:6]:
            skeleton["candidate_signals"].append({
                "title": f"Federal Reserve monetary release: {item['title']}",
                "url": "https://www.federalreserve.gov/feeds/press_monetary.xml",
                "source": "Federal Reserve (primary)",
                "published_date": _iso_date(item.get("published_date", "")),
                "score": 7 if re.search(r"rate|monetary|balance sheet|discount", item["title"], re.I) else 5,
                "mechanism": "official monetary policy release",
                "assets": ["SGOV", "QQQ", "GLD"],
            })

    # CISA KEV
    if "CISA_KEV" in results:
        for item in results["CISA_KEV"][:10]:
            skeleton["candidate_signals"].append({
                "title": f"CISA KEV: {item['title']}",
                "url": "https://cve.now/feed?filter=kev",
                "source": "CISA KEV via cve.now",
                "published_date": _iso_date(item.get("published_date", "")),
                "score": 9,
                "mechanism": "actively exploited / binding patch urgency",
                "assets": ["CIBR"],
            })

    # Hacker News
    if "HN" in results:
        hits = results["HN"].get("hits", []) if isinstance(results["HN"], dict) else []
        for h in hits[:8]:
            points = int(h.get("points") or 0)
            if points < 150:
                continue
            skeleton["candidate_signals"].append({
                "title": f"HN {points}pts: {h.get('title', '')}",
                "url": f"https://news.ycombinator.com/item?id={h.get('objectID', '')}",
                "source": "Hacker News",
                "published_date": str(h.get("created_at", ""))[:10],
                "score": 8 if points >= 1000 else 6,
                "mechanism": "technology radar",
                "assets": ["QQQ", "NVDA"],
            })

    # Hugging Face daily papers — v7.0 promotes genuine AGI/robotics/reasoning breakthroughs to horizon_signals
    if "HF" in results:
        papers = results["HF"] if isinstance(results["HF"], list) else []
        for paper in papers[:8]:
            title = str(paper.get("title") or (paper.get("paper") or {}).get("title") or "")
            summary = str(paper.get("summary") or (paper.get("paper") or {}).get("summary") or "")
            pid = str((paper.get("paper") or {}).get("id") or paper.get("id") or "")
            paper_url = f"https://huggingface.co/papers/{pid}" if pid else "https://huggingface.co/papers"
            is_frontier = bool(FRONTIER_TECH_KW.search(f"{title} {summary}"))
            if is_frontier:
                skeleton["horizon_signals"].append({
                    "pillar": "TECH_SUBSTRATE",
                    "horizon": "1-3Y",
                    "score": 8,
                    "title": f"HF frontier paper: {title}",
                    "url": paper_url,
                    "source": "Hugging Face daily papers (primary)",
                    "published_date": skeleton["date"],
                    "summary": summary[:280],
                })
            else:
                skeleton["candidate_signals"].append({
                    "title": f"HF daily paper: {title}",
                    "url": paper_url,
                    "source": "Hugging Face daily papers",
                    "published_date": skeleton["date"],
                    "score": 5,
                    "mechanism": "RADAR_BELOW_7",
                    "assets": ["QQQ"],
                })

    # DefiLlama stablecoins
    if "DEFI_LLAMA" in results:
        rows = results["DEFI_LLAMA"]
        if isinstance(rows, list) and len(rows) >= 8:
            cur = float(rows[-1].get("totalCirculatingUSD", {}).get("peggedUSD", 0))
            prev = float(rows[-8].get("totalCirculatingUSD", {}).get("peggedUSD", 0))
            skeleton["structured_canaries"].update({
                "stablecoin_total_bn": round(cur / 1e9, 2),
                "stablecoin_7d_chg_bn": round((cur - prev) / 1e9, 2),
                "stablecoin_as_of_unix": str(rows[-1].get("date")),
                "source": "DefiLlama stablecoincharts/all (fetch_feeds.py)",
            })

    # Polymarket calibrated snapshots
    if "POLYMARKET" in results:
        markets = results["POLYMARKET"] if isinstance(results["POLYMARKET"], list) else []
        for m in markets:
            question = str(m.get("question") or "")
            if not POLY_KEYWORDS.search(question) or POLY_SPORT.search(question):
                continue
            try:
                outs = json.loads(m.get("outcomes", "[]"))
                prices = json.loads(m.get("outcomePrices", "[]"))
            except (TypeError, ValueError):
                continue
            if not outs or not prices:
                continue
            idx = next((i for i, o in enumerate(outs) if str(o).lower() == "yes"), 0)
            if re.search(r"\bai\b|\bagi\b|openai|anthropic|gemini|nvidia|robot|humanoid|autonomous|nuclear|fusion|quantum|spacex|chip|semiconductor", question, re.I):
                pillar = "TECH_SUBSTRATE"
                horizon = "1-3Y"
            elif re.search(r"fed|rate|inflation|oil|recession|gdp", question, re.I):
                pillar = "ECONOMY_PRODUCTIVITY"
                horizon = "6-12M"
            else:
                pillar = "GEOPOLITICS_ORDER"
                horizon = "1-3Y"
            skeleton["forecast_market_snapshots"].append({
                "id": f"polymarket-{m.get('id')}",
                "title": question,
                "source": "Polymarket",
                "url": "https://polymarket.com/market/" + str(m.get("slug") or m.get("id")),
                "pillar": pillar,
                "horizon": horizon,
                "prob_pct": round(float(prices[idx]) * 100, 2),
                "as_of": skeleton["date"],
            })

    # arXiv AI & Robotics + EIA Energy frontier primary feeds (v7.0)
    for name, src_label in (
        ("ARXIV_AI", "arXiv cs.AI (primary)"),
        ("ARXIV_ROBOTICS", "arXiv cs.RO Robotics (primary)"),
        ("EIA_ENERGY", "US EIA Today in Energy (primary)"),
    ):
        if name not in results:
            continue
        kept_cnt = 0
        for item in results[name]:
            if kept_cnt >= 4:
                break
            title = item.get("title", "")
            summary = item.get("summary", "")
            if name != "EIA_ENERGY" and not FRONTIER_TECH_KW.search(f"{title} {summary}"):
                continue
            skeleton["horizon_signals"].append({
                "pillar": "TECH_SUBSTRATE",
                "horizon": "1-3Y" if name != "EIA_ENERGY" else "6-12M",
                "score": 8,
                "title": f"{name}: {title}",
                "url": item.get("url") or "https://arxiv.org/",
                "source": src_label,
                "published_date": _iso_date(item.get("published_date", "")),
                "summary": summary[:280],
            })
            kept_cnt += 1

    # NBER / BIS horizon research
    for name, pillar in (("NBER", "ECONOMY_PRODUCTIVITY"), ("BIS", "ECONOMY_PRODUCTIVITY")):
        if name not in results:
            continue
        for item in results[name][:6]:
            title = item.get("title", "")
            p = "SOCIETY_DEMOGRAPHICS" if re.search(r"household|demograph|labor|social|inequality", title, re.I) else pillar
            skeleton["horizon_signals"].append({
                "pillar": p,
                "horizon": "3-5Y",
                "score": 8,
                "title": f"{name}: {title}",
                "url": item.get("url") or (endpoints.get(name.lower()) or "https://www.nber.org/rss/new.xml"),
                "source": f"{name} (primary research feed)",
                "published_date": _iso_date(item.get("published_date", "")),
                "summary": item.get("summary", "")[:280],
            })

    # Metaculus API v2 parser (v7.0: actually extracts calibrated binary probabilities)
    if "METACULUS" in results and isinstance(results["METACULUS"], dict):
        parsed_meta = 0
        for q in (results["METACULUS"].get("results") or [])[:20]:
            title = str(q.get("title") or "")
            if not title:
                continue
            prob = None
            cp = (q.get("community_prediction") or {}).get("full") or {}
            if cp.get("q2") is not None:
                prob = float(cp["q2"])
            else:
                aggs = ((q.get("question") or {}).get("aggregations") or {}).get("recency_weighted") or {}
                centers = (aggs.get("latest") or {}).get("centers") or []
                if centers:
                    prob = float(centers[0])
            if prob is None or not (0.0 <= prob <= 1.0):
                continue
            if FRONTIER_TECH_KW.search(title):
                pillar = "TECH_SUBSTRATE"
            elif re.search(r"gdp|inflation|rate|recession|economy|labor", title, re.I):
                pillar = "ECONOMY_PRODUCTIVITY"
            elif re.search(r"demograph|population|health|longevity|society", title, re.I):
                pillar = "SOCIETY_DEMOGRAPHICS"
            else:
                pillar = "GEOPOLITICS_ORDER"
            qid = q.get("id")
            qurl = q.get("page_url") or (f"https://www.metaculus.com/questions/{qid}/" if qid else "https://www.metaculus.com/")
            if qurl.startswith("/"):
                qurl = "https://www.metaculus.com" + qurl
            skeleton["forecast_market_snapshots"].append({
                "id": f"metaculus-{qid}",
                "title": title,
                "source": "Metaculus",
                "url": qurl,
                "pillar": pillar,
                "horizon": "1-3Y",
                "prob_pct": round(prob * 100.0, 2),
                "as_of": skeleton["date"],
            })
            parsed_meta += 1
        skeleton["sources_status"]["METACULUS"] = f"OK ({parsed_meta} parsed)"

    # De-duplicate by URL+title while preserving order.
    for key in ("candidate_signals", "horizon_signals", "forecast_market_snapshots"):
        seen = set()
        deduped = []
        for item in skeleton[key]:
            fp = (str(item.get("url", "")), str(item.get("title", "")))
            if fp in seen:
                continue
            seen.add(fp)
            deduped.append(item)
        skeleton[key] = deduped

    Path(args.out).write_text(json.dumps(skeleton, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "written": args.out,
        "mode": "network",
        "fred_series": len(skeleton["fred_csvs"]),
        "farside_rows": len(skeleton["btc_etf_flows"]),
        "candidate_signals": len(skeleton["candidate_signals"]),
        "horizon_signals": len(skeleton["horizon_signals"]),
        "forecast_snapshots": len(skeleton["forecast_market_snapshots"]),
        "feed_errors": len(skeleton["feed_errors"]),
        "sources_status": skeleton["sources_status"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
