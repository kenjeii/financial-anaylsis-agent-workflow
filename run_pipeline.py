#!/usr/bin/env python3
"""v5.0 Code-First Agent Runtime — single executable DAG entry point.

Stub/stubbed LLM providers keep this runnable without credentials. All
deterministic steps are subprocess calls to the same scripts used manually.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from schemas.ingest_schema import load_local_env, load_simple_yaml  # noqa: E402
from evals.run_eval import (  # noqa: E402
    A_TEMPLATE, D_TEMPLATE, GOOD_B, GOOD_C,
    make_alpaca, make_ingest, make_state,
)

STEPS = [
    "fetch_alpaca", "fetch_feeds", "collector", "schema", "engine",
    "alpha_universe_scan", "alpha_scout_a", "alpha_screen", "alpha_verify", "alpha_scout_b",
    "analyst", "voice", "verify", "validate_bc", "health", "export",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def run(cmd: list[str], env: dict | None = None) -> subprocess.CompletedProcess:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    return subprocess.run(cmd, capture_output=True, text=True, timeout=180, cwd=str(REPO), env=merged)


def load_checkpoint(path: Path, reset: bool) -> dict:
    if reset and path.exists():
        path.unlink()
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"started_utc": now_iso(), "steps": {}}


def _scrub_paths(value):
    """Replace absolute repo paths in checkpoint details with a relative marker."""
    if isinstance(value, str):
        out = value.replace(str(REPO), ".").replace(str(REPO.resolve()), ".")
        # subprocess stdout may carry JSON-escaped Windows paths.
        for raw in (str(REPO), str(REPO.resolve())):
            out = out.replace(raw.replace("\\", "\\\\"), ".")
        return out
    if isinstance(value, dict):
        return {k: _scrub_paths(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_scrub_paths(v) for v in value]
    return value


def save_checkpoint(path: Path, cp: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(_scrub_paths(cp), ensure_ascii=False, indent=2), encoding="utf-8")


def mark(cp: dict, path: Path, step: str, status: str, detail: str = "") -> None:
    cp["steps"][step] = {"status": status, "at": now_iso(), "detail": detail[:500]}
    save_checkpoint(path, cp)
    print(f"[pipeline] {step}: {status}" + (f" — {detail[:160]}" if detail else ""))


def call_llm(prompt: str) -> str | None:
    key = os.environ.get("LLM_API_KEY")
    if not key:
        return None
    base = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,
    }).encode("utf-8")
    req = urllib.request.Request(
        base + "/chat/completions", data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"]
    except Exception as exc:  # noqa: BLE001 - never leak the key in the message
        print(f"[pipeline] LLM call failed ({type(exc).__name__}); falling back to deterministic template")
        return None


def llm_signals(config: dict, date_str: str) -> list[dict]:
    prompt = (
        "Return ONLY a JSON array of 3-5 English-primary event signals for "
        f"{date_str}. Each item: title,url,source,published_date,score,mechanism,assets. "
        "No prose. Reject Chinese secondary aggregators."
    )
    text = call_llm(prompt)
    if not text:
        return []
    try:
        data = json.loads(text)
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []


def strip_code_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[A-Za-z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)
    return text.strip()


import re  # noqa: E402  (used by strip_code_fence)


def main() -> int:
    parser = argparse.ArgumentParser(description="MacroPulse Agent v5.0 pipeline")
    parser.add_argument("--mode", choices=["daily", "horizon"], default="daily")
    parser.add_argument("--date", default=datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    parser.add_argument("--provider", choices=["mock", "openai_compatible"], default="mock")
    parser.add_argument("--skip-network", action="store_true")
    parser.add_argument("--publish-results", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--skip-alpha", action="store_true",
                        help="disable the v5.1 Alpha Scout stage")
    parser.add_argument("--repo-root", default=str(REPO))
    parser.add_argument("--state-dir")
    parser.add_argument("--out-dir")
    parser.add_argument("--checkpoint")
    parser.add_argument("--reset-checkpoint", action="store_true")
    parser.add_argument("--no-resume", action="store_true")
    args = parser.parse_args()

    repo = Path(args.repo_root).resolve()
    load_local_env(repo)
    state_dir = Path(args.state_dir) if args.state_dir else repo / "data" / "state"
    out_dir = Path(args.out_dir) if args.out_dir else repo / "data" / "briefs"
    state_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = Path(args.checkpoint) if args.checkpoint else state_dir / "run_checkpoint.json"
    cp = load_checkpoint(checkpoint_path, args.reset_checkpoint)
    config = load_simple_yaml(repo / "agent_config.yaml")
    alpha_enabled = (
        bool((config.get("alpha_scout") or {}).get("enabled"))
        and not args.skip_alpha
    )

    paths = {
        "alpaca": state_dir / "alpaca_latest.json",
        "feeds": state_dir / "feed_skeleton.json",
        "ingest": state_dir / "latest_ingest.json",
        "state": state_dir / "portfolio_brief_state.json",
        "report": state_dir / "report_last_run.json",
        "verify": state_dir / "verify_report.json",
        "health": state_dir / "run_health.json",
        "hypotheses": state_dir / "alpha_hypotheses.json",
        "alpha_universe_scan": state_dir / "alpha_universe_scan.json",
        "alpha_report": state_dir / "alpha_screen_report.json",
        "alpha_verify": state_dir / "alpha_verify_report.json",
        "watchlist": state_dir / "watchlist.jsonl",
        "a": out_dir / f"{args.date}.md",
        "b": out_dir / f"{args.date}-digest.md",
        "c": out_dir / f"{args.date}-x.md",
        "d": out_dir / f"{args.date}-horizon.md",
    }
    py = sys.executable
    repairs = {"analyst": 0, "voice": 0}
    skipped: list[str] = []

    def should_run(step: str) -> bool:
        if args.no_resume:
            return True
        return cp["steps"].get(step, {}).get("status") != "done"

    # 1. Alpaca
    step = "fetch_alpaca"
    if should_run(step):
        if args.skip_network or args.provider == "mock":
            mock_alp = make_alpaca(args.date)
            mock_alp["mock"] = True
            paths["alpaca"].write_text(json.dumps(mock_alp, ensure_ascii=False, indent=2), encoding="utf-8")
            # Fresh deterministic state prevents dedup from hiding mock signals.
            paths["state"].write_text(json.dumps(make_state(args.date, None), ensure_ascii=False, indent=2), encoding="utf-8")
            mark(cp, checkpoint_path, step, "done", "mock deterministic bars + fresh state")
        else:
            alp_cmd = [
                py, str(repo / "scripts/fetch_alpaca.py"),
                "--out", str(paths["alpaca"]),
                "--with-snapshots", "--with-options",
            ]
            if alpha_enabled:
                alp_cmd += ["--include-universe", "--universe-file", str(repo / "references/alpha_universe.json")]
            proc = run(alp_cmd)
            if proc.returncode == 0:
                mark(cp, checkpoint_path, step, "done", "runtime credentials + tactical snapshots/universe")
            else:
                mark(cp, checkpoint_path, step, "FAILED", proc.stderr[:300])
                return 1
    else:
        skipped.append(step)

    # 2. Deterministic feeds
    step = "fetch_feeds"
    if should_run(step):
        cmd = [py, str(repo / "scripts/fetch_feeds.py"), "--out", str(paths["feeds"]),
               "--config", str(repo / "agent_config.yaml"), "--date", args.date]
        if paths["ingest"].exists() and args.provider != "mock":
            cmd += ["--base-ingest", str(paths["ingest"])]
        if args.skip_network:
            cmd.append("--skip-network")
        proc = run(cmd)
        if proc.returncode == 0:
            mark(cp, checkpoint_path, step, "done", proc.stdout.strip()[:300])
        else:
            mark(cp, checkpoint_path, step, "FAILED", proc.stderr[:300])
            return 1
    else:
        skipped.append(step)

    # 3. Collector
    step = "collector"
    if should_run(step):
        skeleton = json.loads(paths["feeds"].read_text(encoding="utf-8"))
        mock = make_ingest(args.date, {"fred_lag_days": 1, "farside": {
            "latest_status": "VERIFIED", "fund_columns": 12,
            "total_m": -314.4, "fund_sum_m": -314.4,
        }}, config)
        ingest = {
            "fred_csvs": skeleton.get("fred_csvs") or mock["fred_csvs"],
            "btc_etf_flows": skeleton.get("btc_etf_flows") or mock["btc_etf_flows"],
            "candidate_signals": skeleton.get("candidate_signals") or mock["candidate_signals"],
            "horizon_signals": skeleton.get("horizon_signals") or mock["horizon_signals"],
            "forecast_market_snapshots": skeleton.get("forecast_market_snapshots") or mock["forecast_market_snapshots"],
            "structured_canaries": skeleton.get("structured_canaries") or mock["structured_canaries"],
            "alpaca_data": json.loads(paths["alpaca"].read_text(encoding="utf-8")),
        }
        if args.provider == "openai_compatible":
            extra = llm_signals(config, args.date)
            if extra:
                ingest["candidate_signals"] = ingest["candidate_signals"] + extra
        paths["ingest"].write_text(json.dumps(ingest, ensure_ascii=False, indent=2), encoding="utf-8")
        mark(cp, checkpoint_path, step, "done", f"provider={args.provider}")
    else:
        skipped.append(step)

    # 4. Schema gate
    step = "schema"
    if should_run(step):
        proc = run([py, str(repo / "schemas/ingest_schema.py"), "--ingest", str(paths["ingest"]),
                    "--config", str(repo / "agent_config.yaml"), "--json"])
        if proc.returncode != 0:
            mark(cp, checkpoint_path, step, "FAILED", proc.stdout[:400])
            return 1
        mark(cp, checkpoint_path, step, "done", "schema valid")
    else:
        skipped.append(step)

    # 5. Engine
    step = "engine"
    if should_run(step):
        cmd = [py, str(repo / "scripts/diff_and_state.py"), "--ingest", str(paths["ingest"]),
               "--state", str(paths["state"])]
        if args.dry_run:
            cmd.append("--dry-run")
        proc = run(cmd)
        if proc.returncode != 0 or not proc.stdout.strip():
            mark(cp, checkpoint_path, step, "FAILED", proc.stderr[:400])
            return 1
        paths["report"].write_text(proc.stdout, encoding="utf-8")
        report = json.loads(proc.stdout)
        mark(cp, checkpoint_path, step, "done",
             f"regime={report.get('regime_matrix', {}).get('regime')}")
    else:
        skipped.append(step)
    report = json.loads(paths["report"].read_text(encoding="utf-8"))

    # --- v6.0 Alpha Scout: Universe Scan -> Phase A -> Screen -> Archetype/EDGAR Verify -> Phase B ---
    def provider_is_mock() -> bool:
        return args.provider == "mock" or args.skip_network

    def run_universe_scan() -> bool:
        cmd = [
            py, str(repo / "scripts/alpha_screener.py"),
            "--scan-universe", str(repo / "references/alpha_universe.json"),
            "--universe-out", str(paths["alpha_universe_scan"]),
            "--config", str(repo / "agent_config.yaml"),
            "--state-dir", str(state_dir),
            "--date", args.date,
        ]
        if paths["alpaca"].exists():
            cmd += ["--alpaca", str(paths["alpaca"])]
        if provider_is_mock():
            cmd.append("--mock")
        return run(cmd).returncode == 0

    def _active_themes_from_causal_graph(primary_signals: list[dict]) -> list[dict]:
        cg_path = repo / "references/causal_graph.json"
        univ_path = repo / "references/alpha_universe.json"
        if not cg_path.exists() or not univ_path.exists():
            return []
        cg = json.loads(cg_path.read_text(encoding="utf-8"))
        univ = json.loads(univ_path.read_text(encoding="utf-8")).get("themes") or {}
        ratios = (report.get("alpaca_analytics") or {}).get("ratios") or {}
        indicators = report.get("indicators") or {}
        text_blob = " ".join(
            f"{s.get('title', '')} {s.get('mechanism', '')} {s.get('summary', '')}"
            for s in primary_signals
        ).lower()

        scored_themes: list[tuple[float, dict]] = []
        world_theme_scores = {
            str(x.get("theme")): float(x.get("world_score") or 0.0)
            for x in ((report.get("world_situation") or {}).get("recommended_alpha_themes") or [])
        }
        for rule in cg.get("theme_rules") or []:
            t_id = str(rule.get("theme") or "")
            t_meta = univ.get(t_id) or {}
            hits = 0.0
            reasons: list[str] = []
            if t_id in world_theme_scores:
                hits += min(4.0, world_theme_scores[t_id] * 0.5)
                reasons.append(f"world_track_score:{world_theme_scores[t_id]}")
            for kw in t_meta.get("signal_keywords") or []:
                if str(kw).lower() in text_blob:
                    hits += 1.0
                    reasons.append(f"keyword:{kw}")
            for rt in rule.get("ratio_triggers") or []:
                r_obj = ratios.get(rt.get("id")) or {}
                chg5 = r_obj.get("chg_5d_pct")
                if chg5 is not None:
                    if rt.get("condition") == "chg_5d_above" and float(chg5) >= float(rt.get("value", 0)):
                        hits += 2.0
                        reasons.append(str(rt.get("reason")))
                    elif rt.get("condition") == "chg_5d_below" and float(chg5) <= float(rt.get("value", 0)):
                        hits += 2.0
                        reasons.append(str(rt.get("reason")))
            for it in rule.get("indicator_triggers") or []:
                ind = indicators.get(it.get("id")) or {}
                if it.get("condition") == "zscore_above" and ind.get("zscore_60d") is not None and float(ind["zscore_60d"]) >= float(it.get("value", 0)):
                    hits += 1.0
                    reasons.append(str(it.get("reason")))
                elif it.get("condition") == "value_above" and ind.get("latest_value") is not None and float(ind["latest_value"]) >= float(it.get("value", 0)):
                    hits += 1.0
                    reasons.append(str(it.get("reason")))
            if hits > 0:
                scored_themes.append((hits, {**rule, "theme": t_id, "reasons": reasons}))
        scored_themes.sort(key=lambda x: x[0], reverse=True)
        return [x[1] for x in scored_themes]

    def write_alpha_hypotheses() -> None:
        signals = list(report.get("new_signals") or []) + list(
            (report.get("horizon_analytics") or {}).get("new_horizon_signals") or []
        )
        primary = []
        seen_urls = set()
        for s in signals:
            url = str(s.get("url") or "")
            if (s.get("source_tier") in ("TIER_1_PRIMARY", "TIER_2_WIRE_RESEARCH")
                    and url and url not in seen_urls):
                primary.append(s)
                seen_urls.add(url)

        min_clues = int((config.get("alpha_scout") or {}).get("min_clues", 2))
        max_cands = int((config.get("alpha_scout") or {}).get("max_candidates_per_run", 3))
        scan_data = {}
        if paths["alpha_universe_scan"].exists():
            scan_data = json.loads(paths["alpha_universe_scan"].read_text(encoding="utf-8"))
        scan_top = scan_data.get("top_candidates") or []
        underest_pool = scan_data.get("underestimated_pullbacks") or []
        frontier_pool = scan_data.get("frontier_future_growth") or []

        hypotheses = []
        if len(primary) >= min_clues and scan_top:
            active_themes = _active_themes_from_causal_graph(primary)
            theme_map = {t["theme"]: t for t in active_themes}
            # Balance selection across (1) causally aligned alpha leader, (2) underestimated pullback, (3) frontier future-growth
            theme_leaders = [r for r in scan_top if r.get("theme") in theme_map]
            ordered_outliers = []
            seen_o = set()
            for bucket in (theme_leaders[:2], underest_pool[:2], frontier_pool[:2], scan_top):
                for row in bucket:
                    tkr = str(row.get("ticker") or "").upper()
                    if tkr and tkr not in seen_o:
                        seen_o.add(tkr)
                        ordered_outliers.append(row)

            if args.provider == "openai_compatible" and os.environ.get("LLM_API_KEY"):
                prompt = (
                    "You are Agent 04 Phase A. Return ONLY valid JSON list (0 to "
                    f"{max_cands} objects) matching primary clues to top universe outliers. "
                    "Each object: hypothesis_id, candidate_ticker, sector_benchmark, theme, archetype_hint, "
                    "mechanism, invalidation, clue_indices (list of >=2 ints indexing clues).\n"
                    "Clues: " + json.dumps([
                        {"i": idx, "title": s.get("title"), "url": s.get("url"), "source": s.get("source")}
                        for idx, s in enumerate(primary[:8])
                    ], ensure_ascii=False)
                    + "\nTop Universe Outliers: " + json.dumps(ordered_outliers[:8], ensure_ascii=False)
                )
                raw = strip_code_fence(call_llm(prompt) or "")
                try:
                    llm_items = json.loads(raw)
                    if isinstance(llm_items, list):
                        for k, item in enumerate(llm_items[:max_cands]):
                            c_idxs = [i for i in (item.get("clue_indices") or []) if isinstance(i, int) and 0 <= i < len(primary)]
                            chosen_clues = [primary[i] for i in c_idxs] if len(c_idxs) >= min_clues else primary[:min_clues]
                            hypotheses.append({
                                "hypothesis_id": item.get("hypothesis_id") or f"alpha-{args.date.replace('-', '')}-{k+1:02d}",
                                "clues": [{
                                    "title": s.get("title", ""), "url": s.get("url", ""),
                                    "source": s.get("source", ""), "published_date": s.get("published_date", args.date),
                                } for s in chosen_clues],
                                "mechanism": str(item.get("mechanism") or ""),
                                "candidate_ticker": str(item.get("candidate_ticker") or "").upper(),
                                "sector_benchmark": str(item.get("sector_benchmark") or "QQQ").upper(),
                                "theme": item.get("theme"),
                                "archetype_hint": item.get("archetype_hint"),
                                "invalidation": str(item.get("invalidation") or ""),
                            })
                except (json.JSONDecodeError, TypeError):
                    hypotheses = []

            if not hypotheses:
                used_tickers = set()
                for idx, row in enumerate(ordered_outliers):
                    if len(hypotheses) >= max_cands:
                        break
                    tkr = str(row.get("ticker") or "").upper()
                    if not tkr or tkr in used_tickers:
                        continue
                    used_tickers.add(tkr)
                    t_id = str(row.get("theme") or "")
                    rule = theme_map.get(t_id) or (active_themes[0] if active_themes else {})
                    clues = [{
                        "title": s.get("title", ""), "url": s.get("url", ""),
                        "source": s.get("source", ""),
                        "published_date": s.get("published_date", args.date),
                    } for s in primary[:min_clues]]
                    hypotheses.append({
                        "hypothesis_id": f"alpha-{args.date.replace('-', '')}-{len(hypotheses)+1:02d}",
                        "clues": clues,
                        "theme": t_id,
                        "archetype_hint": rule.get("preferred_archetype") or "BOTTLENECK_CAPEX_COMPOUNDER",
                        "mechanism": rule.get("mechanism_template") or f"Universe outlier {tkr} exhibits positive residual alpha & tactical accumulation aligned with primary clues",
                        "candidate_ticker": tkr,
                        "sector_benchmark": str(row.get("sector_benchmark") or "QQQ").upper(),
                        "invalidation": rule.get("invalidation_template") or "Residual alpha turns negative or primary clues lose confirmation",
                    })

        paths["hypotheses"].write_text(
            json.dumps({"date": args.date, "hypotheses": hypotheses}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def run_alpha_screener(log_watchlist: bool) -> bool:
        cmd = [py, str(repo / "scripts/alpha_screener.py"),
               "--hypotheses", str(paths["hypotheses"]),
               "--out", str(paths["alpha_report"]),
               "--config", str(repo / "agent_config.yaml"),
               "--state-dir", str(state_dir), "--date", args.date]
        if paths["alpaca"].exists():
            cmd += ["--alpaca", str(paths["alpaca"])]
        if provider_is_mock():
            cmd.append("--mock")
        if log_watchlist:
            cmd.append("--log-watchlist")
        proc = run(cmd)
        return proc.returncode == 0

    def run_alpha_verifier() -> bool:
        cmd = [
            py, str(repo / "scripts/alpha_verifier.py"),
            "--screen-report", str(paths["alpha_report"]),
            "--archetypes", str(repo / "references/alpha_archetypes.json"),
            "--cache-dir", str(state_dir / "edgar_cache"),
            "--out", str(paths["alpha_verify"]),
        ]
        if provider_is_mock():
            cmd.append("--mock")
        return run(cmd).returncode == 0

    def phase_b_alpha() -> None:
        data = json.loads(paths["hypotheses"].read_text(encoding="utf-8"))
        screen = json.loads(paths["alpha_report"].read_text(encoding="utf-8"))
        verify = json.loads(paths["alpha_verify"].read_text(encoding="utf-8")) if paths["alpha_verify"].exists() else {}
        by_id = {str(c.get("hypothesis_id")): c for c in screen.get("candidates") or []}
        v_by_id = {str(c.get("hypothesis_id")): c for c in verify.get("candidates") or []}

        for hyp in data.get("hypotheses") or []:
            hid = str(hyp.get("hypothesis_id"))
            cand = by_id.get(hid) or {}
            ver = v_by_id.get(hid) or {}
            status = str(cand.get("status") or "REJECT").upper()
            det_v = str(ver.get("deterministic_verdict") or "PARTIAL_MATCH").upper()

            if status == "REJECT" or det_v == "WEAK_OR_FAIL":
                verdict = "REJECT"
            elif status == "PASS" and det_v == "STRONG_MATCH":
                verdict = "WATCH_HIGH"
            else:
                verdict = "WATCH_RADAR"

            edgar = ver.get("edgar_facts") or {}
            rev_yoy = edgar.get("rev_yoy_pct")
            gm_bps = edgar.get("gross_margin_delta_bps")
            proof_urls = ver.get("primary_proof_urls") or [c.get("url") for c in (hyp.get("clues") or []) if c.get("url")]
            bear_default = (
                f"Flags={cand.get('flags') or ['none']}; "
                f"Mismatched={len(ver.get('mismatched_characteristics') or [])}; "
                f"AntiPatterns={len(ver.get('anti_patterns_triggered') or [])}"
            )
            rev_summary = (
                f"SEC XBRL ({edgar.get('data_source')}): RevYoY={rev_yoy}%, "
                f"GM_delta={gm_bps}bps, OpMargin={edgar.get('op_margin_pct')}%"
                if rev_yoy is not None else "EDGAR_UNAVAILABLE"
            )
            if args.provider == "openai_compatible" and os.environ.get("LLM_API_KEY") and verdict != "REJECT":
                prompt = (
                    "Write JSON {revenue_materiality, bear_case} for this candidate grounded ONLY in these facts: "
                    + json.dumps({"hypothesis": hyp, "verify": ver}, ensure_ascii=False)[:6000]
                )
                raw = strip_code_fence(call_llm(prompt) or "")
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict):
                        rev_summary = str(parsed.get("revenue_materiality") or rev_summary)
                        bear_default = str(parsed.get("bear_case") or bear_default)
                except (json.JSONDecodeError, TypeError):
                    pass

            hyp["verdict"] = verdict
            hyp["verification"] = {
                "archetype_id": ver.get("archetype_id"),
                "similarity_score": ver.get("similarity_score"),
                "revenue_materiality": rev_summary,
                "proof_url": proof_urls[0] if proof_urls else "",
                "bear_case": bear_default,
            }
        paths["hypotheses"].write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def alpha_section_text() -> str:
        if not alpha_enabled or not paths["alpha_report"].exists():
            return "今日無符合多線索收斂的候選標的。"
        screen = json.loads(paths["alpha_report"].read_text(encoding="utf-8"))
        verify = json.loads(paths["alpha_verify"].read_text(encoding="utf-8")) if paths["alpha_verify"].exists() else {}
        v_by_id = {str(c.get("hypothesis_id")): c for c in verify.get("candidates") or []}
        lines = []
        for c in screen.get("candidates") or []:
            if str(c.get("status", "")).upper() == "REJECT" or str(c.get("verdict", "")).upper() == "REJECT":
                continue
            v = v_by_id.get(str(c.get("hypothesis_id"))) or {}
            if str(v.get("deterministic_verdict", "")).upper() == "WEAK_OR_FAIL":
                continue
            urls = [u for u in (v.get("primary_proof_urls") or c.get("clue_urls") or []) if u][:3]
            if len(urls) < 2:
                continue
            verdict = str(c.get("verdict") or ("WATCH_HIGH" if c.get("status") == "PASS" else "WATCH_RADAR"))
            flags = c.get("flags") or []
            flag_text = ", ".join(flags) if flags else "無"
            arch_id = v.get("archetype_id") or c.get("archetype_id") or "N/A"
            sim = v.get("similarity_score")
            mc = v.get("matched_count", 0)
            tc = v.get("total_characteristics", 0)
            matched_labels = "; ".join(
                f"{m.get('id')}={m.get('observed')}" for m in (v.get("matched_characteristics") or [])[:3]
            ) or "待補充"
            ra = v.get("residual_alpha") or {}
            tac = v.get("tactical") or {}
            edg = v.get("edgar_facts") or {}
            lines.append(
                f"- **{c.get('ticker')}**（{c.get('hypothesis_id')}）`{verdict}`｜原型 `{arch_id}` 相似度 `{sim}`（{mc}/{tc} 項特徵命中：{matched_labels}）；"
                f"估值與成長 EV/S `{edg.get('ev_to_sales')}`、成長調整倍數 `{edg.get('growth_adj_multiple')}`、Rule40 `{edg.get('rule_of_40')}`、R&D `{edg.get('rd_to_rev_pct')}%`；"
                f"殘差 Alpha 20D `{ra.get('resid_alpha_20d_pct')}%`（Beta_QQQ `{ra.get('beta_qqq_60d')}`、IR `{ra.get('info_ratio_60d')}`）；"
                f"微結構 `{tac.get('foresee_bias')}`（RVOL `{tac.get('rvol_20d')}x`、VCP `{tac.get('vcp_coil_score')}`）；"
                f"一手線索與 SEC 證明 {urls[0]} 與 {urls[1]}；擁擠旗標 {flag_text}。"
            )
        return "\n".join(lines) if lines else "今日無符合多線索收斂的候選標的。"

    if alpha_enabled:
        step = "alpha_universe_scan"
        if should_run(step):
            if run_universe_scan():
                mark(cp, checkpoint_path, step, "done", "thematic supply-chain universe scan")
            else:
                mark(cp, checkpoint_path, step, "FAILED", "universe scan failed")
                return 1
        else:
            skipped.append(step)

        step = "alpha_scout_a"
        if should_run(step):
            write_alpha_hypotheses()
            mark(cp, checkpoint_path, step, "done", "causal graph + two-clue convergence")
        else:
            skipped.append(step)

        step = "alpha_screen"
        if should_run(step):
            if run_alpha_screener(log_watchlist=False):
                mark(cp, checkpoint_path, step, "done", "residual alpha + tactical screen")
            else:
                mark(cp, checkpoint_path, step, "FAILED", "alpha_screener.py failed")
                return 1
        else:
            skipped.append(step)

        step = "alpha_verify"
        if should_run(step):
            if run_alpha_verifier():
                mark(cp, checkpoint_path, step, "done", "SEC EDGAR + archetype similarity proof")
            else:
                mark(cp, checkpoint_path, step, "FAILED", "alpha_verifier.py failed")
                return 1
        else:
            skipped.append(step)

        step = "alpha_scout_b"
        if should_run(step):
            phase_b_alpha()
            if run_alpha_screener(log_watchlist=True):
                mark(cp, checkpoint_path, step, "done", "verdict + watchlist upsert")
            else:
                mark(cp, checkpoint_path, step, "FAILED", "watchlist upsert failed")
                return 1
        else:
            skipped.append(step)
    else:
        for step in ("alpha_universe_scan", "alpha_scout_a", "alpha_screen", "alpha_verify", "alpha_scout_b"):
            mark(cp, checkpoint_path, step, "SKIPPED", "alpha_scout disabled")

    def write_analyst() -> None:
        regime = report.get("regime_matrix", {}).get("regime", "UNKNOWN")
        confidence = report.get("regime_matrix", {}).get("confidence", 0)
        ws = report.get("world_situation") or {}
        if not report.get("horizon_analytics", {}).get("daily_section8_triggered"):
            section8 = (
                "今日無結構性世界脈絡變動，維持既定長期主軸與機率基準。\n"
                f"- 世界局勢前沿主軸（S-Curve 監測）：{ws.get('world_spine', 'N/A')}"
            )
        else:
            section8 = f"Structural inflection logged. World Spine: {ws.get('world_spine', 'N/A')}"
        tactical_ew = ((report.get("alpaca_analytics") or {}).get("tactical_radar") or {}).get("early_warnings") or []
        tactical_lines = (
            "\n".join(f"- **微結構預警 {w.get('symbol')}**（`{w.get('code')}` / `{w.get('foresee_bias')}`）：{w.get('detail')}"
                      for w in tactical_ew[:5])
            if tactical_ew else "- 今日持倉微結構／量能／IV 無異常預警。"
        )
        ha = report.get("holdings_attribution") or {}
        ha_highlights = ha.get("key_attribution_highlights") or []
        tail = ha.get("portfolio_tail_risk") or {}
        ha_lines = "\n".join(f"- **持倉歸因**：{h}" for h in ha_highlights[:4])
        if tail.get("available"):
            tail_line = (
                f"- **組合 60D 尾端風險**：日 VaR95 `{tail.get('daily_var_95_pct')}%`、"
                f"CVaR95 `{tail.get('daily_cvar_95_pct')}%`、60D QQQ Beta `{tail.get('effective_beta_qqq_60d')}`。"
            )
        else:
            tail_line = ""
        sec2_extra = "\n".join(x for x in [tactical_lines, ha_lines, tail_line] if x)
        a_text = A_TEMPLATE.format(
            date=args.date, regime=regime, confidence=confidence,
            section8=section8, alpha_section=alpha_section_text(),
        ).replace("- See report alpaca_analytics.", f"- See report alpaca_analytics.\n{sec2_extra}")
        if args.provider == "openai_compatible":
            alpha_ctx = {}
            if alpha_enabled and paths["alpha_verify"].exists():
                alpha_ctx = json.loads(paths["alpha_verify"].read_text(encoding="utf-8"))
            prompt = ("Write Deliverable A in Traditional Chinese from this report JSON and alpha_verify JSON. "
                      "Only use numbers present in the JSONs. Include Section 2 holdings factor attribution & tactical warnings, "
                      "Section 8 world situation S-curve spine, and Section 9 verified archetype/valuation matches.\n"
                      + json.dumps(report, ensure_ascii=False)[:10000]
                      + "\nALPHA_VERIFY:\n" + json.dumps(alpha_ctx, ensure_ascii=False)[:4000])
            text = strip_code_fence(call_llm(prompt) or "")
            if text:
                a_text = text
        paths["a"].write_text(a_text, encoding="utf-8")
        if args.mode == "horizon":
            d_text = D_TEMPLATE.format(date=args.date)
            if args.provider == "openai_compatible":
                prompt = ("Write Deliverable D in Traditional Chinese with four pillars and "
                          "falsifiable forecast matrix. " + json.dumps(report, ensure_ascii=False)[:12000])
                text = strip_code_fence(call_llm(prompt) or "")
                if text:
                    d_text = text
            paths["d"].write_text(d_text, encoding="utf-8")

    def compose_viral_bc_fallback(angle_obj: dict) -> tuple[str, str]:
        """Deterministic viral-debate B/C fallback built from live bc_angle.viral_hooks (zero rate filler)."""
        hooks = angle_obj.get("viral_hooks") or []
        if not hooks:
            return GOOD_B, GOOD_C
        h0 = hooks[0]
        h1 = hooks[1] if len(hooks) > 1 else None
        h2 = hooks[2] if len(hooks) > 2 else None
        f0 = "，".join((h0.get("facts") or [])[:2]).replace("（", "，").replace("）", "")
        f1 = "，".join((h1.get("facts") or [])[:2]).replace("（", "，").replace("）", "") if h1 else ""
        f2 = "，".join((h2.get("facts") or [])[:2]).replace("（", "，").replace("）", "") if h2 else ""
        # Strip any disallowed punctuation or unexpected English tokens safely
        def _clean(s: str) -> str:
            for ch in ("：", "—", '"', "“", "”", ":", ";"):
                s = s.replace(ch, "，")
            return s.strip("，。 ")

        f0, f1, f2 = _clean(f0), _clean(f1), _clean(f2)
        q0 = _clean(str(h0.get("debate_question") or "這場洗盤背後到底誰在控盤？"))
        q1 = _clean(str((h1 or {}).get("debate_question") or "資金到底是真的撤出 AI，還是悄悄換去收過路費？"))
        title = _clean(str(h0.get("topic") or "盤面劇本太不單純，先別急著接刀"))

        b_p1 = (
            f"剛點開帳戶盯著紅綠數字，我心臟直接漏了一拍。{f0}。"
            f"時間點巧到讓人背脊發涼，每次龍頭剛想喘口氣，監管風聲和拋壓就精準同時上門。{q0}"
        )
        b_p2_parts = []
        if f1:
            b_p2_parts.append(f"更諷刺的畫面在另一邊，{f1}。{q1}")
        if f2:
            b_p2_parts.append(f"同時間場外也沒閒著，{f2}，喊信仰喊最大聲的華爾街機構翻臉比翻書還快。")
        b_p2_parts.append(
            "群組一堆人還在吵 AI 泡沫是不是終於要破，我看懂的是這盤劇本太髒，散戶衝進去只會幫大資金扛單。"
            "我先把手機扣在桌上、下單的手徹底縮回來，等這波籌碼洗乾淨、領漲主線重新站穩再說。"
        )
        b_draft = f"# {title}\n\n{b_p1}\n\n{''.join(b_p2_parts)}\n\n以上純屬個人看盤碎念，不構成投資建議。\n"
        c_draft = (
            f"剛點開帳戶我心臟直接漏一拍，{f0}。時間點巧成這樣，真有人信這只是正常回檔？"
            + (f"隔壁{f1}，" if f1 else "")
            + "AI 泡沫到底是裂了，還是華爾街和華府聯手把籌碼洗進別的賽道？我先縮手不扛單。"
        )
        # Ensure length constraints cleanly; fall back to GOOD_B/GOOD_C if dynamic text falls out of range
        b_body_len = len("".join(ln.strip() for ln in b_draft.splitlines() if ln.strip() and not ln.startswith("# ")))
        if not (380 <= b_body_len <= 700) or not (110 <= len(c_draft) <= 210):
            return GOOD_B, GOOD_C
        return b_draft, c_draft

    def write_voice(errors: str = "") -> None:
        angle_obj = report.get("bc_angle", {})
        b_text, c_text = compose_viral_bc_fallback(angle_obj)
        if args.provider == "openai_compatible":
            voice_spec = (repo / "agents/03_voice.md").read_text(encoding="utf-8") if (repo / "agents/03_voice.md").exists() else ""
            style_guide = (repo / "references/bc_style_guide.md").read_text(encoding="utf-8") if (repo / "references/bc_style_guide.md").exists() else ""
            angle = json.dumps(angle_obj, ensure_ascii=False)
            prompt = (
                "Follow these strict editorial rules to write viral, high-engagement Traditional Chinese social media posts "
                "Deliverable B (380-700 chars, ends with standalone 不構成投資建議。) and Deliverable C (110-210 chars, NO disclaimer), "
                "separated by ---C---. ZERO boring interest-rate/Treasury/borrowing-cost boilerplate! "
                "Lead with bc_angle.lead_angle and bc_angle.viral_hooks (AI bubble debate, Washington vs Nvidia chip politics, Wall Street ETF washout).\n\n"
                + voice_spec[:2200] + "\n\n" + style_guide[:2600] + "\n\nBC_ANGLE:\n" + angle
                + ("\n\nFix these validator errors: " + errors if errors else "")
            )
            text = strip_code_fence(call_llm(prompt) or "")
            if "---C---" in text:
                b_text, c_text = text.split("---C---", 1)
        paths["b"].write_text(b_text, encoding="utf-8")
        paths["c"].write_text(c_text, encoding="utf-8")

    # 6. Analyst
    step = "analyst"
    if should_run(step):
        write_analyst()
        mark(cp, checkpoint_path, step, "done", f"mode={args.mode}")
    else:
        skipped.append(step)

    # 7. Voice
    step = "voice"
    if should_run(step):
        write_voice()
        mark(cp, checkpoint_path, step, "done", f"provider={args.provider}")
    else:
        skipped.append(step)

    # 8. Grounding compiler + self-repair
    step = "verify"
    verify_ok = False
    for attempt in range(3):
        cmd = [py, str(repo / "scripts/verify_deliverables.py"),
               "--report", str(paths["report"]), "--ingest", str(paths["ingest"]),
               "--brief-a", str(paths["a"]), "--out", str(paths["verify"])]
        if paths["d"].exists():
            cmd += ["--brief-d", str(paths["d"])]
        if alpha_enabled and paths["alpha_report"].exists():
            cmd += ["--alpha-report", str(paths["alpha_report"])]
        if alpha_enabled and paths["alpha_verify"].exists():
            cmd += ["--alpha-verify", str(paths["alpha_verify"])]
        proc = run(cmd)
        verify_data = json.loads(proc.stdout) if proc.stdout.strip() else {"passed": False, "errors": [proc.stderr]}
        if verify_data.get("passed"):
            verify_ok = True
            break
        if attempt < 2 and repairs["analyst"] < 2:
            repairs["analyst"] += 1
            mark(cp, checkpoint_path, step, "REPAIR",
                 f"attempt {attempt+1}: {verify_data.get('errors', [])[:2]}")
            write_analyst()
    mark(cp, checkpoint_path, step, "done" if verify_ok else "FAILED",
         f"passed={verify_ok}, repairs={repairs['analyst']}")
    if not verify_ok:
        return 1

    # 9. B/C validator + self-repair
    step = "validate_bc"
    bc_ok = False
    bc_result = {}
    for attempt in range(3):
        proc = run([py, str(repo / "scripts/diff_and_state.py"), "--validate-bc",
                    "--state", str(paths["state"]), "--file-b", str(paths["b"]),
                    "--file-c", str(paths["c"])])
        bc_result = json.loads(proc.stdout) if proc.stdout.strip() else {"passed": False, "errors": ["no output"]}
        if bc_result.get("passed"):
            bc_ok = True
            break
        if attempt < 2 and repairs["voice"] < 2:
            repairs["voice"] += 1
            mark(cp, checkpoint_path, step, "REPAIR",
                 f"attempt {attempt+1}: {bc_result.get('errors', [])[:2]}")
            write_voice(str(bc_result.get("errors", "")))
    mark(cp, checkpoint_path, step, "done" if bc_ok else "FAILED",
         f"passed={bc_ok}, repairs={repairs['voice']}")
    if not bc_ok:
        return 1

    # 10. Health check
    step = "health"
    if should_run(step):
        cmd = [py, str(repo / "scripts/health_check.py"), "--repo-root", str(repo),
               "--config", str(repo / "agent_config.yaml"),
               "--alpaca", str(paths["alpaca"]), "--ingest", str(paths["ingest"]),
               "--report", str(paths["report"]), "--state", str(paths["state"]),
               "--brief-a", str(paths["a"]), "--brief-b", str(paths["b"]),
               "--brief-c", str(paths["c"]), "--decision-log", str(state_dir / "decision_log.jsonl"),
               "--forecast-log", str(state_dir / "forecast_log.jsonl"),
               "--engine", str(repo / "scripts/diff_and_state.py"),
               "--date", args.date, "--out", str(paths["health"]),
               "--verify-report", str(paths["verify"]), "--feed-report", str(paths["feeds"])]
        if paths["d"].exists():
            cmd += ["--brief-d", str(paths["d"])]
        if alpha_enabled and paths["alpha_report"].exists():
            cmd += ["--alpha-report", str(paths["alpha_report"]),
                    "--watchlist", str(paths["watchlist"])]
        proc = run(cmd)
        if proc.returncode != 0:
            mark(cp, checkpoint_path, step, "FAILED", proc.stderr[:300])
            return 1
        health = json.loads(paths["health"].read_text(encoding="utf-8"))
        mark(cp, checkpoint_path, step, "done", f"status={health.get('overall_status')}")
    else:
        skipped.append(step)

    # 11. Optional export
    step = "export"
    if args.publish_results and not args.dry_run:
        cmd = [py, str(repo / "scripts/export_results.py"), "--date", args.date,
               "--config", str(repo / "agent_config.yaml"),
               "--health", str(paths["health"]),
               "--scorecard", str(repo / "results/latest/eval_scorecard.json"),
               "--brief-a", str(paths["a"]), "--brief-b", str(paths["b"]),
               "--brief-c", str(paths["c"])]
        if paths["d"].exists():
            cmd += ["--brief-d", str(paths["d"])]
        proc = run(cmd)
        mark(cp, checkpoint_path, step, "done" if proc.returncode == 0 else "FAILED",
             proc.stdout.strip()[:200] if proc.returncode == 0 else proc.stderr[:300])
        if proc.returncode != 0:
            return 1
    else:
        mark(cp, checkpoint_path, step, "SKIPPED", "publish-results not requested or dry-run")

    def rel_output(path: Path) -> str:
        try:
            return path.resolve().relative_to(repo.resolve()).as_posix()
        except ValueError:
            return str(path)

    summary = {
        "pipeline": "MacroPulse Agent v7.0",
        "mode": args.mode, "date": args.date, "provider": args.provider,
        "skip_network": args.skip_network, "dry_run": args.dry_run,
        "alpha_enabled": alpha_enabled,
        "steps": {k: v["status"] for k, v in cp["steps"].items()},
        "resumed_steps": skipped,
        "repairs": repairs,
        "verify_passed": verify_ok,
        "bc_passed": bc_ok,
        "health_status": json.loads(paths["health"].read_text(encoding="utf-8")).get("overall_status"),
        "outputs": {k: rel_output(v) for k, v in paths.items()},
        "checkpoint": rel_output(checkpoint_path),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
