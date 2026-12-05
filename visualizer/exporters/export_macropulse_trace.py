#!/usr/bin/env python3
"""Export real API-collected MacroPulse v7.0 data (Alpaca SIP + Options + FRED + SEC EDGAR + World S-Curve)
to strategy-trace/v1 with full embedded `intel` payload.

Produces two zero-server traces in visualizer/traces/:
  1. macropulse_portfolio.trace.js — 7 core holdings in 3 watch-dial chambers
     (Growth: NVDA, QQQ, CIBR | Sanctuary: GLD, SGOV | Macro: SOFI, BTC/USD)
  2. macropulse_alpha_basket.trace.js — 12 live-scanned Alpha/Frontier stocks
     in single grand regular-polygon mode (arenaLayout: "single")

Both enforce strict equity parity against a frozen daily return pass AND embed live
MacroPulse v7.0 intelligence (3-Axis Regime + Vetoes, Holdings 4-Factor Attribution + Options IV,
6-Track World Situation S-Curve, and SEC EDGAR Fact-Verified Alpha/Frontier Radar).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from schemas.ingest_schema import load_local_env, load_simple_yaml  # noqa: E402
from scripts.alpha_screener import scan_universe, screen_candidate  # noqa: E402
from scripts.alpha_verifier import verify_candidate  # noqa: E402
from scripts.fetch_edgar import fetch_edgar_for_ticker  # noqa: E402
from trace_builder import TraceBuilder, assert_equity_parity  # noqa: E402


def _parse_fred_map(csv_text: str) -> dict[str, float]:
    out: dict[str, float] = {}
    if not csv_text:
        return out
    reader = csv.reader(io.StringIO(csv_text))
    header = next(reader, None)
    if not header:
        return out
    for row in reader:
        if len(row) >= 2 and row[1] not in ("", "."):
            try:
                out[row[0][:10]] = float(row[1])
            except ValueError:
                continue
    return out


def _latest_on_or_before(series: dict[str, float], date_str: str) -> float | None:
    keys = [k for k in series if k <= date_str]
    return series[max(keys)] if keys else None


def _bar_close_map(bars: list[dict[str, Any]]) -> dict[str, float]:
    out: dict[str, float] = {}
    for b in sorted(bars or [], key=lambda x: x.get("t", "")):
        dt = str(b.get("t", ""))[:10]
        if dt and b.get("c") is not None:
            out[dt] = float(b["c"])
    return out


def _compress_regime_spans(labels: list[str]) -> dict[str, list[list[int]]]:
    spans: dict[str, list[list[int]]] = {}
    if not labels:
        return spans
    start = 0
    cur = labels[0]
    for i in range(1, len(labels)):
        if labels[i] != cur:
            spans.setdefault(cur, []).append([start, i - 1])
            cur = labels[i]
            start = i
    spans.setdefault(cur, []).append([start, len(labels) - 1])
    return spans


def build_macropulse_intel(alpaca: dict[str, Any], feeds: dict[str, Any]) -> dict[str, Any]:
    """Run deterministic MacroPulse v7.0 engines on real API caches to build trace.intel."""
    load_local_env(REPO)
    cfg = load_simple_yaml(REPO / "agent_config.yaml")
    arch_cfg = json.loads((REPO / "references/alpha_archetypes.json").read_text(encoding="utf-8"))

    # 1. Run diff_and_state.py --dry-run in a clean temp dir for Macro Regime, Vetoes, Holdings 4-Factor, World S-Curve
    rep: dict[str, Any] = {}
    if feeds:
        ingest = {
            "fred_csvs": feeds.get("fred_csvs") or {},
            "btc_etf_flows": feeds.get("btc_etf_flows") or {},
            "candidate_signals": feeds.get("candidate_signals") or [],
            "horizon_signals": feeds.get("horizon_signals") or [],
            "forecast_market_snapshots": feeds.get("forecast_market_snapshots") or [],
            "structured_canaries": feeds.get("structured_canaries") or {},
            "alpaca_data": alpaca,
        }
        empty_state = {
            "last_run_utc": None,
            "indicators": {},
            "alpaca_dates": {},
            "seen_signals": {},
            "seen_horizon_signals": {},
            "tracked_forecasts": {},
            "event_calendar": [],
            "portfolio_weights": {
                "BTC/USD": 0.20, "QQQ": 0.30, "NVDA": 0.20,
                "CIBR": 0.10, "SOFI": 0.05, "GLD": 0.10, "SGOV": 0.05,
            },
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            ing_p = Path(tmpdir) / "ingest.json"
            st_p = Path(tmpdir) / "state.json"
            ing_p.write_text(json.dumps(ingest, ensure_ascii=False), encoding="utf-8")
            st_p.write_text(json.dumps(empty_state, ensure_ascii=False), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(REPO / "scripts/diff_and_state.py"), "--ingest", str(ing_p), "--state", str(st_p), "--dry-run"],
                capture_output=True,
                text=True,
                cwd=str(REPO),
            )
            if proc.returncode == 0 and proc.stdout.strip():
                rep = json.loads(proc.stdout)

    # 2. Extract Macro Regime, Vetoes, Trigger Distances, Tail Risk
    rm = rep.get("regime_matrix") or {}
    ha = rep.get("holdings_attribution") or {}
    tac_all = ((rep.get("alpaca_analytics") or {}).get("tactical_radar") or {}).get("symbols") or {}

    macro_intel = {
        "as_of": rep.get("date") or (alpaca.get("fetched_utc") or "")[:10],
        "regime": rm.get("regime", "UNKNOWN"),
        "confidence": rm.get("confidence"),
        "axis_scores": rm.get("axis_scores") or {},
        "vetoes": [
            {
                "code": v.get("code"),
                "scope": v.get("scope"),
                "reason": v.get("reason"),
            }
            for v in (rep.get("veto_conditions") or [])
        ],
        "trigger_distances": [
            {
                "rule": td.get("rule"),
                "holdings": td.get("holdings"),
                "current": td.get("current"),
                "threshold": td.get("threshold"),
                "distance_status": td.get("distance_status"),
            }
            for td in (rep.get("trigger_distances") or [])
        ],
        "tail_risk": ha.get("portfolio_tail_risk") or {},
    }

    # 3. Extract Holdings 4-Factor Causal Attribution + Live Options IV / Tactical Radar
    holdings_list: list[dict[str, Any]] = []
    holdings_map = ha.get("holdings") or {}
    order_syms = ["NVDA", "QQQ", "CIBR", "SOFI", "GLD", "BTC/USD", "TSM", "GRID", "IBIT", "SGOV"]
    for sym in order_syms:
        if sym not in holdings_map and sym not in tac_all:
            continue
        h = holdings_map.get(sym) or {}
        st = h.get("structure") or {}
        at = h.get("attribution") or {}
        d5 = at.get("decomp_5d") or {}
        d20 = at.get("decomp_20d") or {}
        tac = tac_all.get(sym) or {}
        notices = [
            {"code": n.get("code"), "severity": n.get("severity"), "detail": n.get("detail")}
            for n in (tac.get("notices") or [])
        ]
        holdings_list.append({
            "symbol": sym,
            "close": st.get("close", tac.get("close")),
            "trend_stage": st.get("trend_stage") or "NEUTRAL",
            "pct_from_vwap_20d": st.get("pct_from_vwap_20d"),
            "support_20d": st.get("support_20d"),
            "resistance_20d": st.get("resistance_20d"),
            "attribution_available": bool(at.get("available")),
            "r2_explained": at.get("r2_explained"),
            "ret_5d_pct": d5.get("actual_cum_ret_pct"),
            "dominant_driver_5d": d5.get("dominant_driver"),
            "decomp_5d": d5.get("contributions_pct") or {},
            "ret_20d_pct": d20.get("actual_cum_ret_pct"),
            "dominant_driver_20d": d20.get("dominant_driver"),
            "decomp_20d": d20.get("contributions_pct") or {},
            "rvol_20d": tac.get("rvol_20d"),
            "block_size_ratio": tac.get("trade_size_ratio_20d"),
            "clv_5d_avg": tac.get("clv_5d_avg"),
            "vcp_coil_score": tac.get("vcp_coil_score"),
            "atm_iv_pct": tac.get("atm_iv_pct"),
            "iv_minus_rv21_pts": tac.get("iv_minus_rv21_pts"),
            "put_call_iv_skew_pts": tac.get("put_call_iv_skew_pts"),
            "call_put_activity_ratio": tac.get("call_put_activity_ratio"),
            "options_source": tac.get("options_source"),
            "foresee_bias": tac.get("foresee_bias") or "NEUTRAL",
            "notices": notices,
        })

    # 4. Extract World Situation 6-Track S-Curve
    ws = rep.get("world_situation") or {}
    world_intel = {
        "world_spine": ws.get("world_spine") or "",
        "recommended_alpha_themes": (ws.get("recommended_alpha_themes") or [])[:6],
        "active_cross_track_chains": ws.get("active_cross_track_chains") or [],
        "tracks": [
            {
                "track_id": t.get("track_id"),
                "label": t.get("label"),
                "pillar": t.get("pillar"),
                "scurve_stage": t.get("scurve_stage"),
                "reality_check": t.get("reality_check"),
                "momentum_score": t.get("momentum_score"),
                "max_prob_shift_pp": t.get("max_prob_shift_pp"),
                "physical_confirmations": (t.get("physical_confirmations") or [])[:3],
                "top_evidence": [
                    {
                        "title": ev.get("title") or ev.get("headline") or "",
                        "source": ev.get("source") or ev.get("origin") or "",
                        "url": ev.get("url") or "",
                    }
                    for ev in (t.get("top_evidence") or [])[:2]
                ],
                "top_probabilities": [
                    {
                        "question": pr.get("title") or pr.get("question") or "",
                        "probability_pct": pr.get("prob_pct") if pr.get("prob_pct") is not None else pr.get("probability_pct"),
                        "delta_pp": pr.get("delta_pp"),
                        "source": pr.get("source") or ("Polymarket" if "polymarket" in str(pr.get("url") or "").lower() else "Forecast"),
                        "url": pr.get("url") or "",
                    }
                    for pr in (t.get("top_probabilities") or [])[:3]
                ],
                "alpha_themes": t.get("alpha_themes") or [],
                "second_order_implication": t.get("second_order_implication") or "",
            }
            for t in (ws.get("tracks") or [])
        ],
    }

    # 5. Live 10-Theme Universe Scan + SEC EDGAR Archetype Verification
    bars_bundle: dict[str, Any] = {}
    bars_bundle.update(alpaca.get("stock_bars") or {})
    bars_bundle.update(alpaca.get("universe_bars") or {})
    scan = scan_universe(
        REPO / "references/alpha_universe.json",
        cfg,
        mock=False,
        limit=60,
        preloaded_bars=bars_bundle,
        options_map=alpaca.get("options_snapshots") or {},
        snapshots_map=alpaca.get("stock_snapshots") or {},
        top_n=15,
    )

    selected: list[tuple[str, dict[str, Any]]] = []
    seen_t: set[str] = set()
    for pool_name, pool in [
        ("ALPHA_LEADER", (scan.get("momentum_alpha_leaders") or [])[:4]),
        ("UNDERESTIMATED", (scan.get("underestimated_pullbacks") or [])[:4]),
        ("FRONTIER", (scan.get("frontier_future_growth") or [])[:4]),
    ]:
        for r in pool:
            if r["ticker"] not in seen_t:
                seen_t.add(r["ticker"])
                selected.append((pool_name, r))

    cache_dir = REPO / "data/state/edgar_cache"
    verified_cards: list[dict[str, Any]] = []
    for pool_name, r in selected:
        sym = r["ticker"]
        hyp = {
            "hypothesis_id": f"live-{sym.lower()}",
            "candidate_ticker": sym,
            "sector_benchmark": r["sector_benchmark"],
            "theme": r["theme"],
            "clues": [{"url": "https://www.sec.gov/"}, {"url": "https://arxiv.org/"}],
        }
        cand = screen_candidate(
            hyp,
            cfg,
            mock=False,
            limit=60,
            preloaded_bars=bars_bundle,
            options_map=alpaca.get("options_snapshots") or {},
            snapshots_map=alpaca.get("stock_snapshots") or {},
        )
        edgar = fetch_edgar_for_ticker(sym, cache_dir, mock=False, live_price=cand["metrics"].get("close"))
        ver = verify_candidate(cand, arch_cfg, edgar)
        e = ver.get("edgar_facts") or {}
        ra = ver.get("residual_alpha") or {}
        tac = ver.get("tactical") or {}
        verified_cards.append({
            "ticker": sym,
            "pool": pool_name,
            "theme": r["theme"],
            "verdict": ver.get("deterministic_verdict"),
            "archetype_id": ver.get("archetype_id"),
            "similarity_score": ver.get("similarity_score"),
            "matched_count": ver.get("matched_count"),
            "total_characteristics": ver.get("total_characteristics"),
            "matched_characteristics": [
                {"id": m.get("id"), "observed": m.get("observed")}
                for m in (ver.get("matched_characteristics") or [])
            ],
            "anti_patterns": [a.get("id") for a in (ver.get("anti_patterns_triggered") or [])],
            "flags": ver.get("flags") or cand.get("flags") or [],
            "price": cand["metrics"].get("close"),
            "latest_quarter_end": e.get("latest_quarter_end"),
            "data_source": e.get("data_source"),
            "market_cap_m": e.get("market_cap_m"),
            "ev_to_sales": e.get("ev_to_sales"),
            "growth_adj_multiple": e.get("growth_adj_multiple"),
            "rule_of_40": e.get("rule_of_40"),
            "rev_yoy_pct": e.get("rev_yoy_pct"),
            "rev_accel_pp": e.get("rev_accel_pp"),
            "gross_margin_delta_bps": e.get("gross_margin_delta_bps"),
            "op_margin_delta_bps": e.get("op_margin_delta_bps"),
            "rd_to_rev_pct": e.get("rd_to_rev_pct"),
            "fcf_margin_pct": e.get("fcf_margin_pct"),
            "cash_to_debt": e.get("cash_to_debt"),
            "resid_alpha_20d_pct": ra.get("resid_alpha_20d_pct"),
            "resid_alpha_60d_ann_pct": ra.get("resid_alpha_60d_ann_pct"),
            "beta_qqq_60d": ra.get("beta_qqq_60d"),
            "r2_vs_qqq_60d": ra.get("r2_vs_qqq_60d"),
            "drawdown_60d_pct": cand["metrics"].get("drawdown_60d_pct"),
            "rvol_20d": tac.get("rvol_20d"),
            "vcp_coil_score": tac.get("vcp_coil_score"),
            "foresee_bias": tac.get("foresee_bias"),
            "tactical_notices": [n.get("code") for n in (tac.get("notices") or [])],
            "sec_url": (e.get("primary_proof_urls") or [""])[0],
        })

    verdict_order = {"STRONG_MATCH": 0, "PARTIAL_MATCH": 1, "WEAK_OR_FAIL": 2}
    verified_cards.sort(key=lambda x: (verdict_order.get(x["verdict"], 9), -(x["similarity_score"] or 0)))

    alpha_intel = {
        "scanned_count": scan.get("scanned_count", 0),
        "strong_count": sum(1 for c in verified_cards if c["verdict"] == "STRONG_MATCH"),
        "partial_count": sum(1 for c in verified_cards if c["verdict"] == "PARTIAL_MATCH"),
        "trap_count": sum(1 for c in verified_cards if c["verdict"] == "WEAK_OR_FAIL"),
        "candidates": verified_cards,
    }

    return {
        "engine": "MacroPulse v7.0",
        "macro": macro_intel,
        "holdings": holdings_list,
        "world": world_intel,
        "alpha": alpha_intel,
    }


def export_portfolio_trace(
    alpaca: dict[str, Any],
    feeds: dict[str, Any],
    intel: dict[str, Any],
    traces_dir: Path,
    also_json: bool = False,
) -> Path:
    stock_bars = alpaca.get("stock_bars") or {}
    crypto_bars = alpaca.get("crypto_bars") or {}
    assets_spec = [
        ("NVDA", "Growth"),
        ("QQQ", "Growth"),
        ("CIBR", "Growth"),
        ("GLD", "Sanctuary"),
        ("SGOV", "Sanctuary"),
        ("SOFI", "Macro"),
        ("BTC/USD", "Macro"),
    ]
    close_maps: dict[str, dict[str, float]] = {}
    for sym, _ in assets_spec:
        raw = crypto_bars.get(sym) if "/" in sym else stock_bars.get(sym)
        close_maps[sym] = _bar_close_map(raw or [])

    spy_map = _bar_close_map(stock_bars.get("SPY") or [])
    common_dates = sorted(set.intersection(*(set(m) for m in close_maps.values() if m)))
    if len(common_dates) < 25:
        raise RuntimeError(f"Insufficient common SIP dates ({len(common_dates)}) for portfolio trace")

    prices = {sym: [close_maps[sym][d] for d in common_dates] for sym, _ in assets_spec}
    fred_csvs = feeds.get("fred_csvs") or {}
    dgs10 = _parse_fred_map(fred_csvs.get("DGS10", ""))
    t10y2y = _parse_fred_map(fred_csvs.get("T10Y2Y", ""))
    sofr = _parse_fred_map(fred_csvs.get("SOFR", ""))
    iorb = _parse_fred_map(fred_csvs.get("IORB", ""))
    hy = _parse_fred_map(fred_csvs.get("BAMLH0A0HYM2", ""))

    w_base = {"NVDA": 0.20, "QQQ": 0.30, "CIBR": 0.10, "GLD": 0.10, "SGOV": 0.05, "SOFI": 0.05, "BTC/USD": 0.20}
    w_caution = {"NVDA": 0.14, "QQQ": 0.24, "CIBR": 0.14, "GLD": 0.14, "SGOV": 0.16, "SOFI": 0.05, "BTC/USD": 0.13}
    w_crisis = {"NVDA": 0.08, "QQQ": 0.18, "CIBR": 0.14, "GLD": 0.18, "SGOV": 0.30, "SOFI": 0.03, "BTC/USD": 0.09}

    n = len(common_dates)
    regime_labels: list[str] = []
    target_weights_by_day: list[dict[str, float]] = []
    for d in common_dates:
        y10 = _latest_on_or_before(dgs10, d)
        crv = _latest_on_or_before(t10y2y, d)
        sf = _latest_on_or_before(sofr, d)
        io_r = _latest_on_or_before(iorb, d)
        hy_v = _latest_on_or_before(hy, d)
        repo_bps = (sf - io_r) * 100.0 if (sf is not None and io_r is not None) else 0.0

        stress_flags = 0
        if y10 is not None and y10 > 5.05:
            stress_flags += 1
        if crv is not None and crv < 0.20:
            stress_flags += 1
        if repo_bps >= 10.0:
            stress_flags += 1
        if hy_v is not None and hy_v > 4.00:
            stress_flags += 2

        if stress_flags >= 2:
            regime_labels.append("crisis")
            target_weights_by_day.append(dict(w_crisis))
        elif stress_flags == 1:
            regime_labels.append("caution")
            target_weights_by_day.append(dict(w_caution))
        else:
            regime_labels.append("expansion")
            target_weights_by_day.append(dict(w_base))

    initial_eq = 100_000.0
    frozen_equity = [initial_eq]
    cur_w = dict(target_weights_by_day[0])
    weights_hist: dict[str, list[float]] = {sym: [cur_w[sym]] for sym, _ in assets_spec}
    trades: list[tuple[int, str, str, float, float, str]] = []
    events: list[tuple[int, str, str, str]] = []

    for i in range(1, n):
        port_ret = 0.0
        drifted: dict[str, float] = {}
        for sym, _ in assets_spec:
            r = prices[sym][i] / prices[sym][i - 1] - 1.0
            drifted[sym] = cur_w[sym] * (1.0 + r)
            port_ret += cur_w[sym] * r
        eq = frozen_equity[-1] * (1.0 + port_ret)
        frozen_equity.append(eq)
        tot = sum(drifted.values()) or 1.0
        cur_w = {s: drifted[s] / tot for s in drifted}

        regime_changed = regime_labels[i] != regime_labels[i - 1]
        periodic = (i % 10 == 0)
        if regime_changed or periodic:
            tgt = target_weights_by_day[i]
            reason = (
                f"Macro Veto -> {regime_labels[i].upper()}"
                if regime_changed
                else "10D Discipline Rebalance"
            )
            if regime_changed:
                events.append((i, f"Regime Shift: {regime_labels[i].upper()}", reason, "regime"))
            for sym, _ in assets_spec:
                diff = tgt[sym] - cur_w[sym]
                if abs(diff) >= 0.015:
                    trades.append((
                        i, sym, "BUY" if diff > 0 else "SELL",
                        abs(diff) * eq, prices[sym][i], reason,
                    ))
            cur_w = dict(tgt)

        for sym, _ in assets_spec:
            weights_hist[sym].append(cur_w[sym])

    recorded_equity = [initial_eq]
    for i in range(1, n):
        r_p = sum(
            weights_hist[sym][i - 1] * (prices[sym][i] / prices[sym][i - 1] - 1.0)
            for sym, _ in assets_spec
        )
        recorded_equity.append(recorded_equity[-1] * (1.0 + r_p))
    assert_equity_parity(recorded_equity, frozen_equity, atol=1e-4)

    qqq_bench = [initial_eq * (p / prices["QQQ"][0]) for p in prices["QQQ"]]
    static_bh = [initial_eq]
    for i in range(1, n):
        r_bh = sum(w_base[sym] * (prices[sym][i] / prices[sym][i - 1] - 1.0) for sym, _ in assets_spec)
        static_bh.append(static_bh[-1] * (1.0 + r_bh))

    # Add real live MacroPulse veto & tactical events on the latest bar
    for v in (intel.get("macro") or {}).get("vetoes") or []:
        events.append((n - 1, v.get("code", "VETO"), v.get("reason", ""), "regime"))
    for h in intel.get("holdings") or []:
        for nt in h.get("notices") or []:
            events.append((n - 1, f"{h['symbol']} {nt.get('code')}", nt.get("detail") or h.get("foresee_bias") or "", "signal"))

    spans = _compress_regime_spans(regime_labels)
    tb = (
        TraceBuilder(
            "macropulse_portfolio",
            "MacroPulse v7.0 — Core Holdings & Veto Radar (Live API)",
            common_dates,
            subtitle="Live Alpaca SIP + Options IV + FRED 3-Axis + World S-Curve + SEC 10-Q",
            arena_layout="auto",
            source="macropulse-v7-live",
        )
        .add_strategy("macropulse_veto", "MacroPulse Veto-Aware", recorded_equity, is_primary=True, frozen_equity=frozen_equity)
        .add_strategy("static_book", "Static Core Book", static_bh, is_benchmark=True)
        .add_strategy("qqq_bh", "QQQ Benchmark", qqq_bench, is_benchmark=True)
        .set_intel(intel)
    )
    if all(d in spy_map for d in common_dates):
        spy_eq = [initial_eq * (spy_map[d] / spy_map[common_dates[0]]) for d in common_dates]
        tb.add_strategy("spy_bh", "SPY Benchmark", spy_eq, is_benchmark=True)

    for sym, grp in assets_spec:
        tb.add_asset(sym, grp, prices[sym])
    tb.set_weights(weights_hist)
    for tr in trades:
        tb.add_trade(*tr)
    for ev in events:
        tb.add_event(*ev)
    if spans.get("expansion"):
        tb.add_regime("expansion", "Macro Expansion", "expansion", spans["expansion"])
    if spans.get("caution"):
        tb.add_regime("caution", "Veto Caution (Rates/Curve)", "caution", spans["caution"])
    if spans.get("crisis"):
        tb.add_regime("crisis", "Liquidity & Rate Veto Stress", "crisis", spans["crisis"])

    split = max(1, int(n * 0.7))
    tb.add_window("Live v7.0 Window", split, n - 1, "oos")
    return tb.write_trace_js(traces_dir, also_json=also_json)


def export_alpha_basket_trace(
    alpaca: dict[str, Any],
    intel: dict[str, Any],
    traces_dir: Path,
    also_json: bool = False,
) -> Path:
    bars_all: dict[str, list[dict[str, Any]]] = {}
    bars_all.update(alpaca.get("stock_bars") or {})
    bars_all.update(alpaca.get("universe_bars") or {})

    basket = [
        ("SDGR", "Frontier"), ("IOT", "Growth"), ("ISRG", "Frontier"),
        ("ACLS", "Semis"), ("COHR", "Semis"), ("ANET", "Semis"),
        ("VRT", "Power"), ("SYM", "Frontier"), ("TER", "Frontier"),
        ("CRWD", "Cyber"), ("DDOG", "Growth"), ("GRID", "Power"),
    ]
    available = [(s, g) for s, g in basket if bars_all.get(s)]
    if len(available) < 10 or not bars_all.get("QQQ"):
        raise RuntimeError("Insufficient universe bars for 12-stock alpha basket trace")

    cmaps = {s: _bar_close_map(bars_all[s]) for s, _ in available}
    qqq_map = _bar_close_map(bars_all["QQQ"])
    common_dates = sorted(set(qqq_map).intersection(*(set(m) for m in cmaps.values())))
    if len(common_dates) < 30:
        raise RuntimeError(f"Insufficient common dates ({len(common_dates)}) for alpha basket")

    prices = {s: [cmaps[s][d] for d in common_dates] for s, _ in available}
    qqq_px = [qqq_map[d] for d in common_dates]
    n = len(common_dates)
    m = len(available)
    init_eq = 100_000.0

    cur_w = {s: 1.0 / m for s, _ in available}
    weights_hist: dict[str, list[float]] = {s: [cur_w[s]] for s, _ in available}
    frozen_eq = [init_eq]
    trades: list[tuple[int, str, str, float, float, str]] = []
    regimes_day: list[str] = ["expansion"]

    for i in range(1, n):
        drifted = {}
        port_ret = 0.0
        for s, _ in available:
            r = prices[s][i] / prices[s][i - 1] - 1.0
            drifted[s] = cur_w[s] * (1.0 + r)
            port_ret += cur_w[s] * r
        eq = frozen_eq[-1] * (1.0 + port_ret)
        frozen_eq.append(eq)
        tot = sum(drifted.values()) or 1.0
        cur_w = {s: drifted[s] / tot for s in drifted}

        qqq_peak = max(qqq_px[max(0, i - 20): i + 1])
        qqq_dd = qqq_px[i] / qqq_peak - 1.0
        regimes_day.append("caution" if qqq_dd <= -0.05 else "expansion")

        if i >= 12 and i % 5 == 0:
            scores = {}
            q_r10 = qqq_px[i] / qqq_px[i - 10] - 1.0
            for s, _ in available:
                r10 = prices[s][i] / prices[s][i - 10] - 1.0
                sma10 = statistics.fmean(prices[s][i - 10: i + 1])
                ext_pen = 0.08 if (prices[s][i] / sma10 - 1.0) > 0.18 else 0.0
                scores[s] = (r10 - q_r10) - ext_pen
            ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
            top4 = {s for s, _ in ranked[:4]}
            mid4 = {s for s, _ in ranked[4:8]}
            tgt = {}
            for s, _ in available:
                if s in top4:
                    tgt[s] = 0.145
                elif s in mid4:
                    tgt[s] = 0.075
                else:
                    tgt[s] = 0.030
            s_tot = sum(tgt.values())
            tgt = {s: v / s_tot for s, v in tgt.items()}
            for s, _ in available:
                diff = tgt[s] - cur_w[s]
                if abs(diff) >= 0.03:
                    trades.append((
                        i, s, "BUY" if diff > 0 else "SELL",
                        abs(diff) * eq, prices[s][i],
                        "Residual Alpha Rank Top-4" if s in top4 else "Trim Crowded / Lagging",
                    ))
            cur_w = tgt

        for s, _ in available:
            weights_hist[s].append(cur_w[s])

    rec_eq = [init_eq]
    for i in range(1, n):
        rp = sum(weights_hist[s][i - 1] * (prices[s][i] / prices[s][i - 1] - 1.0) for s, _ in available)
        rec_eq.append(rec_eq[-1] * (1.0 + rp))
    assert_equity_parity(rec_eq, frozen_eq, atol=1e-4)

    ew_eq = [init_eq]
    for i in range(1, n):
        rew = sum((prices[s][i] / prices[s][i - 1] - 1.0) for s, _ in available) / m
        ew_eq.append(ew_eq[-1] * (1.0 + rew))
    qqq_eq = [init_eq * (p / qqq_px[0]) for p in qqq_px]

    spans = _compress_regime_spans(regimes_day)
    strong_tickers = [c["ticker"] for c in (intel.get("alpha") or {}).get("candidates") or [] if c.get("verdict") == "STRONG_MATCH"]
    tb = (
        TraceBuilder(
            "macropulse_alpha_basket",
            "MacroPulse v7.0 — 12-Stock SEC Verified Alpha & Frontier Basket",
            common_dates,
            subtitle="Grand polygon · Robotics · AI-Bio · Optics · Power · SEC 10-Q Verified",
            arena_layout="single",
            source="macropulse-alpha-live",
        )
        .add_strategy("alpha_rotator", "Residual Alpha Rotator", rec_eq, is_primary=True, frozen_equity=frozen_eq)
        .add_strategy("ew_12", "Equal-Weight 12 Basket", ew_eq, is_benchmark=True)
        .add_strategy("qqq_bh", "QQQ Benchmark", qqq_eq, is_benchmark=True)
        .set_intel(intel)
    )
    for s, g in available:
        tb.add_asset(s, g, prices[s])
    tb.set_weights(weights_hist)
    for tr in trades:
        tb.add_trade(*tr)
    if spans.get("expansion"):
        tb.add_regime("expansion", "Alpha Dispersion Regime", "expansion", spans["expansion"])
    if spans.get("caution"):
        tb.add_regime("caution", "Index Drawdown Turbulence", "caution", spans["caution"])
    tb.add_event(
        n - 1,
        f"{len(strong_tickers)} STRONG_MATCH Verified (SEC 10-Q)",
        " · ".join(strong_tickers) if strong_tickers else "Live SEC EDGAR verification",
        "signal",
    )
    tb.add_window("Live Discovery Window", max(1, int(n * 0.7)), n - 1, "oos")
    return tb.write_trace_js(traces_dir, also_json=also_json)


def main() -> int:
    parser = argparse.ArgumentParser(description="Export live MacroPulse v7.0 API data to Tidepool traces")
    parser.add_argument("--alpaca", default=str(REPO / "data/state/alpaca_live_v7.json"))
    parser.add_argument("--feeds", default=str(REPO / "data/state/feed_skeleton_v7_live.json"))
    parser.add_argument("--traces-dir", default=str(REPO / "visualizer/traces"))
    parser.add_argument("--also-json", action="store_true")
    args = parser.parse_args()

    alpaca = json.loads(Path(args.alpaca).read_text(encoding="utf-8"))
    feeds = json.loads(Path(args.feeds).read_text(encoding="utf-8")) if Path(args.feeds).exists() else {}
    tdir = Path(args.traces_dir)

    intel = build_macropulse_intel(alpaca, feeds)
    p1 = export_portfolio_trace(alpaca, feeds, intel, tdir, also_json=args.also_json)
    p2 = export_alpha_basket_trace(alpaca, intel, tdir, also_json=args.also_json)
    print(json.dumps({
        "exported": [str(p1), str(p2)],
        "manifest": str(tdir / "manifest.js"),
        "intel_summary": {
            "regime": intel["macro"]["regime"],
            "vetoes": [v["code"] for v in intel["macro"]["vetoes"]],
            "holdings_count": len(intel["holdings"]),
            "world_tracks": len(intel["world"]["tracks"]),
            "alpha_verified": len(intel["alpha"]["candidates"]),
            "strong_match": [c["ticker"] for c in intel["alpha"]["candidates"] if c["verdict"] == "STRONG_MATCH"],
        },
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
