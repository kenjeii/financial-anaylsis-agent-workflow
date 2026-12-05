#!/usr/bin/env python3
"""v6.0 Empirical Alpha Archetype & SEC Fact-Match Verifier (stdlib only).

Proves why a candidate resembles verified historical alpha winners:
  "Alpha Archetype X exhibits characteristics A, B, C, D (verified on historical anchors);
   Target Y matches k/n characteristics with measured SEC EDGAR & Alpaca SIP numbers."
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.fetch_edgar import enrich_with_valuation, fetch_edgar_for_ticker  # noqa: E402


def _eval_rule(observed: Any, op: str, threshold: Any) -> bool | None:
    if observed is None:
        return None
    try:
        val = float(observed)
        thr = float(threshold)
    except (TypeError, ValueError):
        return None
    if op == ">=":
        return val >= thr
    if op == ">":
        return val > thr
    if op == "<=":
        return val <= thr
    if op == "<":
        return val < thr
    return None


def _lookup_metric(
    source: str,
    metric: str,
    screen_metrics: dict[str, Any],
    tactical_metrics: dict[str, Any],
    edgar_facts: dict[str, Any],
) -> Any:
    if source == "edgar":
        return edgar_facts.get(metric)
    if source == "tactical":
        return tactical_metrics.get(metric)
    return screen_metrics.get(metric)


def verify_candidate(
    cand: dict[str, Any],
    archetypes_cfg: dict[str, Any],
    edgar_facts: dict[str, Any],
) -> dict[str, Any]:
    screen_metrics = cand.get("metrics") or {}
    tactical_metrics = screen_metrics.get("tactical") or {}
    edgar_facts = enrich_with_valuation(edgar_facts, screen_metrics.get("close"))
    hint = str(cand.get("archetype_hint") or "").strip()

    best: dict[str, Any] | None = None
    for arch in archetypes_cfg.get("archetypes") or []:
        matched: list[dict[str, Any]] = []
        mismatched: list[dict[str, Any]] = []
        total_w = 0.0
        matched_w = 0.0

        for ch in arch.get("characteristics") or []:
            w = float(ch.get("weight", 1.0))
            total_w += w
            src = str(ch.get("source", "screen"))
            metric = str(ch.get("metric", ""))
            obs = _lookup_metric(src, metric, screen_metrics, tactical_metrics, edgar_facts)
            passed = _eval_rule(obs, str(ch.get("op", ">=")), ch.get("threshold"))
            proof_url = (
                (edgar_facts.get("primary_proof_urls") or [""])[0]
                if src == "edgar"
                else "Alpaca SIP 60D Bars"
            )
            entry = {
                "id": ch.get("id"),
                "label": ch.get("label"),
                "source": src,
                "metric": metric,
                "observed": obs,
                "op": ch.get("op"),
                "threshold": ch.get("threshold"),
                "proof_source": proof_url,
            }
            if passed is True:
                matched_w += w
                matched.append(entry)
            else:
                mismatched.append(entry)

        sim = round(matched_w / total_w, 3) if total_w > 0 else 0.0
        bonus = 0.02 if (hint and arch.get("archetype_id") == hint) else 0.0
        rank_key = sim + bonus
        candidate_eval = {
            "rank_key": rank_key,
            "archetype_id": arch.get("archetype_id"),
            "archetype_name": arch.get("name"),
            "thesis_summary": arch.get("thesis_summary"),
            "similarity_score": sim,
            "matched_count": len(matched),
            "total_characteristics": len(arch.get("characteristics") or []),
            "matched_characteristics": matched,
            "mismatched_characteristics": mismatched,
            "historical_anchors": arch.get("historical_anchors") or [],
        }
        if best is None or candidate_eval["rank_key"] > best["rank_key"]:
            best = candidate_eval

    anti_triggered: list[dict[str, Any]] = []
    extra_flags: list[str] = list(cand.get("flags") or [])

    # Zero-fabrication guard: if live SEC EDGAR data is unavailable, never issue STRONG/PARTIAL match
    data_src = str(edgar_facts.get("data_source") or "")
    if data_src.startswith("sec_edgar_unavailable"):
        anti_triggered.append({
            "id": "ANTI_NO_SEC_FILING",
            "label": "Live SEC EDGAR 10-Q facts unavailable (ETF or unmapped entity)",
            "observed": data_src,
            "threshold": "sec_edgar",
        })

    ra20_val = screen_metrics.get("resid_alpha_20d_pct")
    for anti in archetypes_cfg.get("anti_patterns") or []:
        src = str(anti.get("source", "screen"))
        metric = str(anti.get("metric", ""))
        obs = _lookup_metric(src, metric, screen_metrics, tactical_metrics, edgar_facts)
        hit = _eval_rule(obs, str(anti.get("op", "<")), anti.get("threshold"))
        if hit is True:
            # Turnaround waiver: if 60D residual alpha is deeply negative ONLY from an older drawdown,
            # while 20D residual alpha has already turned strongly positive (>= +3%), do NOT kill as a falling knife.
            if (
                anti.get("id") == "ANTI_NEGATIVE_RESID_ALPHA"
                and ra20_val is not None
                and float(ra20_val) >= 3.0
            ):
                if "RECOVERING_FROM_60D_DRAWDOWN" not in extra_flags:
                    extra_flags.append("RECOVERING_FROM_60D_DRAWDOWN")
                continue
            anti_triggered.append({
                "id": anti.get("id"),
                "label": anti.get("label"),
                "observed": obs,
                "threshold": anti.get("threshold"),
            })

    # Active 20D falling-knife guard: do NOT promote an active <= -15% 20D residual plunge to STRONG_MATCH
    active_knife = ra20_val is not None and float(ra20_val) <= -15.0
    if active_knife and "ACTIVE_FALLING_KNIFE_20D" not in extra_flags:
        extra_flags.append("ACTIVE_FALLING_KNIFE_20D")

    screen_status = str(cand.get("status") or "REJECT").upper()
    sim = best["similarity_score"] if best else 0.0
    if screen_status == "REJECT" or anti_triggered:
        det_verdict = "WEAK_OR_FAIL"
    elif sim >= 0.65 and screen_status == "PASS" and not active_knife:
        det_verdict = "STRONG_MATCH"
    elif sim >= 0.45:
        det_verdict = "PARTIAL_MATCH"
    else:
        det_verdict = "WEAK_OR_FAIL"

    all_proof_urls = list(dict.fromkeys(
        list(cand.get("clue_urls") or []) + list(edgar_facts.get("primary_proof_urls") or [])
    ))

    return {
        "hypothesis_id": cand.get("hypothesis_id"),
        "ticker": cand.get("ticker"),
        "screen_status": screen_status,
        "flags": extra_flags,
        "archetype_id": best["archetype_id"] if best else None,
        "archetype_name": best["archetype_name"] if best else None,
        "similarity_score": sim,
        "matched_count": best["matched_count"] if best else 0,
        "total_characteristics": best["total_characteristics"] if best else 0,
        "matched_characteristics": best["matched_characteristics"] if best else [],
        "mismatched_characteristics": best["mismatched_characteristics"] if best else [],
        "historical_anchors": best["historical_anchors"] if best else [],
        "anti_patterns_triggered": anti_triggered,
        "deterministic_verdict": det_verdict,
        "edgar_facts": {
            "data_source": edgar_facts.get("data_source"),
            "entity_name": edgar_facts.get("entity_name"),
            "latest_quarter_end": edgar_facts.get("latest_quarter_end"),
            "rev_yoy_pct": edgar_facts.get("rev_yoy_pct"),
            "rev_accel_pp": edgar_facts.get("rev_accel_pp"),
            "gross_margin_pct": edgar_facts.get("gross_margin_pct"),
            "gross_margin_delta_bps": edgar_facts.get("gross_margin_delta_bps"),
            "op_margin_pct": edgar_facts.get("op_margin_pct"),
            "op_margin_delta_bps": edgar_facts.get("op_margin_delta_bps"),
            "fcf_margin_pct": edgar_facts.get("fcf_margin_pct"),
            "rd_to_rev_pct": edgar_facts.get("rd_to_rev_pct"),
            "cash_to_debt": edgar_facts.get("cash_to_debt"),
            "market_cap_m": edgar_facts.get("market_cap_m"),
            "enterprise_value_m": edgar_facts.get("enterprise_value_m"),
            "ev_to_sales": edgar_facts.get("ev_to_sales"),
            "rule_of_40": edgar_facts.get("rule_of_40"),
            "growth_adj_multiple": edgar_facts.get("growth_adj_multiple"),
            "underestimated_score": edgar_facts.get("underestimated_score"),
            "recent_8k_count": edgar_facts.get("recent_8k_count"),
            "recent_form4_count": edgar_facts.get("recent_form4_count"),
            "primary_proof_urls": edgar_facts.get("primary_proof_urls") or [],
        },
        "residual_alpha": {
            "resid_alpha_20d_pct": screen_metrics.get("resid_alpha_20d_pct"),
            "resid_alpha_60d_ann_pct": screen_metrics.get("resid_alpha_60d_ann_pct"),
            "info_ratio_60d": screen_metrics.get("info_ratio_60d"),
            "beta_qqq_60d": screen_metrics.get("beta_qqq_60d"),
            "r2_vs_qqq_60d": screen_metrics.get("r2_vs_qqq_60d"),
        },
        "tactical": tactical_metrics,
        "primary_proof_urls": all_proof_urls,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify alpha candidates against empirical archetypes and SEC EDGAR facts")
    parser.add_argument("--screen-report", required=True)
    parser.add_argument("--archetypes", default="references/alpha_archetypes.json")
    parser.add_argument("--cache-dir", default="data/state/edgar_cache")
    parser.add_argument("--out", default="data/state/alpha_verify_report.json")
    parser.add_argument("--mock", action="store_true")
    parser.add_argument("--edgar-overrides", help="Optional JSON map {ticker: edgar_dict} for deterministic evals")
    args = parser.parse_args()

    screen = json.loads(Path(args.screen_report).read_text(encoding="utf-8"))
    archetypes_cfg = json.loads(Path(args.archetypes).read_text(encoding="utf-8"))
    overrides = (
        json.loads(Path(args.edgar_overrides).read_text(encoding="utf-8"))
        if args.edgar_overrides and Path(args.edgar_overrides).exists()
        else {}
    )
    cache_dir = Path(args.cache_dir)
    date_str = str(screen.get("date") or datetime.now(timezone.utc).strftime("%Y-%m-%d"))

    verified: list[dict[str, Any]] = []
    by_hyp: dict[str, dict[str, Any]] = {}
    for cand in screen.get("candidates") or []:
        sym = str(cand.get("ticker") or "").upper()
        live_px = (cand.get("metrics") or {}).get("close")
        edgar = overrides.get(sym) or fetch_edgar_for_ticker(
            sym, cache_dir, mock=args.mock, as_of=date_str, live_price=live_px,
        )
        res = verify_candidate(cand, archetypes_cfg, edgar)
        verified.append(res)
        by_hyp[str(cand.get("hypothesis_id"))] = res

    # Enrich screen report in-place so downstream watchlist & compiler see archetype attribution
    for cand in screen.get("candidates") or []:
        v = by_hyp.get(str(cand.get("hypothesis_id")))
        if v:
            cand["archetype_id"] = v["archetype_id"]
            cand["similarity_score"] = v["similarity_score"]
            cand["matched_ids"] = [m["id"] for m in v["matched_characteristics"]]
            cand["deterministic_verdict"] = v["deterministic_verdict"]
    Path(args.screen_report).write_text(json.dumps(screen, ensure_ascii=False, indent=2), encoding="utf-8")

    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "date": date_str,
        "mode": "mock" if args.mock else "sec_edgar",
        "candidates": verified,
        "summary": {
            "total": len(verified),
            "strong_match": sum(1 for c in verified if c["deterministic_verdict"] == "STRONG_MATCH"),
            "partial_match": sum(1 for c in verified if c["deterministic_verdict"] == "PARTIAL_MATCH"),
            "weak_or_fail": sum(1 for c in verified if c["deterministic_verdict"] == "WEAK_OR_FAIL"),
        },
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"written": str(out_path), "summary": report["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
