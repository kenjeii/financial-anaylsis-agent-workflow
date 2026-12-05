#!/usr/bin/env python3
"""v7.0 World Situation, AGI/Robotics & Frontier S-Curve Intelligence Engine (stdlib only).

Synthesizes primary research (arXiv AI/Robotics, HF breakthroughs, NBER, BIS, EIA),
calibrated prediction markets (Metaculus, Polymarket), physical FRED bottlenecks, and
cross-asset ETF confirmation into a deterministic World State Vector with Hype-vs-Reality
verification and investable alpha theme routing.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

DEFAULT_TRACKS_PATH = Path(__file__).resolve().parents[1] / "references" / "world_tracks.json"


def _compile_kw_pattern(kw: str) -> re.Pattern[str]:
    """Word-boundary matcher preventing substring collisions (e.g. 'fusion' in 'diffusion', 'aging' in 'managing')."""
    k = kw.strip().lower()
    if k.endswith("*"):
        return re.compile(r"\b" + re.escape(k[:-1]) + r"[a-z0-9_-]*", re.I)
    return re.compile(r"\b" + re.escape(k) + r"\b", re.I)


def _physical_confirmation(
    track_id: str,
    indicators: dict[str, Any],
    alpaca: dict[str, Any],
    canaries: dict[str, Any],
) -> tuple[bool, list[str]]:
    """Verify whether hard physical/market proxies confirm a structural track."""
    proofs: list[str] = []
    ratios = (alpaca or {}).get("ratios") or {}
    tickers = (alpaca or {}).get("tickers") or {}

    if track_id == "COMPUTE_ENERGY_SUBSTRATE":
        wpu = indicators.get("WPU1174") or {}
        if wpu.get("zscore_60d") is not None and float(wpu["zscore_60d"]) >= 0.5:
            proofs.append(f"WPU1174 electrical equipment PPI Z60={wpu['zscore_60d']}")
        grid_r5 = (tickers.get("GRID") or {}).get("ret_5d_pct")
        xlu_r5 = (tickers.get("XLU") or {}).get("ret_5d_pct")
        if grid_r5 is not None and float(grid_r5) > 0:
            proofs.append(f"GRID 5D {grid_r5:+.2f}%")
        if xlu_r5 is not None and float(xlu_r5) > 0:
            proofs.append(f"XLU 5D {xlu_r5:+.2f}%")
        cper = (ratios.get("CPER_GLD") or {}).get("chg_5d_pct")
        if cper is not None and float(cper) > 0.5:
            proofs.append(f"CPER/GLD 5D {cper:+.2f}%")

    elif track_id == "AGI_REASONING_AGENTS":
        smh_igv = (ratios.get("SMH_IGV") or {}).get("chg_5d_pct")
        tsm_r20 = (tickers.get("TSM") or {}).get("ret_20d_pct")
        if smh_igv is not None and abs(float(smh_igv)) >= 1.5:
            leader = "Semis/Hardware" if float(smh_igv) > 0 else "Software/Agents"
            proofs.append(f"SMH/IGV 5D {smh_igv:+.2f}% ({leader} rotating ahead)")
        if tsm_r20 is not None and float(tsm_r20) > 2.0:
            proofs.append(f"TSM 20D {tsm_r20:+.2f}%")

    elif track_id == "ROBOTICS_EMBODIED_AI":
        # Check physical industrial/copper/semis proxies even before pure-play robotics ETFs
        cper = (ratios.get("CPER_GLD") or {}).get("chg_5d_pct")
        if cper is not None and float(cper) > 0.5:
            proofs.append(f"Industrial Copper/Gold 5D {cper:+.2f}%")
        tsm_r5 = (tickers.get("TSM") or {}).get("ret_5d_pct")
        if tsm_r5 is not None and float(tsm_r5) > 1.0:
            proofs.append(f"Edge/AI foundry proxy TSM 5D {tsm_r5:+.2f}%")

    elif track_id == "GEOPOLITICS_TECH_BIFURCATION":
        cibr_igv = (ratios.get("CIBR_IGV") or {}).get("chg_5d_pct")
        gld_r20 = (tickers.get("GLD") or {}).get("ret_20d_pct")
        if cibr_igv is not None and float(cibr_igv) > 0.5:
            proofs.append(f"CIBR/IGV 5D {cibr_igv:+.2f}% (cyber mandate bid)")
        if gld_r20 is not None and float(gld_r20) > 2.0:
            proofs.append(f"GLD sovereign hedge 20D {gld_r20:+.2f}%")

    elif track_id == "MACRO_PRODUCTIVITY_LABOR":
        hy = (indicators.get("HY_CREDIT_SPREAD") or {}).get("latest_value_pct")
        curve = (indicators.get("T10Y2Y") or {}).get("latest_value")
        if hy is not None:
            proofs.append(f"HY spread {hy:.2f}% ({'benign' if hy < 3.8 else 'stressed'})")
        if curve is not None:
            proofs.append(f"2s10s curve {curve:+.2f}%")

    elif track_id == "DEMOGRAPHICS_DIGITAL_SOCIETY":
        sc7 = (canaries or {}).get("stablecoin_7d_chg_bn")
        if sc7 is not None:
            proofs.append(f"Stablecoin 7D supply {sc7:+.2f}B")

    return (len(proofs) > 0), proofs


def evaluate_world_situation(
    new_signals: list[dict[str, Any]],
    horizon_signals: list[dict[str, Any]],
    prob_shifts: list[dict[str, Any]],
    indicators: dict[str, Any],
    alpaca: dict[str, Any],
    canaries: dict[str, Any] | None = None,
    tracks_path: Path | None = None,
) -> dict[str, Any]:
    """Build deterministic World Situation State Vector across AGI, Robotics, Energy, Geopolitics & Society."""
    cfg_path = tracks_path or DEFAULT_TRACKS_PATH
    cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {"tracks": [], "cross_track_chains": []}

    # Only use hygiene-verified Tier 1 / Tier 2 signals (never blocked secondary noise)
    verified_signals = [
        s for s in (list(new_signals or []) + list(horizon_signals or []))
        if s.get("source_tier") in ("TIER_1_PRIMARY", "TIER_2_WIRE_RESEARCH", None)
        and s.get("source_tier") != "TIER_3_SECONDARY_BLOCKED"
    ]

    track_states: list[dict[str, Any]] = []
    active_track_ids: set[str] = set()
    theme_votes: dict[str, float] = {}

    for tr in cfg.get("tracks") or []:
        tid = str(tr.get("track_id"))
        kws = [str(k).lower() for k in (tr.get("keywords") or [])]
        kw_patterns = [(kw, _compile_kw_pattern(kw)) for kw in kws]

        matched_sigs: list[dict[str, Any]] = []
        seen_urls: set[str] = set()
        for s in verified_signals:
            # Match on semantic content (title/summary/mechanism), NOT generic source name
            blob = f"{s.get('title', '')} {s.get('summary', '')} {s.get('mechanism', '')}"
            hits = [kw for kw, pat in kw_patterns if pat.search(blob)]
            if hits:
                url = str(s.get("url") or "")
                if url and url in seen_urls:
                    continue
                if url:
                    seen_urls.add(url)
                matched_sigs.append({
                    "title": s.get("title", ""),
                    "source": s.get("source", ""),
                    "url": url,
                    "score": s.get("score"),
                    "matched_keywords": hits[:4],
                })

        matched_probs: list[dict[str, Any]] = []
        max_prob_shift = 0.0
        for p in prob_shifts or []:
            p_blob = f"{p.get('title', '')} {p.get('pillar', '')}"
            if any(pat.search(p_blob) for _, pat in kw_patterns):
                prob_v = p.get("prob_pct")
                d_v = p.get("delta_pp")
                # Skip resolved/zombie near-zero markets (<1%) that have no active probability shift
                if prob_v is not None and float(prob_v) < 1.0 and d_v is None:
                    continue
                matched_probs.append({
                    "id": p.get("id"),
                    "title": p.get("title"),
                    "prob_pct": prob_v,
                    "delta_pp": d_v,
                    "url": p.get("url"),
                })
                if d_v is not None:
                    max_prob_shift = max(max_prob_shift, abs(float(d_v)))

        # Sort prediction markets so major shifts (>=5pp) and dominant consensus probabilities surface FIRST
        matched_probs.sort(
            key=lambda x: (
                1 if (x.get("delta_pp") is not None and abs(float(x["delta_pp"])) >= 5.0) else 0,
                abs(float(x.get("delta_pp") or 0.0)),
                float(x.get("prob_pct") or 0.0),
            ),
            reverse=True,
        )

        phys_ok, phys_proofs = _physical_confirmation(tid, indicators, alpaca, canaries or {})
        ev_count = len(matched_sigs) + len(matched_probs)

        if ev_count >= 2 and phys_ok:
            reality_check = "REALITY_CONFIRMED"
        elif ev_count >= 2 and not phys_ok:
            reality_check = "EARLY_SIGNAL_UNPRICED" if max_prob_shift >= 5.0 or any((s.get("score") or 0) >= 8 for s in matched_sigs) else "NARRATIVE_AHEAD_OF_PHYSICS"
        elif ev_count == 1 and phys_ok:
            reality_check = "REALITY_CONFIRMED"
        elif phys_ok:
            reality_check = "PHYSICS_ACTIVE_LOW_NEWS"
        else:
            reality_check = "QUIET_BASELINE"

        # Activity score ranks which world forces are moving *now*
        momentum_score = round(
            len(matched_sigs) * 1.5
            + len(matched_probs) * 1.2
            + (1.8 if phys_ok else 0.0)
            + (2.0 if max_prob_shift >= 10.0 else 0.0),
            2,
        )
        if momentum_score >= 2.5:
            active_track_ids.add(tid)
            for th in tr.get("alpha_themes") or []:
                theme_votes[th] = round(theme_votes.get(th, 0.0) + momentum_score, 2)

        track_states.append({
            "track_id": tid,
            "label": tr.get("label"),
            "pillar": tr.get("pillar"),
            "scurve_stage": tr.get("baseline_stage"),
            "reality_check": reality_check,
            "momentum_score": momentum_score,
            "primary_evidence_count": len(matched_sigs),
            "prediction_market_count": len(matched_probs),
            "max_prob_shift_pp": round(max_prob_shift, 1),
            "physical_confirmations": phys_proofs,
            "top_evidence": matched_sigs[:3],
            "top_probabilities": matched_probs[:3],
            "alpha_themes": tr.get("alpha_themes") or [],
            "second_order_implication": tr.get("second_order_implication"),
        })

    track_states.sort(key=lambda x: x["momentum_score"], reverse=True)

    active_chains = []
    for ch in cfg.get("cross_track_chains") or []:
        involved = set(ch.get("from_tracks") or []) | set(ch.get("to_tracks") or [])
        overlap = sorted(involved & active_track_ids)
        if overlap:
            active_chains.append({
                "id": ch.get("id"),
                "active_nodes": overlap,
                "narrative": ch.get("narrative"),
            })

    top_tracks = [t for t in track_states[:3] if t["momentum_score"] > 0]
    if top_tracks:
        spine = " | ".join(
            f"{t['track_id']} [{t['scurve_stage']} / {t['reality_check']}]"
            for t in top_tracks
        )
    else:
        spine = "No frontier structural track exceeded baseline threshold today."

    recommended_themes = [
        {"theme": th, "world_score": sc}
        for th, sc in sorted(theme_votes.items(), key=lambda kv: kv[1], reverse=True)
    ]

    return {
        "world_spine": spine,
        "active_track_ids": sorted(active_track_ids),
        "tracks": track_states,
        "active_cross_track_chains": active_chains,
        "recommended_alpha_themes": recommended_themes,
    }
