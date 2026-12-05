#!/usr/bin/env python3
"""v5.1 replay evaluation: schema -> engine -> alpha convergence -> health -> compiler.

Runs three fixtures and writes results/latest/eval_scorecard.json.
Exits non-zero if any fixture fails.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from schemas.ingest_schema import load_simple_yaml  # noqa: E402

SERIES_BASE = {
    "DGS3MO": 4.32, "DGS2": 4.74, "DGS10": 4.93, "DFII10": 2.78,
    "T10Y2Y": 0.19, "DFEDTARU": 4.00, "BAMLH0A0HYM2": 3.60,
    "BAMLH0A3HYC": 13.71, "BAMLC0A0CM": 0.96, "SOFR": 4.03,
    "IORB": 3.90, "VIXCLS": 21.96, "VXNCLS": 30.46,
    "DEXJPUS": 159.28, "DHHNGSP": 3.30, "DCOILWTICO": 82.24,
    "DTWEXBGS": 123.9881, "RRPONTSYD": 0.57, "ICSA": 189000.0,
    "CCSA": 1697000.0, "WALCL": 6732044.0, "WDTGAL": 923563.0,
    "WRESBAL": 2963667.0, "DRCCLACBS": 2.83, "DRCLACBS": 2.62,
    "WPU1174": 442.392, "PCOPPUSDM": 14507.97, "TRUCKD11": 113.7,
}
WEEKLY = {"WALCL", "WDTGAL", "WRESBAL", "ICSA", "CCSA"}
MONTHLY = {"DRCCLACBS", "DRCLACBS", "WPU1174", "PCOPPUSDM", "TRUCKD11"}

SYMBOL_BASE = {
    "SGOV": 100.4, "GLD": 330.6, "QQQ": 670.0, "NVDA": 156.4,
    "CIBR": 101.3, "SOFI": 13.85, "UUP": 29.91, "HYG": 76.24,
    "IEF": 90.52, "SMH": 467.1, "IGV": 99.81, "CPER": 24.8,
    "XLU": 43.89, "GRID": 161.2, "TLT": 79.88, "KRE": 58.4,
    "FXY": 56.98, "RSP": 294.7, "SPY": 670.5, "IWM": 275.5,
    "LQD": 111.2, "IBIT": 61.5, "TSM": 312.4, "BTC/USD": 59934.3,
}

GOOD_B = """這兩天關於 Nvidia 的兩則消息放在一起看，其實比股價單日回檔更有意思。一邊是執行長出面回應美國最新的晶片出口限制，另一邊是當年收購 Mellanox 時在中國留下的審批附加條件突然又被翻出來討論。

很多人第一反應是 AI 泡沫是不是終於要破了，但如果真的是終端算力需求消失，整條半導體跟基礎設施應該一起倒下才對。現實卻是扣掉大盤與同業之後，賣壓幾乎全集中在 Nvidia 自己身上，反倒是沒有地緣包袱的電力與資安還在悄悄走強。當一家公司獨吞了 AI 時代最肥的一塊利潤，華府不想讓高階算力外流、北京想拿舊案找籌碼、連底下的雲端巨頭客戶都巴不得有人幫自己砍價。

當牌桌上所有大玩家都有默契不想讓你繼續獨大時，財報再好也很難維持過去的壟斷溢價。現在市場在重估的，究竟是 AI 泡沫，還是超級壟斷者避不開的政治天花板？
"""

GOOD_C = "這兩天 Nvidia 的新聞時間點很耐人尋味，美國剛推新的晶片出口規則，當年收購 Mellanox 在中國附帶的審批舊帳也同時被翻出來。如果真是 AI 泡沫破裂，整條產業鏈應該一起倒，但賣壓明顯集中在它自己身上。市場現在殺的到底是 AI 需求，還是大國與巨頭客戶聯手壓制壟斷溢價？"

A_TEMPLATE = """# 宏觀、跨資產與 AI 情報簡報 — {date}

## 今日真正變動（What Actually Changed）
- Fixture replay artifact. All numbers come from report_last_run.json.

## 🎯 操作裁決與一票否決（Action Verdict & Veto Gates）
- Regime: `{regime}`, confidence {confidence}.

## 🧠 今日思維更新（Mental Model Delta，限 1 條）
- Fixture only.

## 1. 二階宏觀與資金管線拆解
- See report indicators.

## 2. 跨資產價格驗證與背離（Alpaca Cross-Asset Audit）
- See report alpaca_analytics.

## 2b. 組合層風險（Portfolio Risk Diagnostics，v3.2）
- See report portfolio_diagnostics.

## 4. AI 技術、電力瓶頸與資安多空對撞（Bull vs. Bear Debate）
- See report new_signals.

## 5. 持倉條件式劇本（含價格紀律與失效條件）
- See report trigger_distances.

## 6. 核心指標與「代表意義」儀表板
| 指標 | 最新值（日期） | 1D / 1W 變動 | 60D Z-Score / 狀態 | 白話解讀 | 主要持倉 |
| :--- | :--- | :--- | :--- | :--- | :--- |

## 7. 決策帳本回顧與資訊源衛生審計
- Fixture replay.

## 8. 世界局勢、未來預測與科技—經濟—社會脈絡（Structural Horizon Delta，v3.3）
{section8}

## 9. 動態 Alpha 雷達與觀察名單（Dynamic Watchlist Candidates）
{alpha_section}
"""

D_TEMPLATE = """# 世界局勢與未來脈絡深度簡報 — {date}（Deliverable D）

1. One Structural Spine — fixture replay.
2. Four-pillar deep scan: GEOPOLITICS_ORDER / TECH_SUBSTRATE / ECONOMY_PRODUCTIVITY / SOCIETY_DEMOGRAPHICS — see report horizon_analytics.
3. Cross-Pillar Synthesis — 科技底座 → 經濟生產力 → 社會結構 → 地緣博弈.
4. Falsifiable Forecast Matrix: forecast_id | 6-12M | 1-3Y | 3-5Y | Signposts | Invalidation — see forecast_log.jsonl.
5. Long-Horizon Portfolio Lens — 僅供框架校準，不覆蓋每日風控否決碼.
6. Source Hygiene Audit — see report horizon_hygiene_report.
"""


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=str(REPO))


def parse_stdout(proc: subprocess.CompletedProcess):
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None


def make_fred(date_str: str, lag: int) -> dict[str, str]:
    base_date = datetime.strptime(date_str, "%Y-%m-%d")
    out = {}
    for sid, base in SERIES_BASE.items():
        if sid in WEEKLY:
            step, n, extra = 7, 30, 2
        elif sid in MONTHLY:
            step, n, extra = 30, 18, 10
        else:
            step, n, extra = 1, 60, 0
        end = base_date - timedelta(days=lag + extra)
        rows = [f"observation_date,{sid}"]
        for i in range(n):
            d = end - timedelta(days=step * (n - 1 - i))
            val = base * (1.0 + 0.0004 * i + 0.01 * math.sin(i / 4.0))
            rows.append(f"{d.strftime('%Y-%m-%d')},{val:.4f}")
        out[sid] = "\n".join(rows) + "\n"
    return out


def make_alpaca(date_str: str) -> dict:
    base_date = datetime.strptime(date_str, "%Y-%m-%d")
    stock: dict[str, list[dict]] = {}
    crypto: dict[str, list[dict]] = {}
    for sym, base in SYMBOL_BASE.items():
        n = 35
        rows = []
        for i in range(n):
            d = base_date - timedelta(days=(n - 1 - i))
            c = base * (1.0 + 0.0016 * i + 0.008 * math.sin(i / 3.0))
            rows.append({
                "t": d.strftime("%Y-%m-%dT00:00:00Z"),
                "o": round(c * 0.997, 4), "h": round(c * 1.006, 4),
                "l": round(c * 0.994, 4), "c": round(c, 4),
                "vw": round(c, 4), "v": 1000000 + i * 100, "n": 1000 + i,
            })
        (crypto if sym == "BTC/USD" else stock)[sym] = rows
    return {
        "fetched_utc": base_date.strftime("%Y-%m-%dT12:00:00+00:00"),
        "end_window_utc": base_date.strftime("%Y-%m-%dT11:40:00+00:00"),
        "feed": "sip", "adjustment": "all", "status": "OK",
        "errors": [], "stock_bars": stock, "crypto_bars": crypto, "news": [],
    }


def make_ingest(date_str: str, mut: dict, config: dict) -> dict:
    lag = int(mut.get("fred_lag_days", 1))
    farside = mut.get("farside") or {}
    total = float(farside.get("total_m", -314.4))
    fund_sum = float(farside.get("fund_sum_m", total))
    columns = int(farside.get("fund_columns", 12))
    funds = {k: round(total / 12.0, 1) for k in [
        "ibit_m", "fbtc_m", "bitb_m", "arkb_m", "btco_m", "ezbc_m",
        "brrr_m", "hodl_m", "btcw_m", "msbt_m", "gbtc_m", "btc_m",
    ]}
    if columns < 12:
        funds["btc_m"] = None
    flows = []
    for i, (offset, val) in enumerate([(0, total), (1, -423.5), (2, -389.0), (3, -231.4)]):
        row = {
            "date": (datetime.strptime(date_str, "%Y-%m-%d") - timedelta(days=offset)).strftime("%Y-%m-%d"),
            "total_m": val if i else total,
        }
        row.update(funds if i == 0 else {k: round(val / 12.0, 1) for k in funds})
        row["note"] = f"Fixture row {i}; status={farside.get('latest_status', 'VERIFIED')}"
        flows.append(row)

    signals = [
        {"title": "CISA KEV fixture item", "url": "https://cve.now/feed?filter=kev",
         "source": "CISA KEV via cve.now", "published_date": date_str, "score": 9,
         "mechanism": "actively exploited", "assets": ["CIBR"]},
        {"title": "TSMC monthly revenue fixture item",
         "url": "https://investor.tsmc.com/english/monthly-revenue/2026",
         "source": "TSMC Investor Relations", "published_date": date_str, "score": 8,
         "mechanism": "AI substrate demand", "assets": ["NVDA"]},
    ]
    if mut.get("add_blocked_signal"):
        signals.append({
            "title": "Blocked Chinese secondary rewrite fixture",
            "url": "https://caifuhao.eastmoney.com/news/123",
            "source": "Eastmoney wire", "published_date": date_str, "score": 9,
            "mechanism": "must be intercepted", "assets": [],
        })

    horizon = [
        {"pillar": "TECH_SUBSTRATE", "horizon": "1-3Y", "score": 8,
         "title": "NBER productivity research fixture",
         "url": "https://www.nber.org/rss/new.xml", "source": "NBER",
         "published_date": date_str, "summary": "Primary research feed item."},
        {"pillar": "GEOPOLITICS_ORDER", "horizon": "6-12M", "score": 7,
         "title": "Polymarket baseline fixture", "url": "https://polymarket.com/",
         "source": "Polymarket", "published_date": date_str,
         "summary": "Calibrated political baseline."},
    ]
    shift = mut.get("horizon_shift")
    if shift:
        horizon.append({
            "pillar": "ECONOMY_PRODUCTIVITY", "horizon": "1-3Y",
            "score": int(shift.get("signal_score", 9)),
            "title": "Structural AI transition inflection fixture",
            "url": "https://www.nber.org/rss/new.xml", "source": "NBER",
            "published_date": date_str,
            "summary": "Fixture 9-point primary structural inflection.",
        })

    snapshots = [
        {"id": "polymarket-fixture", "title": "Fixture policy market",
         "source": "Polymarket", "url": "https://polymarket.com/market/fixture",
         "pillar": "ECONOMY_PRODUCTIVITY", "horizon": "6-12M",
         "prob_pct": 55.0, "as_of": date_str},
    ]
    if shift:
        snapshots.append({
            "id": str(shift["snapshot_id"]), "title": "Fixture shifting market",
            "source": "Polymarket", "url": "https://polymarket.com/market/shift",
            "pillar": "ECONOMY_PRODUCTIVITY", "horizon": "1-3Y",
            "prob_pct": float(shift["current_prob_pct"]), "as_of": date_str,
        })

    pillars = (config.get("sources") or {}).get("world_horizon_pillars") or []
    return {
        "fred_csvs": make_fred(date_str, lag),
        "btc_etf_flows": flows,
        "candidate_signals": signals,
        "horizon_signals": [s for s in horizon if not pillars or s["pillar"] in pillars],
        "forecast_market_snapshots": snapshots,
        "structured_canaries": {
            "stablecoin_total_bn": 280.62, "stablecoin_7d_chg_bn": -0.98,
            "stablecoin_as_of_unix": "1796169600", "source": "Fixture DefiLlama",
        },
        "alpaca_data": make_alpaca(date_str),
    }


def make_state(date_str: str, shift: dict | None) -> dict:
    prior = datetime.strptime(date_str, "%Y-%m-%d") - timedelta(days=1)
    tracked = {}
    if shift:
        tracked[str(shift["snapshot_id"])] = {
            "title": "Fixture shifting market", "source": "Polymarket",
            "pillar": "ECONOMY_PRODUCTIVITY",
            "prob_pct": float(shift["prior_prob_pct"]), "as_of": prior.strftime("%Y-%m-%d"),
        }
    return {
        "last_run_utc": prior.strftime("%Y-%m-%dT12:00:00+00:00"),
        "indicators": {}, "alpaca_dates": {}, "seen_signals": {},
        "portfolio_weights": {k: 1.0 / 7 for k in
                              ["BTC/USD", "QQQ", "NVDA", "CIBR", "SOFI", "GLD", "SGOV"]},
        "event_calendar": [], "seen_horizon_signals": {}, "tracked_forecasts": tracked,
    }


def evaluate_fixture(fixture: dict, config: dict) -> dict:
    name = fixture["name"]
    date_str = fixture["date"]
    mut = fixture.get("mutations") or {}
    expect = fixture.get("expect") or {}
    checks: dict[str, bool | str] = {}
    observed: dict = {}

    with tempfile.TemporaryDirectory(prefix=f"v41_eval_{name}_") as tmp:
        t = Path(tmp)
        ingest = make_ingest(date_str, mut, config)
        state = make_state(date_str, mut.get("horizon_shift"))
        (t / "ingest.json").write_text(json.dumps(ingest, ensure_ascii=False, indent=2), encoding="utf-8")
        (t / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        (t / "alpaca.json").write_text(json.dumps(ingest["alpaca_data"], ensure_ascii=False, indent=2), encoding="utf-8")

        # 1. Schema boundary
        proc = run([sys.executable, str(REPO / "schemas/ingest_schema.py"),
                    "--ingest", str(t / "ingest.json"),
                    "--config", str(REPO / "agent_config.yaml"), "--json"])
        schema = parse_stdout(proc) or {}
        checks["schema_valid"] = bool(schema.get("valid")) == bool(expect.get("schema_valid"))
        observed["schema"] = {"valid": schema.get("valid"), "errors": schema.get("errors", [])[:5]}

        # 2. Engine dry run + invariants
        proc = run([sys.executable, str(REPO / "scripts/diff_and_state.py"),
                    "--ingest", str(t / "ingest.json"), "--state", str(t / "state.json"),
                    "--dry-run"])
        report = parse_stdout(proc)
        checks["engine_ok"] = proc.returncode == 0 and isinstance(report, dict) and bool(report.get("regime_matrix"))
        if report:
            (t / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            hygiene = report.get("source_hygiene_report") or {}
            horizon = report.get("horizon_analytics") or {}
            checks["hygiene_passed"] = bool(hygiene.get("hygiene_passed")) == bool(expect.get("hygiene_passed"))
            checks["section8_triggered"] = bool(horizon.get("daily_section8_triggered")) == bool(expect.get("section8_triggered"))
            observed["engine"] = {
                "regime": (report.get("regime_matrix") or {}).get("regime"),
                "vetoes": [v.get("code") for v in report.get("veto_conditions", [])],
                "primary_share_pct": hygiene.get("primary_share_pct"),
                "section8": horizon.get("daily_section8_triggered"),
                "prob_shift_count": horizon.get("significant_prob_shifts_count"),
            }
        else:
            checks["hygiene_passed"] = False
            checks["section8_triggered"] = False
            observed["engine"] = {"stderr": proc.stderr[:400]}

        # 2b. v5.1 Alpha Scout convergence + deterministic screen
        alpha_spec = fixture.get("alpha")
        alpha_section = "今日無符合多線索收斂的候選標的。"
        alpha_expect = expect.get("alpha") or {}
        if alpha_spec:
            min_clues = int(alpha_spec.get("min_clues", 2))
            excluded = {str(x).upper() for x in
                        ((config.get("alpha_scout") or {}).get("excluded_tickers") or [])}
            force_flags = alpha_spec.get("force_flags") or {}
            kept = []
            for hyp in alpha_spec.get("hypotheses") or []:
                urls = [c.get("url", "") for c in (hyp.get("clues") or [])]
                if len(urls) < min_clues:
                    continue
                if any("eastmoney.com" in u for u in urls):
                    continue
                if str(hyp.get("candidate_ticker", "")).upper() in excluded:
                    continue
                h = json.loads(json.dumps(hyp))
                if h.get("hypothesis_id") in force_flags:
                    h["mock_metrics"] = {"force_flags": force_flags[h["hypothesis_id"]]}
                kept.append(h)
            (t / "alpha_hypotheses.json").write_text(
                json.dumps({"date": date_str, "hypotheses": kept}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            aproc = run([sys.executable, str(REPO / "scripts/alpha_screener.py"),
                         "--hypotheses", str(t / "alpha_hypotheses.json"),
                         "--out", str(t / "alpha_screen_report.json"),
                         "--config", str(REPO / "agent_config.yaml"),
                         "--state-dir", str(t), "--date", date_str, "--mock", "--log-watchlist"])
            screen = _load(t / "alpha_screen_report.json") or {}
            kept_ids = {str(h.get("hypothesis_id")) for h in kept}
            expected_kept = set(alpha_expect.get("kept_ids") or [])
            checks["alpha_convergence"] = kept_ids == expected_kept
            required_flags = set(alpha_expect.get("required_flags") or [])
            seen_flags = {f for c in (screen.get("candidates") or []) for f in (c.get("flags") or [])}
            checks["alpha_screener"] = aproc.returncode == 0 and required_flags.issubset(seen_flags)
            for c in screen.get("candidates") or []:
                urls = [u for u in (c.get("clue_urls") or []) if u][:2]
                if len(urls) < 2:
                    continue
                flags = c.get("flags") or []
                alpha_section = (
                    f"- {c.get('ticker')}（{c.get('hypothesis_id')}）WATCH_RADAR；"
                    f"{urls[0]} 與 {urls[1]}；擁擠旗標 {', '.join(flags) if flags else '無'}。"
                )
            observed["alpha"] = {
                "kept_ids": sorted(kept_ids), "flags": sorted(seen_flags),
                "watchlist_exists": (t / "watchlist.jsonl").exists(),
            }

        # 3. Deliverables
        a_text = A_TEMPLATE.format(
            date=date_str,
            regime=(report or {}).get("regime_matrix", {}).get("regime", "UNKNOWN"),
            confidence=(report or {}).get("regime_matrix", {}).get("confidence", 0),
            section8=("今日無結構性世界脈絡變動，維持既定長期主軸與機率基準。"
                      if not (report or {}).get("horizon_analytics", {}).get("daily_section8_triggered")
                      else "Fixture structural inflection logged."),
            alpha_section=alpha_section,
        )
        (t / "A.md").write_text(a_text, encoding="utf-8")
        (t / "B.md").write_text("太短。" if mut.get("bad_bc") else GOOD_B, encoding="utf-8")
        (t / "C.md").write_text("太短。" if mut.get("bad_bc") else GOOD_C, encoding="utf-8")
        has_d = bool(mut.get("horizon_shift"))
        if has_d:
            (t / "D.md").write_text(D_TEMPLATE.format(date=date_str), encoding="utf-8")

        # 4. Ledgers
        if not mut.get("skip_decision_log"):
            (t / "decision.jsonl").write_text(json.dumps({
                "date": date_str, "verdict": "fixture", "regime": "fixture",
            }, ensure_ascii=False) + "\n", encoding="utf-8")
        else:
            (t / "decision.jsonl").write_text("", encoding="utf-8")
        if has_d:
            (t / "forecast.jsonl").write_text(json.dumps({
                "date": date_str, "forecast_id": "fixture-forecast", "status": "OPEN",
            }, ensure_ascii=False) + "\n", encoding="utf-8")
        else:
            (t / "forecast.jsonl").write_text("", encoding="utf-8")

        # 5. Health checker
        health_cmd = [sys.executable, str(REPO / "scripts/health_check.py"),
                      "--repo-root", str(REPO), "--config", str(REPO / "agent_config.yaml"),
                      "--alpaca", str(t / "alpaca.json"), "--ingest", str(t / "ingest.json"),
                      "--report", str(t / "report.json"), "--state", str(t / "state.json"),
                      "--brief-a", str(t / "A.md"), "--brief-b", str(t / "B.md"),
                      "--brief-c", str(t / "C.md"),
                      "--decision-log", str(t / "decision.jsonl"),
                      "--forecast-log", str(t / "forecast.jsonl"),
                      "--engine", str(REPO / "scripts/diff_and_state.py"),
                      "--date", date_str, "--out", str(t / "run_health.json")]
        if has_d:
            health_cmd += ["--brief-d", str(t / "D.md")]
        hproc = run(health_cmd)
        health = _load(t / "run_health.json")
        observed_codes = [f.get("code") for f in (health or {}).get("silent_failure_flags", [])]
        checks["health_ran"] = hproc.returncode == 0 and isinstance(health, dict)
        required = set(expect.get("flags_required") or [])
        forbidden = set(expect.get("flags_forbidden") or [])
        checks["health_flags_required"] = required.issubset(set(observed_codes))
        checks["health_flags_forbidden"] = not (forbidden & set(observed_codes))
        observed["health"] = {
            "overall_status": (health or {}).get("overall_status"),
            "flags": observed_codes,
        }

        # 6. B/C validator (independent invocation)
        vproc = run([sys.executable, str(REPO / "scripts/diff_and_state.py"), "--validate-bc",
                     "--state", str(t / "state.json"), "--file-b", str(t / "B.md"),
                     "--file-c", str(t / "C.md")])
        bc = parse_stdout(vproc) or {}
        checks["bc_validator"] = bool(bc.get("passed")) == bool(expect.get("bc_validator"))
        observed["bc"] = {"passed": bc.get("passed"), "errors": bc.get("errors", [])[:5]}

    passed = all(v is True for v in checks.values())
    return {
        "fixture": name,
        "pass": passed,
        "checks": checks,
        "observed": observed,
    }


def _load(path: Path):
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def compiler_guard_tests(config: dict) -> dict:
    """Verify the Grounding Compiler rejects deliberate veto/URL violations."""
    date_str = "2026-12-02"
    checks: dict[str, bool] = {}
    observed: dict[str, object] = {}
    with tempfile.TemporaryDirectory(prefix="v41_compiler_guard_") as tmp:
        t = Path(tmp)
        ingest = make_ingest(date_str, {"fred_lag_days": 1}, config)
        state = make_state(date_str, None)
        (t / "ingest.json").write_text(json.dumps(ingest, ensure_ascii=False, indent=2), encoding="utf-8")
        (t / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        proc = run([sys.executable, str(REPO / "scripts/diff_and_state.py"),
                    "--ingest", str(t / "ingest.json"), "--state", str(t / "state.json"), "--dry-run"])
        report = json.loads(proc.stdout)
        (t / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        good_a = A_TEMPLATE.format(
            date=date_str,
            regime=report.get("regime_matrix", {}).get("regime", "UNKNOWN"),
            confidence=report.get("regime_matrix", {}).get("confidence", 0),
            section8="今日無結構性世界脈絡變動，維持既定長期主軸與機率基準。",
            alpha_section="今日無符合多線索收斂的候選標的。",
        )
        (t / "D.md").write_text(D_TEMPLATE.format(date=date_str), encoding="utf-8")

        def verify(text: str, label: str, alpha_path: Path | None = None) -> dict:
            path = t / f"{label}.md"
            path.write_text(text, encoding="utf-8")
            cmd = [sys.executable, str(REPO / "scripts/verify_deliverables.py"),
                   "--report", str(t / "report.json"), "--ingest", str(t / "ingest.json"),
                   "--brief-a", str(path), "--brief-d", str(t / "D.md"),
                   "--out", str(t / f"{label}_verify.json")]
            if alpha_path:
                cmd += ["--alpha-report", str(alpha_path)]
            vp = run(cmd)
            return json.loads(vp.stdout) if vp.stdout.strip() else {"passed": False, "errors": [vp.stderr]}

        alpha_report = {
            "date": date_str,
            "candidates": [{
                "hypothesis_id": "alpha-guard",
                "ticker": "GRID", "sector_benchmark": "XLU",
                "status": "WARN", "verdict": "WATCH_RADAR",
                "flags": ["ALREADY_EXTENDED"],
                "clue_urls": [
                    "https://investor.tsmc.com/english/monthly-revenue/2026",
                    "https://www.nber.org/rss/new.xml",
                ],
            }],
        }
        (t / "alpha_screen_report.json").write_text(
            json.dumps(alpha_report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        alpha_good = good_a.replace(
            "今日無符合多線索收斂的候選標的。",
            "- GRID（alpha-guard）WATCH_RADAR；https://investor.tsmc.com/english/monthly-revenue/2026 "
            "與 https://www.nber.org/rss/new.xml；擁擠旗標 ALREADY_EXTENDED。",
        )
        alpha_bad = alpha_good.replace("；擁擠旗標 ALREADY_EXTENDED。", "。")
        alpha_ok = verify(alpha_good, "alpha_good", t / "alpha_screen_report.json")
        alpha_flag_bad = verify(alpha_bad, "alpha_flag_omitted", t / "alpha_screen_report.json")

        good = verify(good_a, "good")
        veto_bad = good_a.replace("- Regime:", "- **一句話裁決：** 立即加倉。\n- Regime:", 1)
        veto = verify(veto_bad, "veto_violation")
        url_bad = good_a + "\nSource: https://caifuhao.eastmoney.com/news/123 for details.\n"
        url = verify(url_bad, "blocked_url")

        checks["alpha_section_passes"] = bool(alpha_ok.get("passed"))
        checks["alpha_flag_omission_rejected"] = (
            not alpha_flag_bad.get("passed")
            and any("ALREADY_EXTENDED" in e for e in alpha_flag_bad.get("errors", []))
        )
        checks["good_deliverable_passes"] = bool(good.get("passed"))
        checks["veto_violation_rejected"] = (
            not veto.get("passed")
            and any("aggressive wording" in e for e in veto.get("errors", []))
        )
        checks["blocked_url_rejected"] = (
            not url.get("passed")
            and any("blocked secondary domain" in e for e in url.get("errors", []))
        )
        observed = {
            "good_errors": good.get("errors", [])[:3],
            "veto_errors": veto.get("errors", [])[:3],
            "url_errors": url.get("errors", [])[:3],
            "alpha_errors": alpha_flag_bad.get("errors", [])[:3],
        }
    return {"pass": all(checks.values()), "checks": checks, "observed": observed}


def alpha_v6_tests() -> dict:
    """Verify tactical volume/IV radar, dual-factor residual alpha, SEC/archetype matching & backtest."""
    from scripts.alpha_screener import dual_factor_alpha, mock_bars, screen_candidate
    from scripts.alpha_verifier import verify_candidate
    from scripts.fetch_edgar import mock_edgar_facts
    from scripts.tactical_radar import analyze_symbol
    from evals.backtest_archetypes import run_walk_forward

    checks: dict[str, bool] = {}
    observed: dict[str, object] = {}

    # 1. Tactical microstructure: stealth accumulation + VCP coil + IV event pricing spike
    bars = mock_bars("VRT", 60)
    # Engineer the final bar as quiet-price / heavy-RVOL / high-CLV stealth accumulation
    last = dict(bars[-1])
    prev_c = float(bars[-2]["c"])
    last["o"] = round(prev_c * 0.998, 4)
    last["l"] = round(prev_c * 0.995, 4)
    last["h"] = round(prev_c * 1.006, 4)
    last["c"] = round(prev_c * 1.0055, 4)
    last["v"] = int(float(bars[-2]["v"]) * 2.1)
    last["n"] = max(1, int(float(bars[-2]["n"]) * 0.9))
    bars[-1] = last
    opt_mock = {
        "snapshots": {
            "VRT261218C00150000": {"impliedVolatility": 0.65, "greeks": {"delta": 0.50}, "latestQuote": {"bs": 40, "as": 40}},
            "VRT261218C00160000": {"impliedVolatility": 0.68, "greeks": {"delta": 0.25}, "latestQuote": {"bs": 30, "as": 30}},
            "VRT261218P00140000": {"impliedVolatility": 0.60, "greeks": {"delta": -0.25}, "latestQuote": {"bs": 10, "as": 10}},
        }
    }
    tac = analyze_symbol("VRT", bars, options_snapshot=opt_mock, mock=False)
    codes = {n["code"] for n in tac.get("notices") or []}
    checks["tactical_stealth_or_block_detected"] = bool({"STEALTH_ACCUMULATION", "BLOCK_FOOTPRINT_SURGE"} & codes)
    checks["tactical_iv_spike_detected"] = "IV_EVENT_PRICING_SPIKE" in codes
    checks["tactical_call_skew_detected"] = "CALL_SKEW_GAMMA_PRESSURE" in codes
    observed["tactical_codes"] = sorted(codes)

    # 2. Dual-factor residual alpha distinguishes genuine alpha from QQQ beta
    qqq = mock_bars("QQQ", 60)
    xlu = mock_bars("XLU", 60)
    fac = dual_factor_alpha(bars, qqq, xlu, same_bench=False)
    checks["dual_factor_alpha_computed"] = (
        fac.get("resid_alpha_60d_ann_pct") is not None
        and fac.get("beta_qqq_60d") is not None
        and fac.get("info_ratio_60d") is not None
    )
    observed["dual_factor"] = fac

    # 3. Empirical Alpha Archetype + SEC EDGAR verification (VRT strong vs TRAP weak)
    cfg = load_simple_yaml(REPO / "agent_config.yaml")
    arch_cfg = json.loads((REPO / "references/alpha_archetypes.json").read_text(encoding="utf-8"))
    vrt_cand = screen_candidate({
        "hypothesis_id": "eval-vrt",
        "candidate_ticker": "VRT",
        "sector_benchmark": "XLU",
        "archetype_hint": "BOTTLENECK_CAPEX_COMPOUNDER",
        "clues": [
            {"url": "https://investor.tsmc.com/english/monthly-revenue/2026"},
            {"url": "https://www.nber.org/rss/new.xml"},
        ],
    }, cfg, mock=True, limit=60)
    vrt_cand["metrics"]["resid_alpha_60d_ann_pct"] = 14.5
    vrt_cand["metrics"]["r2_vs_qqq_60d"] = 0.38
    vrt_ver = verify_candidate(vrt_cand, arch_cfg, mock_edgar_facts("VRT"))

    trap_cand = screen_candidate({
        "hypothesis_id": "eval-trap",
        "candidate_ticker": "TRAP",
        "sector_benchmark": "QQQ",
        "clues": [
            {"url": "https://investor.tsmc.com/english/monthly-revenue/2026"},
            {"url": "https://www.nber.org/rss/new.xml"},
        ],
    }, cfg, mock=True, limit=60)
    trap_cand["metrics"]["resid_alpha_60d_ann_pct"] = -9.0
    trap_ver = verify_candidate(trap_cand, arch_cfg, mock_edgar_facts("TRAP"))

    checks["archetype_strong_match_verified"] = (
        vrt_ver["deterministic_verdict"] == "STRONG_MATCH"
        and vrt_ver["similarity_score"] >= 0.75
        and vrt_ver["matched_count"] >= 4
    )
    checks["archetype_trap_rejected"] = (
        trap_ver["deterministic_verdict"] == "WEAK_OR_FAIL"
        and len(trap_ver["anti_patterns_triggered"]) >= 2
    )
    observed["vrt_verify"] = {
        "archetype": vrt_ver["archetype_id"],
        "similarity": vrt_ver["similarity_score"],
        "verdict": vrt_ver["deterministic_verdict"],
    }
    observed["trap_verify"] = {
        "verdict": trap_ver["deterministic_verdict"],
        "anti_patterns": [a["id"] for a in trap_ver["anti_patterns_triggered"]],
    }

    # 4. Walk-forward backtest sanity
    bt = run_walk_forward(REPO / "references/alpha_universe.json", mock=True, horizon=20, lookback=160)
    checks["backtest_runs_with_metrics"] = (
        bt["universe_sampled"] >= 10
        and "hit_rate_pct" in bt
        and "mean_beta_adj_alpha_pct" in bt
    )
    observed["backtest"] = {
        "signals": bt["signals_triggered"],
        "hit_rate_pct": bt["hit_rate_pct"],
        "mean_beta_adj_alpha_pct": bt["mean_beta_adj_alpha_pct"],
    }

    return {"pass": all(checks.values()), "checks": checks, "observed": observed}


def v7_logic_audit_tests() -> dict:
    """Verify v7.0 bug fixes & all 3 pillars:
    1) Regime duration sign fix + Holdings causal factor attribution & tail risk,
    2) World Situation AGI/Robotics S-curve state machine & Hype-vs-Reality check,
    3) Underestimated growth valuation disconnect & frontier future-growth optionality.
    """
    from scripts.alpha_screener import screen_candidate
    from scripts.alpha_verifier import verify_candidate
    from scripts.diff_and_state import compute_regime_matrix
    from scripts.fetch_edgar import mock_edgar_facts
    from scripts.holdings_analyzer import compute_holdings_analysis
    from scripts.world_situation import evaluate_world_situation

    checks: dict[str, bool] = {}
    observed: dict[str, object] = {}

    # 1a. Regime duration sign fix: yields SURGING (+35bps) + TLT falling (-4%) MUST be REFLATION_OR_FISCAL_PRESSURE
    ind_up = {
        "DGS10_VELOCITY": {"chg_5d_bps": 35.0},
        "T10Y2Y": {"latest_value": 0.45},
        "HY_CREDIT_SPREAD": {"wow_delta_bps": 2.0},
    }
    alp_up = {"tickers": {"TLT": {"ret_5d_pct": -4.0, "rv_21d_ann_pct": 19.0}}, "ratios": {"CPER_GLD": {"chg_5d_pct": 0.5}}}
    reg_up = compute_regime_matrix(ind_up, alp_up)

    # 1b. Yields FALLING (-35bps) + TLT surging (+4%) + credit widening (+25bps) MUST be RECESSION_FLIGHT_TO_SAFETY
    ind_dn = {
        "DGS10_VELOCITY": {"chg_5d_bps": -35.0},
        "T10Y2Y": {"latest_value": 0.50},
        "HY_CREDIT_SPREAD": {"wow_delta_bps": 25.0},
    }
    alp_dn = {"tickers": {"TLT": {"ret_5d_pct": 4.0, "rv_21d_ann_pct": 14.0}}, "ratios": {"CPER_GLD": {"chg_5d_pct": -2.5}}}
    reg_dn = compute_regime_matrix(ind_dn, alp_dn)

    checks["regime_yield_surge_is_reflation"] = reg_up["regime"] == "REFLATION_OR_FISCAL_PRESSURE"
    checks["regime_yield_drop_credit_widen_is_recession"] = reg_dn["regime"] == "RECESSION_FLIGHT_TO_SAFETY"
    observed["regime_sign_audit"] = {
        "yields_up": {"regime": reg_up["regime"], "duration_score": reg_up["axis_scores"]["duration_rates"]},
        "yields_down_credit_stress": {"regime": reg_dn["regime"], "duration_score": reg_dn["axis_scores"]["duration_rates"]},
    }

    # 1c. Holdings causal attribution + market structure + 60D VaR/CVaR
    alp_mock = make_alpaca("2026-12-03")
    ha = compute_holdings_analysis(alp_mock)
    nvda_h = (ha.get("holdings") or {}).get("NVDA") or {}
    tail = ha.get("portfolio_tail_risk") or {}
    checks["holdings_attribution_and_structure"] = (
        ha.get("available") is True
        and bool((nvda_h.get("attribution") or {}).get("available"))
        and "dominant_driver" in ((nvda_h.get("attribution") or {}).get("decomp_5d") or {})
        and "trend_stage" in (nvda_h.get("structure") or {})
        and "vwap_20d" in (nvda_h.get("structure") or {})
    )
    checks["portfolio_var_cvar_computed"] = (
        tail.get("available") is True
        and tail.get("daily_var_95_pct") is not None
        and tail.get("daily_cvar_95_pct") is not None
    )
    observed["nvda_attribution"] = {
        "stage": (nvda_h.get("structure") or {}).get("trend_stage"),
        "driver_5d": ((nvda_h.get("attribution") or {}).get("decomp_5d") or {}).get("dominant_driver"),
        "tail_risk": tail,
    }

    # 2. World Situation AGI / Robotics / Energy S-Curve State Machine
    ws = evaluate_world_situation(
        new_signals=[
            {"title": "CISA KEV actively exploited vulnerability wave", "url": "https://cve.now/feed?filter=kev", "source": "CISA", "score": 9, "source_tier": "TIER_1_PRIMARY"},
        ],
        horizon_signals=[
            {"title": "ARXIV_ROBOTICS: Dexterous Humanoid Manipulation via Multimodal VLA World Models", "url": "https://arxiv.org/abs/2612.0001", "source": "arXiv cs.RO", "score": 8, "source_tier": "TIER_1_PRIMARY"},
            {"title": "HF frontier paper: Test-Time Reasoning Scaling for Autonomous Coding Agents", "url": "https://huggingface.co/papers/2612.0002", "source": "HF", "score": 8, "source_tier": "TIER_1_PRIMARY"},
            {"title": "EIA_ENERGY: Data center power grid interconnection and nuclear SMR baseload demand surge", "url": "https://www.eia.gov/todayinenergy/detail.php?id=999", "source": "EIA", "score": 8, "source_tier": "TIER_1_PRIMARY"},
        ],
        prob_shifts=[
            {"id": "poly-agi", "title": "Will an autonomous AI agent pass SWE-bench 90% by 2027?", "pillar": "TECH_SUBSTRATE", "prob_pct": 68.0, "delta_pp": 12.0, "url": "https://polymarket.com/market/agi"},
        ],
        indicators={"WPU1174": {"zscore_60d": 1.4}, "HY_CREDIT_SPREAD": {"latest_value_pct": 3.4}},
        alpaca={"tickers": {"GRID": {"ret_5d_pct": 3.2}, "TSM": {"ret_5d_pct": 2.4, "ret_20d_pct": 5.5}}, "ratios": {"CPER_GLD": {"chg_5d_pct": 1.8}, "SMH_IGV": {"chg_5d_pct": 2.1}}},
    )
    active_ids = set(ws.get("active_track_ids") or [])
    rec_themes = {x["theme"] for x in (ws.get("recommended_alpha_themes") or [])}
    checks["world_agi_robotics_energy_active"] = (
        {"AGI_REASONING_AGENTS", "ROBOTICS_EMBODIED_AI", "COMPUTE_ENERGY_SUBSTRATE"}.issubset(active_ids)
        and "ROBOTICS_EMBODIED_AI" in rec_themes
        and bool(ws.get("active_cross_track_chains"))
    )
    observed["world_situation"] = {
        "spine": ws.get("world_spine"),
        "active_tracks": sorted(active_ids),
        "recommended_themes": [x["theme"] for x in (ws.get("recommended_alpha_themes") or [])[:4]],
    }

    # 3. Underestimated growth disconnect + Frontier robotics optionality + Overvalued hype rejection
    cfg = load_simple_yaml(REPO / "agent_config.yaml")
    arch_cfg = json.loads((REPO / "references/alpha_archetypes.json").read_text(encoding="utf-8"))

    under_cand = screen_candidate({
        "hypothesis_id": "eval-underval",
        "candidate_ticker": "UNDERVAL",
        "sector_benchmark": "XLI",
        "archetype_hint": "UNDERESTIMATED_GROWTH_DISCONNECT",
        "clues": [
            {"url": "https://arxiv.org/abs/2612.0001"},
            {"url": "https://www.eia.gov/todayinenergy/detail.php?id=999"},
        ],
    }, cfg, mock=True, limit=60)
    under_cand["metrics"]["resid_alpha_60d_ann_pct"] = 2.0
    under_ver = verify_candidate(under_cand, arch_cfg, mock_edgar_facts("UNDERVAL", live_price=under_cand["metrics"]["close"]))

    sym_cand = screen_candidate({
        "hypothesis_id": "eval-sym",
        "candidate_ticker": "SYM",
        "sector_benchmark": "XLI",
        "archetype_hint": "FRONTIER_FUTURE_GROWTH_OPTIONALITY",
        "clues": [
            {"url": "https://arxiv.org/abs/2612.0001"},
            {"url": "https://huggingface.co/papers/2612.0002"},
        ],
    }, cfg, mock=True, limit=60)
    sym_cand["metrics"]["resid_alpha_60d_ann_pct"] = 4.0
    sym_cand["metrics"]["r2_vs_qqq_60d"] = 0.30
    sym_ver = verify_candidate(sym_cand, arch_cfg, mock_edgar_facts("SYM", live_price=sym_cand["metrics"]["close"]))

    hype_cand = screen_candidate({
        "hypothesis_id": "eval-hype",
        "candidate_ticker": "HYPE",
        "sector_benchmark": "QQQ",
        "clues": [
            {"url": "https://arxiv.org/abs/2612.0001"},
            {"url": "https://huggingface.co/papers/2612.0002"},
        ],
    }, cfg, mock=True, limit=60)
    hype_ver = verify_candidate(hype_cand, arch_cfg, mock_edgar_facts("HYPE", live_price=hype_cand["metrics"]["close"]))

    checks["underestimated_growth_matched"] = (
        under_ver["archetype_id"] == "UNDERESTIMATED_GROWTH_DISCONNECT"
        and under_ver["deterministic_verdict"] == "STRONG_MATCH"
        and (under_ver["edgar_facts"].get("growth_adj_multiple") or 9.0) <= 0.40
    )
    checks["frontier_robotics_growth_matched"] = (
        sym_ver["archetype_id"] == "FRONTIER_FUTURE_GROWTH_OPTIONALITY"
        and sym_ver["deterministic_verdict"] == "STRONG_MATCH"
        and (sym_ver["edgar_facts"].get("rd_to_rev_pct") or 0.0) >= 10.0
    )
    checks["overvalued_hype_rejected"] = (
        hype_ver["deterministic_verdict"] == "WEAK_OR_FAIL"
        and any(a["id"] == "ANTI_OVERVALUED_HYPE" for a in hype_ver["anti_patterns_triggered"])
    )
    observed["pillar3_valuation_audit"] = {
        "UNDERVAL": {"archetype": under_ver["archetype_id"], "verdict": under_ver["deterministic_verdict"], "growth_adj_mult": under_ver["edgar_facts"].get("growth_adj_multiple")},
        "SYM": {"archetype": sym_ver["archetype_id"], "verdict": sym_ver["deterministic_verdict"], "rd_to_rev_pct": sym_ver["edgar_facts"].get("rd_to_rev_pct")},
        "HYPE": {"verdict": hype_ver["deterministic_verdict"], "anti": [a["id"] for a in hype_ver["anti_patterns_triggered"]]},
    }

    # 4. v7.1 Recursive-Audit Regression Checks
    from scripts.diff_and_state import compute_trigger_distances_and_vetoes
    from scripts.fetch_edgar import _unavailable_edgar_facts

    # 4a. Upward breakout must NEVER emit VETO_BREAKDOWN_*, downside breakdown MUST emit it
    _, v_alerts = compute_trigger_distances_and_vetoes(
        {}, None,
        {"price_alerts": [
            "CIBR high-volume breakout/reclaim: +8.33% on 2.76x 20D volume, above SMA20",
            "NVDA high-volume breakdown: -6.50% on 2.4x 20D volume, below SMA20",
        ]},
        cfg,
    )
    v_codes = {v["code"] for v in v_alerts}
    checks["breakout_not_mislabeled_as_breakdown_veto"] = (
        "VETO_BREAKDOWN_CIBR" not in v_codes and "VETO_BREAKDOWN_NVDA" in v_codes
    )

    # 4b. World word-boundary matching prevents 'diffusion'->'fusion' and 'managing'->'aging',
    #     and sorts Polymarket consensus probabilities so 96.55% beats 0.9%
    ws_edge = evaluate_world_situation(
        new_signals=[
            {"title": "Accelerating Video Diffusion via Sparse Attention", "summary": "fast video diffusion", "source": "HF", "url": "https://huggingface.co/papers/1"},
            {"title": "Managing Administrative Burden in Local Programs", "summary": "managing costs", "source": "NBER", "url": "https://nber.org/1"},
        ],
        horizon_signals=[],
        prob_shifts=[
            {"id": "pm-low", "title": "Will there be no change in Fed interest rates?", "pillar": "ECONOMY_PRODUCTIVITY", "prob_pct": 0.9, "delta_pp": None},
            {"id": "pm-hi", "title": "Will the Fed increase interest rates by 25 bps?", "pillar": "ECONOMY_PRODUCTIVITY", "prob_pct": 96.55, "delta_pp": None},
        ],
        indicators={},
        alpaca={},
    )
    by_tid = {t["track_id"]: t for t in ws_edge["tracks"]}
    checks["world_word_boundary_no_false_match"] = (
        by_tid["COMPUTE_ENERGY_SUBSTRATE"]["primary_evidence_count"] == 0
        and by_tid["DEMOGRAPHICS_DIGITAL_SOCIETY"]["primary_evidence_count"] == 0
    )
    macro_probs = by_tid["MACRO_PRODUCTIVITY_LABOR"]["top_probabilities"]
    checks["world_polymarket_consensus_sorted_first"] = (
        bool(macro_probs) and macro_probs[0]["id"] == "pm-hi" and macro_probs[0]["prob_pct"] == 96.55
    )

    # 4c. Zero-fabrication EDGAR guard blocks ETF/unavailable tickers from passing
    etf_ver = verify_candidate(under_cand, arch_cfg, _unavailable_edgar_facts("BOTZ", "etf_or_unmapped"))
    checks["edgar_unavailable_blocks_fabrication"] = (
        etf_ver["deterministic_verdict"] == "WEAK_OR_FAIL"
        and any(a["id"] == "ANTI_NO_SEC_FILING" for a in etf_ver["anti_patterns_triggered"])
    )

    # 4d. Turnaround recovery waives 60D negative alpha when 20D alpha >= +3%; active -20% 20D plunge caps STRONG_MATCH
    rec_cand = json.loads(json.dumps(under_cand))
    rec_cand["metrics"]["resid_alpha_60d_ann_pct"] = -28.0
    rec_cand["metrics"]["resid_alpha_20d_pct"] = 10.5
    rec_ver = verify_candidate(rec_cand, arch_cfg, mock_edgar_facts("UNDERVAL", live_price=rec_cand["metrics"]["close"]))
    knife_cand = json.loads(json.dumps(under_cand))
    knife_cand["metrics"]["resid_alpha_60d_ann_pct"] = 2.0
    knife_cand["metrics"]["resid_alpha_20d_pct"] = -21.5
    knife_ver = verify_candidate(knife_cand, arch_cfg, mock_edgar_facts("UNDERVAL", live_price=knife_cand["metrics"]["close"]))
    checks["turnaround_waiver_and_falling_knife_guard"] = (
        rec_ver["deterministic_verdict"] == "STRONG_MATCH"
        and "RECOVERING_FROM_60D_DRAWDOWN" in rec_ver["flags"]
        and knife_ver["deterministic_verdict"] == "PARTIAL_MATCH"
        and "ACTIVE_FALLING_KNIFE_20D" in knife_ver["flags"]
    )

    # 5. v7.2 Viral Social Media Hook Engine & Rate-Boilerplate Guard
    from scripts.diff_and_state import build_viral_hooks, validate_bc_files

    vh = build_viral_hooks(
        alpaca={"tickers": {
            "NVDA": {"ret_1d_pct": -7.81, "ret_5d_pct": -7.5, "drawdown_60d_pct": -28.0},
            "CIBR": {"ret_1d_pct": 0.66, "ret_5d_pct": 13.59},
            "BTC/USD": {"ret_1d_pct": -2.16, "ret_5d_pct": -26.06},
        }},
        btc_summary={"validation_status": "VERIFIED", "verified_3d_m": -1061.1, "details": {"ibit_m": -528.4}},
        new_signals=[{"title": "CISA KEV: CVE-2026-34486 Tomcat RCE", "source": "CISA KEV"}],
        alpaca_news=[{"headline": "NVIDIA CEO Comments on New Chip Export Rules", "symbols": ["NVDA"]}],
    )
    vh_ids = [h["id"] for h in vh]
    checks["viral_hooks_prioritize_nvda_and_ai_bubble"] = (
        "WASHINGTON_VS_NVDA_CHOKE" in vh_ids
        and "AI_BUBBLE_OR_ROTATION" in vh_ids
        and "WALL_STREET_BTC_LIQUIDATION" in vh_ids
    )

    with tempfile.TemporaryDirectory() as td_bc:
        p_b = Path(td_bc) / "b.md"
        p_c = Path(td_bc) / "c.md"
        boring_b = (
            "# 利率又往上走了一點\n\n"
            + "我打開帳戶看了一下今天的美債殖利率跟借款成本，發現財政部搬走兩百多億，用來吸閒錢的池子也變小。" * 6
            + "\n\n以上純屬個人看盤碎念，不構成投資建議。\n"
        )
        boring_c = "我打開帳戶看今天美債殖利率和借款成本，財政部搬走兩百多億美元，吸閒錢的池子又縮水了，所以我決定繼續觀察總體經濟走勢再慢慢調整部位。" * 1
        p_b.write_text(boring_b, encoding="utf-8")
        p_c.write_text(boring_c, encoding="utf-8")
        res_boring = validate_bc_files(p_b, p_c, None)
    checks["rate_boilerplate_rejected_by_bc_validator"] = (
        not res_boring["passed"]
        and any("rate/macro boilerplate overload" in e for e in res_boring["errors"])
    )

    with tempfile.TemporaryDirectory() as td_ai:
        p_b2 = Path(td_ai) / "b2.md"
        p_c2 = Path(td_ai) / "c2.md"
        fake_drama_b = (
            "剛打開帳戶看到 NVDA 跌 7.8%，我心臟直接漏一拍，差點把滑鼠砸了。"
            "資安漲 13.6%，電力漲 4.5%，BTC 跌 25.3%，納指跌 2.6%，黃金漲 1.2%。"
            "這盤劇本太髒，我先把手機扣在桌上不替華爾街扛單。" * 2
        )
        p_b2.write_text(fake_drama_b, encoding="utf-8")
        p_c2.write_text(GOOD_C, encoding="utf-8")
        res_drama = validate_bc_files(p_b2, p_c2, None)
    checks["fake_venting_and_data_dump_rejected"] = (
        not res_drama["passed"]
        and any("cliche blacklist hit" in e for e in res_drama["errors"])
        and any("disguised market report" in e for e in res_drama["errors"])
    )

    return {"pass": all(checks.values()), "checks": checks, "observed": observed}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run v4.1/v5.0/v6.0/v7.0 replay evaluation suite")
    parser.add_argument("--out", default="results/latest/eval_scorecard.json")
    parser.add_argument("--fixtures-dir", default=str(REPO / "evals/fixtures"))
    args = parser.parse_args()

    config = load_simple_yaml(REPO / "agent_config.yaml")
    fixture_dir = Path(args.fixtures_dir)
    results = []
    for path in sorted(fixture_dir.glob("*.json")):
        fixture = json.loads(path.read_text(encoding="utf-8"))
        results.append(evaluate_fixture(fixture, config))

    summary = {
        "total": len(results),
        "passed": sum(1 for r in results if r["pass"]),
        "failed": sum(1 for r in results if not r["pass"]),
    }
    guard = compiler_guard_tests(config)
    v6_suite = alpha_v6_tests()
    v7_suite = v7_logic_audit_tests()
    scorecard = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "framework": "MacroPulse Agent v7.0 replay eval + logic audit + alpha v7 + compiler guard",
        "summary": summary,
        "pass": summary["failed"] == 0 and summary["total"] >= 3 and guard["pass"] and v6_suite["pass"] and v7_suite["pass"],
        "fixtures": results,
        "compiler_guard": guard,
        "alpha_v6": v6_suite,
        "v7_logic_audit": v7_suite,
    }
    out = Path(args.out)
    if not out.is_absolute():
        out = REPO / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(scorecard, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(scorecard, ensure_ascii=False, indent=2))
    return 0 if scorecard["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
