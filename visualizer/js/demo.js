/**
 * js/demo.js — Lightweight In-Browser Synthetic strategy-trace/v1 Demos
 * Guarantees Tidepool works out of the box via file:// even when market-data
 * traces in traces/*.trace.js are gitignored.
 */
(function (global) {
  "use strict";

  function makeDates(n) {
    const out = [];
    const base = new Date("2026-06-01T00:00:00Z");
    for (let i = 0; i < n; i++) {
      const d = new Date(base.getTime() + i * 86400000);
      out.push(d.toISOString().slice(0, 10));
    }
    return out;
  }

  function buildDemoIntel() {
    return {
      engine: "MacroPulse v7.0 (Synthetic Demo)",
      macro: {
        as_of: "2026-12-01",
        regime: "NEUTRAL_TRANSITION",
        confidence: "MEDIUM",
        axis_scores: { growth: 0.4, liquidity: -0.6, duration: -0.8 },
        vetoes: [
          { code: "VETO_DGS10_CEILING", scope: "QQQ / NVDA", reason: "10Y Yield above 5.05% ceiling — pause aggressive duration chasing" },
          { code: "VETO_REPO_STRESS", scope: "LIQUIDITY", reason: "SOFR-IORB spread >= 10bps — monitor funding stress" },
        ],
        trigger_distances: [
          { rule: "10Y Yield Redline", holdings: "QQQ / NVDA", current: "5.06%", threshold: "> 5.05%", distance_status: "TRIGGERED" },
          { rule: "2s10s Curve Floor", holdings: "QQQ / NVDA", current: "0.42%", threshold: "< 0.20%", distance_status: "+22.0 bps buffer" },
          { rule: "HY Credit Spread Ceiling", holdings: "SOFI / Risk", current: "3.18%", threshold: "> 4.00%", distance_status: "+82.0 bps buffer" },
        ],
        tail_risk: { daily_var_95_pct: -2.85, daily_cvar_95_pct: -4.72, effective_beta_qqq_60d: 0.96, worst_day_60d_pct: -5.94 },
      },
      holdings: [
        {
          symbol: "NVDA", close: 151.72, trend_stage: "DISTRIBUTION_CHOP", pct_from_vwap_20d: -1.8,
          support_20d: 142.5, resistance_20d: 164.0, attribution_available: true, r2_explained: 0.71,
          ret_5d_pct: -2.05, dominant_driver_5d: "idiosyncratic",
          decomp_5d: { market_spy: 1.4, rates_tlt: -0.4, usd_uup: 0.2, sector_etf: 5.2, idiosyncratic: -8.45 },
          ret_20d_pct: 4.1, dominant_driver_20d: "sector_etf",
          decomp_20d: { market_spy: 2.1, rates_tlt: -0.6, usd_uup: 0.1, sector_etf: 4.8, idiosyncratic: -2.3 },
          rvol_20d: 1.12, block_size_ratio: 1.05, clv_5d_avg: 0.44, vcp_coil_score: 0.52,
          atm_iv_pct: 48.2, iv_minus_rv21_pts: 4.1, put_call_iv_skew_pts: 2.8, call_put_activity_ratio: 1.32,
          foresee_bias: "NEUTRAL", notices: [],
        },
        {
          symbol: "CIBR", close: 102.22, trend_stage: "MARKUP_COIL", pct_from_vwap_20d: 2.1,
          support_20d: 96.4, resistance_20d: 104.5, attribution_available: true, r2_explained: 0.62,
          ret_5d_pct: 3.15, dominant_driver_5d: "idiosyncratic",
          decomp_5d: { market_spy: 0.9, rates_tlt: -0.2, usd_uup: 0.05, sector_etf: 0.4, idiosyncratic: 2.0 },
          ret_20d_pct: 7.4, dominant_driver_20d: "idiosyncratic",
          decomp_20d: { market_spy: 1.6, rates_tlt: -0.3, usd_uup: 0.1, sector_etf: 0.9, idiosyncratic: 5.1 },
          rvol_20d: 1.25, block_size_ratio: 1.18, clv_5d_avg: 0.66, vcp_coil_score: 0.78,
          atm_iv_pct: 38.8, iv_minus_rv21_pts: 2.4, put_call_iv_skew_pts: 1.1, call_put_activity_ratio: 1.41,
          foresee_bias: "BULLISH_ACCUMULATION",
          notices: [{ code: "BREAKOUT_COIL_WITH_ACCUMULATION", severity: "HIGH", detail: "Tight VCP coil + elevated closing location & call activity" }],
        },
        {
          symbol: "QQQ", close: 628.4, trend_stage: "UPTREND_HOLD", pct_from_vwap_20d: 0.9,
          support_20d: 608.0, resistance_20d: 636.0, attribution_available: true, r2_explained: 0.94,
          ret_5d_pct: 1.42, dominant_driver_5d: "market_spy",
          decomp_5d: { market_spy: 1.3, rates_tlt: -0.18, usd_uup: 0.06, sector_etf: 0.12, idiosyncratic: 0.12 },
          ret_20d_pct: 3.85, dominant_driver_20d: "market_spy",
          decomp_20d: { market_spy: 3.4, rates_tlt: -0.3, usd_uup: 0.05, sector_etf: 0.35, idiosyncratic: 0.35 },
          rvol_20d: 0.94, block_size_ratio: 0.98, clv_5d_avg: 0.58, vcp_coil_score: 0.61,
          atm_iv_pct: 21.4, iv_minus_rv21_pts: 1.6, put_call_iv_skew_pts: 3.9, call_put_activity_ratio: 0.96,
          foresee_bias: "NEUTRAL", notices: [],
        },
        {
          symbol: "GLD", close: 335.41, trend_stage: "ACCUMULATION_BASE", pct_from_vwap_20d: 1.4,
          support_20d: 324.0, resistance_20d: 340.5, attribution_available: true, r2_explained: 0.44,
          ret_5d_pct: 1.85, dominant_driver_5d: "idiosyncratic",
          decomp_5d: { market_spy: 0.1, rates_tlt: 0.3, usd_uup: -0.25, sector_etf: 0.0, idiosyncratic: 1.7 },
          ret_20d_pct: 4.6, dominant_driver_20d: "idiosyncratic",
          decomp_20d: { market_spy: 0.2, rates_tlt: 0.6, usd_uup: -0.4, sector_etf: 0.0, idiosyncratic: 4.2 },
          rvol_20d: 1.08, block_size_ratio: 1.12, clv_5d_avg: 0.63, vcp_coil_score: 0.70,
          atm_iv_pct: 17.6, iv_minus_rv21_pts: 1.2, put_call_iv_skew_pts: -0.8, call_put_activity_ratio: 1.55,
          foresee_bias: "SANCTUARY_BID", notices: [],
        },
        {
          symbol: "SOFI", close: 13.78, trend_stage: "MARKUP", pct_from_vwap_20d: 4.2,
          support_20d: 12.1, resistance_20d: 14.3, attribution_available: true, r2_explained: 0.48,
          ret_5d_pct: 6.99, dominant_driver_5d: "idiosyncratic",
          decomp_5d: { market_spy: 1.4, rates_tlt: 0.3, usd_uup: -0.04, sector_etf: 1.2, idiosyncratic: 4.13 },
          ret_20d_pct: 12.4, dominant_driver_20d: "idiosyncratic",
          decomp_20d: { market_spy: 2.5, rates_tlt: 0.4, usd_uup: -0.1, sector_etf: 2.8, idiosyncratic: 6.8 },
          rvol_20d: 1.44, block_size_ratio: 1.21, clv_5d_avg: 0.72, vcp_coil_score: 0.45,
          atm_iv_pct: 58.4, iv_minus_rv21_pts: 3.2, put_call_iv_skew_pts: -1.4, call_put_activity_ratio: 1.88,
          foresee_bias: "BULLISH_MOMENTUM", notices: [],
        },
        {
          symbol: "BTC", close: 59330, trend_stage: "MARKDOWN", pct_from_vwap_20d: -4.6,
          support_20d: 56500, resistance_20d: 64200, attribution_available: true, r2_explained: 0.36,
          ret_5d_pct: -3.4, dominant_driver_5d: "idiosyncratic",
          decomp_5d: { market_spy: 0.8, rates_tlt: -0.5, usd_uup: -0.3, sector_etf: 0.0, idiosyncratic: -3.4 },
          ret_20d_pct: -7.1, dominant_driver_20d: "idiosyncratic",
          decomp_20d: { market_spy: 1.5, rates_tlt: -0.9, usd_uup: -0.5, sector_etf: 0.0, idiosyncratic: -7.2 },
          rvol_20d: 1.18, block_size_ratio: 1.0, clv_5d_avg: 0.31, vcp_coil_score: 0.33,
          atm_iv_pct: null, iv_minus_rv21_pts: null, put_call_iv_skew_pts: null, call_put_activity_ratio: null,
          foresee_bias: "DEFENSIVE_WAIT", notices: [],
        },
      ],
      world: {
        world_spine: "AGI_REASONING_AGENTS [ACCELERATING / REALITY_CONFIRMED] | COMPUTE_ENERGY_SUBSTRATE [BOTTLENECK_RAMP / REALITY_CONFIRMED] | ROBOTICS_EMBODIED_AI [EARLY_COMMERCIAL / EARLY_SIGNAL_UNPRICED]",
        recommended_alpha_themes: [
          { theme: "ai_compute_optics", world_score: 14.2 },
          { theme: "grid_power_nuclear", world_score: 12.6 },
          { theme: "robotics_embodied_ai", world_score: 10.4 },
          { theme: "cybersecurity_zero_trust", world_score: 8.9 },
        ],
        active_cross_track_chains: [
          { id: "agi_to_power_bottleneck", active_nodes: ["AGI_REASONING_AGENTS", "COMPUTE_ENERGY_SUBSTRATE"], narrative: "Reasoning-model inference scaling pulls forward optical interconnects, liquid cooling, and baseload grid capacity." },
        ],
        tracks: [
          {
            track_id: "AGI_REASONING_AGENTS", label: "AGI & Autonomous Reasoning Agents", pillar: "Intelligence",
            scurve_stage: "ACCELERATING_INFLECTION", reality_check: "REALITY_CONFIRMED", momentum_score: 9.4,
            max_prob_shift_pp: 8.5, physical_confirmations: ["Open-weight reasoning models accelerating enterprise tool-use deployments"],
            top_evidence: [{ title: "Synthetic demo: Enterprise multi-step coding & verification agents cross adoption threshold", source: "arXiv / HF", url: "https://arxiv.org/" }],
            top_probabilities: [{ question: "Autonomous software agents pass benchmark tier", probability_pct: 74, delta_pp: 6.2, source: "Polymarket" }],
            alpha_themes: ["ai_compute_optics", "cybersecurity_zero_trust"], second_order_implication: "Raises inference token volume & zero-trust identity spend.",
          },
          {
            track_id: "COMPUTE_ENERGY_SUBSTRATE", label: "Compute, Optics & Grid Power Substrate", pillar: "Energy & Silicon",
            scurve_stage: "PHYSICAL_BOTTLENECK", reality_check: "REALITY_CONFIRMED", momentum_score: 8.7,
            max_prob_shift_pp: 5.0, physical_confirmations: ["Hyperscale transformer & cooling backlogs extending 18-24 months"],
            top_evidence: [{ title: "Synthetic demo: Regional grid load forecasts revised higher on AI datacenter clusters", source: "EIA", url: "https://www.eia.gov/" }],
            top_probabilities: [],
            alpha_themes: ["grid_power_nuclear", "ai_compute_optics"], second_order_implication: "Shifts pricing power from bare GPUs to power switchgear, cooling, and 800G/1.6T optics.",
          },
          {
            track_id: "ROBOTICS_EMBODIED_AI", label: "Embodied AI & Industrial Robotics", pillar: "Physical World",
            scurve_stage: "EARLY_COMMERCIAL", reality_check: "EARLY_SIGNAL_UNPRICED", momentum_score: 6.8,
            max_prob_shift_pp: 4.1, physical_confirmations: ["Warehouse automation & surgical robotics utilization expanding"],
            top_evidence: [{ title: "Synthetic demo: Vision-language-action policies reduce manipulation error rates", source: "arXiv RO", url: "https://arxiv.org/" }],
            top_probabilities: [],
            alpha_themes: ["robotics_embodied_ai"], second_order_implication: "Favors high-R&D surgical & logistics platforms with recurring consumables.",
          },
        ],
      },
      alpha: {
        scanned_count: 119,
        strong_count: 4,
        partial_count: 2,
        trap_count: 2,
        candidates: [
          {
            ticker: "SDGR", pool: "FRONTIER", theme: "ai_drug_discovery", verdict: "STRONG_MATCH",
            archetype_id: "FRONTIER_FUTURE_GROWTH_OPTIONALITY", similarity_score: 0.96, matched_count: 5, total_characteristics: 5,
            matched_characteristics: [{ id: "rev_accel", observed: "+11.2pp" }, { id: "gm_expand", observed: "+771bps" }, { id: "rd_intensity", observed: "68.4%" }],
            anti_patterns: [], flags: [], price: 24.8, latest_quarter_end: "2026-09-30", data_source: "demo",
            ev_to_sales: 8.08, growth_adj_multiple: 0.43, rule_of_40: 39.1, rev_yoy_pct: 18.7, rev_accel_pp: 11.2,
            gross_margin_delta_bps: 771, op_margin_delta_bps: 420, rd_to_rev_pct: 68.4, fcf_margin_pct: 20.4, cash_to_debt: 6.8,
            resid_alpha_20d_pct: 14.6, resid_alpha_60d_ann_pct: 48.2, beta_qqq_60d: 0.88, r2_vs_qqq_60d: 0.257,
            drawdown_60d_pct: -6.2, rvol_20d: 1.34, vcp_coil_score: 0.72, foresee_bias: "BULLISH_ACCUMULATION", tactical_notices: [], sec_url: "https://www.sec.gov/",
          },
          {
            ticker: "IOT", pool: "ALPHA_LEADER", theme: "industrial_iot", verdict: "STRONG_MATCH",
            archetype_id: "CONTRARIAN_FUNDAMENTAL_TURNAROUND", similarity_score: 0.94, matched_count: 5, total_characteristics: 5,
            matched_characteristics: [{ id: "rev_yoy", observed: "+29.9%" }, { id: "om_inflection", observed: "+776bps" }, { id: "low_r2", observed: "0.088" }],
            anti_patterns: [], flags: [], price: 46.2, latest_quarter_end: "2026-10-31", data_source: "demo",
            ev_to_sales: 13.4, growth_adj_multiple: 0.45, rule_of_40: 44.2, rev_yoy_pct: 29.9, rev_accel_pp: 2.1,
            gross_margin_delta_bps: 240, op_margin_delta_bps: 776, rd_to_rev_pct: 21.5, fcf_margin_pct: 14.3, cash_to_debt: 9.4,
            resid_alpha_20d_pct: 18.2, resid_alpha_60d_ann_pct: 61.5, beta_qqq_60d: 0.74, r2_vs_qqq_60d: 0.088,
            drawdown_60d_pct: -4.1, rvol_20d: 1.28, vcp_coil_score: 0.69, foresee_bias: "BULLISH_ACCUMULATION", tactical_notices: [], sec_url: "https://www.sec.gov/",
          },
          {
            ticker: "ACLS", pool: "UNDERESTIMATED", theme: "semicap_equipment", verdict: "STRONG_MATCH",
            archetype_id: "UNDERESTIMATED_GROWTH_DISCONNECT", similarity_score: 0.88, matched_count: 4, total_characteristics: 5,
            matched_characteristics: [{ id: "low_ev_s", observed: "3.57x" }, { id: "growth_adj_mult", observed: "0.316" }, { id: "vcp_coil", observed: "0.76" }],
            anti_patterns: [], flags: [], price: 112.5, latest_quarter_end: "2026-09-30", data_source: "demo",
            ev_to_sales: 3.57, growth_adj_multiple: 0.316, rule_of_40: 36.4, rev_yoy_pct: 16.5, rev_accel_pp: 5.4,
            gross_margin_delta_bps: 185, op_margin_delta_bps: 260, rd_to_rev_pct: 11.8, fcf_margin_pct: 19.9, cash_to_debt: 4.5,
            resid_alpha_20d_pct: 22.36, resid_alpha_60d_ann_pct: 52.8, beta_qqq_60d: 1.12, r2_vs_qqq_60d: 0.21,
            drawdown_60d_pct: -11.4, rvol_20d: 1.41, vcp_coil_score: 0.76, foresee_bias: "BULLISH_ACCUMULATION", tactical_notices: ["BREAKOUT_COIL"], sec_url: "https://www.sec.gov/",
          },
          {
            ticker: "ANET", pool: "ALPHA_LEADER", theme: "ai_networking", verdict: "PARTIAL_MATCH",
            archetype_id: "UNDERESTIMATED_GROWTH_DISCONNECT", similarity_score: 0.74, matched_count: 4, total_characteristics: 5,
            matched_characteristics: [{ id: "rule_of_40", observed: "85.1" }],
            anti_patterns: [], flags: ["DISGUISED_QQQ_BETA"], price: 108.4, latest_quarter_end: "2026-09-30", data_source: "demo",
            ev_to_sales: 14.2, growth_adj_multiple: 0.58, rule_of_40: 85.1, rev_yoy_pct: 24.5, rev_accel_pp: 1.8,
            gross_margin_delta_bps: 90, op_margin_delta_bps: 180, rd_to_rev_pct: 14.0, fcf_margin_pct: 42.1, cash_to_debt: 18.0,
            resid_alpha_20d_pct: 6.4, resid_alpha_60d_ann_pct: 24.0, beta_qqq_60d: 1.52, r2_vs_qqq_60d: 0.64,
            drawdown_60d_pct: -3.2, rvol_20d: 1.05, vcp_coil_score: 0.54, foresee_bias: "NEUTRAL", tactical_notices: [], sec_url: "https://www.sec.gov/",
          },
          {
            ticker: "SYM", pool: "FRONTIER", theme: "robotics_embodied_ai", verdict: "WEAK_OR_FAIL",
            archetype_id: "FRONTIER_FUTURE_GROWTH_OPTIONALITY", similarity_score: 0.42, matched_count: 2, total_characteristics: 5,
            matched_characteristics: [{ id: "rev_yoy", observed: "+31.0%" }],
            anti_patterns: ["ANTI_SHARE_DILUTION"], flags: ["SHARE_DILUTION_ALERT"], price: 31.2, latest_quarter_end: "2026-09-30", data_source: "demo",
            ev_to_sales: 6.1, growth_adj_multiple: 0.24, rule_of_40: 21.0, rev_yoy_pct: 31.0, rev_accel_pp: -4.2,
            gross_margin_delta_bps: -120, op_margin_delta_bps: -90, rd_to_rev_pct: 14.5, fcf_margin_pct: -3.5, cash_to_debt: 1.8,
            resid_alpha_20d_pct: -4.8, resid_alpha_60d_ann_pct: -12.4, beta_qqq_60d: 1.45, r2_vs_qqq_60d: 0.34,
            drawdown_60d_pct: -24.5, rvol_20d: 1.22, vcp_coil_score: 0.74, foresee_bias: "COIL_CAUTION", tactical_notices: ["VCP_COIL"], sec_url: "https://www.sec.gov/",
          },
        ],
      },
    };
  }

  function buildTriChamberDemo() {
    const n = 120;
    const dates = makeDates(n);
    const defs = [
      ["NVDA", "Growth", 145], ["QQQ", "Growth", 620], ["CIBR", "Growth", 92],
      ["GLD", "Sanctuary", 315], ["SGOV", "Sanctuary", 100],
      ["SOFI", "Macro", 14], ["BTC", "Macro", 64000],
    ];
    const prices = {};
    defs.forEach(([sym, , p0], idx) => {
      const arr = [p0];
      for (let i = 1; i < n; i++) {
        const crisis = i >= 48 && i <= 70;
        const drift = sym === "SGOV" ? 0.00015 : crisis ? (sym === "GLD" ? 0.0018 : -0.0035) : 0.0016;
        const wave = sym === "SGOV" ? 0.0001 : 0.011 * Math.sin(i / (3.8 + idx * 0.5) + idx);
        arr.push(+(arr[i - 1] * (1 + drift + wave)).toFixed(4));
      }
      prices[sym] = arr;
    });

    const wRisk = { NVDA: 0.22, QQQ: 0.28, CIBR: 0.12, GLD: 0.10, SGOV: 0.06, SOFI: 0.07, BTC: 0.15 };
    const wDef = { NVDA: 0.09, QQQ: 0.18, CIBR: 0.13, GLD: 0.20, SGOV: 0.28, SOFI: 0.04, BTC: 0.08 };
    const weights = {};
    defs.forEach(([s]) => { weights[s] = [wRisk[s]]; });
    const equity = [100000];
    const qqqEq = [100000];
    const trades = [];

    for (let i = 1; i < n; i++) {
      let r = 0;
      defs.forEach(([s]) => { r += weights[s][i - 1] * (prices[s][i] / prices[s][i - 1] - 1); });
      equity.push(+(equity[i - 1] * (1 + r)).toFixed(2));
      qqqEq.push(+(100000 * (prices.QQQ[i] / prices.QQQ[0])).toFixed(2));
      const tgt = i >= 48 && i <= 70 ? wDef : wRisk;
      const changed = i === 48 || i === 71 || i % 15 === 0;
      defs.forEach(([s]) => {
        const prev = weights[s][i - 1];
        const next = changed ? tgt[s] : prev;
        if (changed && Math.abs(next - prev) >= 0.02) {
          trades.push({
            i, symbol: s, side: next > prev ? "BUY" : "SELL",
            notional: +(Math.abs(next - prev) * equity[i]).toFixed(2),
            price: prices[s][i],
            reason: i === 48 ? "Rate Veto Defense" : i === 71 ? "Veto Cleared Re-Risk" : "Periodic Rebalance",
          });
        }
        weights[s].push(next);
      });
    }

    return {
      schema: "strategy-trace/v1",
      meta: {
        id: "demo_watch_dial",
        title: "Synthetic Demo — Tri-Chamber Macro Book (7 Assets)",
        subtitle: "Growth · Sanctuary · Macro watch-dial geometry",
        arenaLayout: "auto",
        source: "in-browser-demo",
      },
      dates,
      strategies: [
        { id: "macro_demo", label: "Macro Veto Book", primary: true, benchmark: false, equity },
        { id: "qqq_demo", label: "QQQ Benchmark", primary: false, benchmark: true, equity: qqqEq },
      ],
      assets: defs.map(([symbol, group]) => ({ symbol, group, label: symbol, prices: prices[symbol] })),
      weights,
      trades,
      regimes: [
        { id: "exp", label: "Expansion", mood: "expansion", spans: [[0, 47], [71, n - 1]] },
        { id: "cri", label: "Rate & Liquidity Stress", mood: "crisis", spans: [[48, 70]] },
      ],
      windows: [{ label: "Out-of-Sample", start: 84, end: n - 1, kind: "oos" }],
      events: [
        { i: 48, title: "Veto Gate Triggered", detail: "Rotate Growth/Macro into Sanctuary", kind: "regime" },
        { i: 71, title: "Liquidity Restored", detail: "Re-deploy into Growth leaders", kind: "signal" },
      ],
      intel: buildDemoIntel(),
    };
  }

  function buildTwinDemo() {
    const n = 90;
    const dates = makeDates(n);
    const qqq = [500];
    const sgov = [100];
    for (let i = 1; i < n; i++) {
      qqq.push(+(qqq[i - 1] * (1 + 0.001 + 0.015 * Math.sin(i / 6))).toFixed(2));
      sgov.push(+(sgov[i - 1] * 1.00016).toFixed(4));
    }
    const wq = [0.7];
    const ws = [0.3];
    const eq = [100000];
    const bh = [100000];
    const trades = [];
    for (let i = 1; i < n; i++) {
      eq.push(+(eq[i - 1] * (1 + wq[i - 1] * (qqq[i] / qqq[i - 1] - 1) + ws[i - 1] * (sgov[i] / sgov[i - 1] - 1))).toFixed(2));
      bh.push(+(100000 * (qqq[i] / qqq[0])).toFixed(2));
      const target = Math.sin(i / 6) >= -0.15 ? 0.85 : 0.25;
      if (Math.abs(target - wq[i - 1]) > 0.2) {
        trades.push({ i, symbol: "QQQ", side: target > wq[i - 1] ? "BUY" : "SELL", notional: +(0.6 * eq[i]).toFixed(2), price: qqq[i], reason: "Trend Flip" });
        trades.push({ i, symbol: "SGOV", side: target > wq[i - 1] ? "SELL" : "BUY", notional: +(0.6 * eq[i]).toFixed(2), price: sgov[i], reason: "Cash Counter-Leg" });
      }
      wq.push(target);
      ws.push(+(1 - target).toFixed(4));
    }
    return {
      schema: "strategy-trace/v1",
      meta: { id: "demo_twin", title: "Synthetic Demo — Twin-Chamber 2-Asset Trend", subtitle: "Balanced twin regular polygons", arenaLayout: "auto", source: "in-browser-demo" },
      dates,
      strategies: [
        { id: "twin", label: "Twin Trend", primary: true, benchmark: false, equity: eq },
        { id: "qqq", label: "QQQ B&H", primary: false, benchmark: true, equity: bh },
      ],
      assets: [
        { symbol: "QQQ", group: "Growth", label: "QQQ", prices: qqq },
        { symbol: "SGOV", group: "Sanctuary", label: "SGOV", prices: sgov },
      ],
      weights: { QQQ: wq, SGOV: ws },
      trades,
      regimes: [{ id: "calm", label: "Systematic Drift", mood: "expansion", spans: [[0, n - 1]] }],
      windows: [{ label: "OOS", start: 60, end: n - 1, kind: "oos" }],
      events: [],
    };
  }

  function buildGrandPolygonDemo() {
    const n = 90;
    const dates = makeDates(n);
    const syms = ["SDGR", "IOT", "ISRG", "ACLS", "COHR", "ANET", "VRT", "SYM", "TER", "CRWD", "DDOG", "GRID"];
    const prices = {};
    syms.forEach((s, idx) => {
      const arr = [80 + idx * 18];
      for (let i = 1; i < n; i++) {
        arr.push(+(arr[i - 1] * (1 + 0.0014 + 0.014 * Math.sin(i / (4 + idx % 5) + idx))).toFixed(2));
      }
      prices[s] = arr;
    });
    const weights = {};
    syms.forEach((s) => { weights[s] = [1 / syms.length]; });
    const eq = [100000];
    const ew = [100000];
    const trades = [];
    for (let i = 1; i < n; i++) {
      let r = 0, rew = 0;
      syms.forEach((s) => {
        const ret = prices[s][i] / prices[s][i - 1] - 1;
        r += weights[s][i - 1] * ret;
        rew += ret / syms.length;
      });
      eq.push(+(eq[i - 1] * (1 + r)).toFixed(2));
      ew.push(+(ew[i - 1] * (1 + rew)).toFixed(2));
      const doReb = i % 10 === 0;
      const leaderIdx = (Math.floor(i / 10) * 3) % syms.length;
      syms.forEach((s, idx) => {
        const prev = weights[s][i - 1];
        const next = doReb ? ((idx - leaderIdx + syms.length) % syms.length < 4 ? 0.145 : 0.0525) : prev;
        if (doReb && Math.abs(next - prev) > 0.03) {
          trades.push({ i, symbol: s, side: next > prev ? "BUY" : "SELL", notional: +(Math.abs(next - prev) * eq[i]).toFixed(2), price: prices[s][i], reason: "Alpha Rotation" });
        }
        weights[s].push(next);
      });
    }
    return {
      schema: "strategy-trace/v1",
      meta: { id: "demo_grand_12", title: "Synthetic Demo — 12-Asset Alpha Constellation", subtitle: "Grand single regular polygon · twin lead balls", arenaLayout: "single", source: "in-browser-demo" },
      dates,
      strategies: [
        { id: "alpha12", label: "Alpha Rotator", primary: true, benchmark: false, equity: eq },
        { id: "ew12", label: "Equal-Weight 12", primary: false, benchmark: true, equity: ew },
      ],
      assets: syms.map((s) => ({ symbol: s, group: "Alpha", label: s, prices: prices[s] })),
      weights,
      trades,
      regimes: [{ id: "alpha", label: "Alpha Dispersion", mood: "expansion", spans: [[0, n - 1]] }],
      windows: [{ label: "OOS", start: 60, end: n - 1, kind: "oos" }],
      events: [],
      intel: buildDemoIntel(),
    };
  }

  global.TIDEPOOL_DEMOS = [
    buildTriChamberDemo(),
    buildGrandPolygonDemo(),
    buildTwinDemo(),
  ];
})(window);
