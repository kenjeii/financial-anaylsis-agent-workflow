/**
 * js/intel.js — MacroPulse v7.0 Live Intelligence Command View
 * Renders:
 *   1. 3-Axis Macro Regime Gauges, Active Veto Redlines, Trigger Distances & 60D VaR/CVaR
 *   2. Holdings 4-Factor Causal Attribution Matrix (SPY/TLT/UUP/Sector vs Idiosyncratic)
 *      + Live Alpaca Options ATM IV, Skew, C/P Ratio, RVOL, Block Footprint & Tactical Notices
 *   3. 6-Track World Situation & Frontier S-Curve (AGI, Robotics, Energy, Geopolitics, Macro, Demographics)
 */
(function (global) {
  "use strict";

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmtNum(v, digits = 2, suffix = "") {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    const n = Number(v);
    return `${n.toFixed(digits)}${suffix}`;
  }

  function fmtSigned(v, digits = 2, suffix = "") {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    const n = Number(v);
    return `${n >= 0 ? "+" : ""}${n.toFixed(digits)}${suffix}`;
  }

  function stageProgress(stage) {
    const s = String(stage || "").toUpperCase();
    if (/INFLECT|ACCEL|BOTTLENECK|RAMP|SCALE/.test(s)) return 76;
    if (/COMMERCIAL|DEPLOY|DIFFUS|EARLY_SCALE/.test(s)) return 56;
    if (/MATUR|PLATEAU/.test(s)) return 90;
    if (/LAB|PROTO|EMERG|EARLY/.test(s)) return 32;
    return 48;
  }

  class IntelView {
    constructor(containerEl) {
      this.container = containerEl;
      this.trace = null;
      this.horizon = "5d"; // "5d" | "20d"
    }

    setTrace(trace) {
      this.trace = trace;
      this.render();
    }

    render() {
      if (!this.container) return;
      const intel = this.trace && this.trace.intel;
      if (!intel || !intel.macro) {
        this.container.innerHTML = `
          <div class="mp-empty">
            <h3>MacroPulse v7.0 Intelligence Payload Not Attached</h3>
            <p>Export a trace with <code>export_macropulse_trace.py</code> or select a MacroPulse trace to inspect 3-Axis Macro Vetoes, Holdings 4-Factor Attribution, Live Options IV, and the World Situation S-Curve.</p>
          </div>`;
        return;
      }

      const macro = intel.macro || {};
      const holdings = Array.isArray(intel.holdings) ? intel.holdings : [];
      const world = intel.world || {};

      this.container.innerHTML = `
        <div class="mp-section-head">
          <div>
            <h2>MacroPulse v7.0 — Live Macro Regime, Holdings Attribution &amp; World S-Curve</h2>
            <p class="an-sub">Engine: ${esc(intel.engine || "MacroPulse v7.0")} · Snapshot As-Of: ${esc(macro.as_of || "LIVE")} · Zero-LLM Deterministic Pipeline</p>
          </div>
          <div class="mp-badge-row">
            <span class="mp-pill ${(macro.vetoes || []).length ? "gold" : ""}">${esc(macro.regime || "UNKNOWN")}</span>
            ${macro.confidence ? `<span class="mp-pill">CONF: ${esc(macro.confidence)}</span>` : ""}
          </div>
        </div>

        ${this._renderMacroBlock(macro)}
        ${this._renderHoldingsBlock(holdings)}
        ${this._renderWorldBlock(world)}
      `;

      // Bind 5D / 20D toggle
      this.container.querySelectorAll("[data-horizon]").forEach((btn) => {
        btn.addEventListener("click", () => {
          this.horizon = btn.dataset.horizon;
          this.render();
        });
      });
    }

    _renderMacroBlock(macro) {
      const axes = macro.axis_scores || {};
      const vetoes = macro.vetoes || [];
      const tds = macro.trigger_distances || [];
      const tr = macro.tail_risk || {};

      const axisList = [
        { key: "growth", label: "GROWTH AXIS", val: axes.growth_cycle !== undefined ? axes.growth_cycle : axes.growth },
        { key: "liquidity", label: "LIQUIDITY AXIS", val: axes.liquidity_plumbing !== undefined ? axes.liquidity_plumbing : axes.liquidity },
        { key: "duration", label: "DURATION / RATES", val: axes.duration_rates !== undefined ? axes.duration_rates : axes.duration },
      ];

      const axisHtml = axisList.map((ax) => {
        const v = ax.val === undefined || ax.val === null ? 0 : Number(ax.val);
        const clamped = Math.max(-2, Math.min(2, v));
        const pct = ((clamped + 2) / 4) * 100;
        const left = Math.min(50, pct);
        const width = Math.abs(pct - 50);
        const isStress = v <= -0.6;
        return `
          <div class="mp-axis-row">
            <div class="mp-axis-top">
              <span class="mp-k">${ax.label}</span>
              <span class="mp-mono ${isStress ? "gold" : ""}">${fmtSigned(v, 2)}</span>
            </div>
            <div class="mp-gauge-track">
              <div class="mp-gauge-zero"></div>
              <div class="mp-gauge-fill ${isStress ? "gold" : ""}" style="left:${left.toFixed(1)}%;width:${Math.max(2, width).toFixed(1)}%"></div>
            </div>
          </div>`;
      }).join("");

      const vetoHtml = vetoes.length
        ? vetoes.map((v) => `
            <div class="mp-veto-item">
              <span class="mp-tag gold">${esc(v.code)}</span>
              <span class="mp-tag">${esc(v.scope || "BOOK")}</span>
              <span class="mp-veto-txt">${esc(v.reason)}</span>
            </div>`).join("")
        : `<div class="mp-muted">No hard macro veto active — full strategic sizing permitted.</div>`;

      const tdHtml = tds.length
        ? `<div class="mp-td-list">${tds.map((r) => {
            const hot = /觸發|TRIGGER|警戒|WARN/i.test(String(r.distance_status || ""));
            return `
              <div class="mp-td-row">
                <span class="mp-td-rule">${esc(r.rule)} <span class="mp-faint">(${esc(r.holdings)})</span></span>
                <span class="mp-mono">${esc(r.current)} <span class="mp-faint">/ ${esc(r.threshold)}</span></span>
                <span class="mp-tag ${hot ? "gold" : ""}">${esc(r.distance_status)}</span>
              </div>`;
          }).join("")}</div>`
        : "";

      const var95 = tr.daily_var_95_pct !== undefined ? tr.daily_var_95_pct : tr.var_95_1d_pct;
      const cvar95 = tr.daily_cvar_95_pct !== undefined ? tr.daily_cvar_95_pct : tr.cvar_95_1d_pct;
      const betaQ = tr.effective_beta_qqq_60d !== undefined ? tr.effective_beta_qqq_60d : tr.portfolio_beta_qqq_60d;
      const worst60 = tr.worst_day_60d_pct !== undefined ? tr.worst_day_60d_pct : tr.ann_vol_60d_pct;
      const worstLbl = tr.worst_day_60d_pct !== undefined ? "60D WORST DAY" : "60D ANN VOL";

      const tailCells = [
        ["60D VaR 95% (1D)", fmtNum(var95, 2, "%"), true],
        ["60D CVaR 95% (1D)", fmtNum(cvar95, 2, "%"), true],
        ["BOOK BETA vs QQQ", fmtNum(betaQ, 3, ""), false],
        [worstLbl, fmtNum(worst60, 2, "%"), false],
      ].map(([k, v, g]) => `
        <div class="stat-cell">
          <span class="stat-k">${k}</span>
          <span class="stat-v ${g ? "gold" : ""}">${v}</span>
        </div>`).join("");

      return `
        <div class="mp-grid-2">
          <div class="mp-card">
            <div class="mp-card-head">
              <span>3-AXIS MACRO REGIME MATRIX</span>
              <span class="mp-faint">Scale -2.0 (Stress) → +2.0 (Tailwind)</span>
            </div>
            <div class="mp-card-body">
              ${axisHtml}
              <div class="mp-subhead">ACTIVE HARD VETOES (${vetoes.length})</div>
              <div class="mp-veto-stack">${vetoHtml}</div>
            </div>
          </div>

          <div class="mp-card">
            <div class="mp-card-head">
              <span>REDLINE TRIGGER DISTANCES &amp; 60D TAIL RISK</span>
              <span class="mp-faint">FRED + Alpaca SIP</span>
            </div>
            <div class="mp-card-body">
              <div class="mp-tail-grid">${tailCells}</div>
              ${tdHtml}
            </div>
          </div>
        </div>
      `;
    }

    _renderHoldingsBlock(holdings) {
      if (!holdings.length) return "";
      const is5 = this.horizon === "5d";

      const rowsHtml = holdings.map((h) => {
        const ret = is5 ? h.ret_5d_pct : h.ret_20d_pct;
        const dom = is5 ? h.dominant_driver_5d : h.dominant_driver_20d;
        const dc = (is5 ? h.decomp_5d : h.decomp_20d) || {};
        const spy = Number(dc.market_spy || 0);
        const tlt = Number(dc.rates_tlt || 0);
        const uup = Number(dc.usd_uup || 0);
        const secKey = Object.keys(dc).find((k) => k.startsWith("sector_"));
        const sec = Number(secKey ? dc[secKey] : 0);
        const secLabel = secKey ? secKey.replace(/^sector_/i, "").toUpperCase() : "Sector";
        const idio = Number(dc.idiosyncratic || 0);

        const parts = [
          { k: "SPY", v: spy, cls: "seg-spy" },
          { k: "Rates", v: tlt, cls: "seg-rates" },
          { k: "USD", v: uup, cls: "seg-usd" },
          { k: secLabel, v: sec, cls: "seg-sector" },
          { k: "Idio", v: idio, cls: "seg-idio" },
        ];
        const maxAbs = Math.max(2.5, ...parts.map((p) => Math.abs(p.v)));

        const barsHtml = parts.map((p) => {
          const wPct = Math.min(48, (Math.abs(p.v) / maxAbs) * 48);
          const leftPct = p.v >= 0 ? 50 : 50 - wPct;
          const isIdioHot = p.k === "Idio" && Math.abs(p.v) >= 2.0;
          return `
            <div class="mp-fac-row">
              <span class="mp-fac-k">${p.k}</span>
              <div class="mp-fac-track">
                <div class="mp-fac-zero"></div>
                <div class="mp-fac-bar ${p.cls} ${isIdioHot ? "gold" : ""}" style="left:${leftPct.toFixed(1)}%;width:${Math.max(1.5, wPct).toFixed(1)}%"></div>
              </div>
              <span class="mp-fac-v ${isIdioHot ? "gold" : ""}">${fmtSigned(p.v, 2, "%")}</span>
            </div>`;
        }).join("");

        const noticesHtml = (h.notices || []).map((n) => `
          <span class="mp-tag gold" title="${esc(n.detail || "")}">${esc(n.code)}</span>`).join("");

        const hasOpt = h.atm_iv_pct !== null && h.atm_iv_pct !== undefined;
        const optHtml = hasOpt
          ? `ATM IV <strong>${fmtNum(h.atm_iv_pct, 1, "%")}</strong> · IV-RV ${fmtSigned(h.iv_minus_rv21_pts, 1)} · Skew <strong class="${Number(h.put_call_iv_skew_pts) < -2 ? "gold" : ""}">${fmtSigned(h.put_call_iv_skew_pts, 1)}</strong> · C/P <strong class="${Number(h.call_put_activity_ratio) >= 2 ? "gold" : ""}">${fmtNum(h.call_put_activity_ratio, 2, "x")}</strong>`
          : `Options: <span class="mp-faint">Spot / Crypto Feed</span>`;

        return `
          <div class="mp-holding-card ${(h.notices || []).length ? "has-alert" : ""}">
            <div class="mp-h-top">
              <div class="mp-h-id">
                <span class="mp-h-sym">${esc(h.symbol)}</span>
                <span class="mp-mono">${fmtNum(h.close, h.close > 500 ? 0 : 2)}</span>
                <span class="mp-tag">${esc(h.trend_stage)}</span>
              </div>
              <div class="mp-h-ret">
                <span class="mp-faint">${is5 ? "5D" : "20D"}</span>
                <span class="mp-mono ${Math.abs(Number(ret || 0)) >= 3 ? "gold" : ""}">${fmtSigned(ret, 2, "%")}</span>
                ${dom ? `<span class="mp-tag ${dom === "idiosyncratic" ? "gold" : ""}">Driver: ${esc(dom)}</span>` : ""}
              </div>
            </div>

            <div class="mp-h-meta">
              <span>vs VWAP20: <strong>${fmtSigned(h.pct_from_vwap_20d, 2, "%")}</strong></span>
              <span>Sup/Res: ${fmtNum(h.support_20d, h.close > 500 ? 0 : 1)} / ${fmtNum(h.resistance_20d, h.close > 500 ? 0 : 1)}</span>
              <span>R²: ${fmtNum(h.r2_explained, 2)}</span>
            </div>

            <div class="mp-fac-grid">${h.attribution_available ? barsHtml : `<div class="mp-faint">Factor regression pending sufficient history.</div>`}</div>

            <div class="mp-h-tac">
              <div>RVOL <strong class="${Number(h.rvol_20d) >= 1.8 ? "gold" : ""}">${fmtNum(h.rvol_20d, 2, "x")}</strong> · Block <strong class="${Number(h.block_size_ratio) >= 1.5 ? "gold" : ""}">${fmtNum(h.block_size_ratio, 2, "x")}</strong> · CLV5D ${fmtNum(h.clv_5d_avg, 2)} · VCP ${fmtNum(h.vcp_coil_score, 2)}</div>
              <div>${optHtml}</div>
            </div>

            ${noticesHtml ? `<div class="mp-h-notices">${noticesHtml}</div>` : ""}
          </div>`;
      }).join("");

      return `
        <div class="mp-card">
          <div class="mp-card-head">
            <span>PILLAR 1 — HOLDINGS 4-FACTOR CAUSAL ATTRIBUTION &amp; LIVE OPTIONS MICROSTRUCTURE</span>
            <div class="mp-toggle">
              <button type="button" class="chip ${is5 ? "active chip-primary" : ""}" data-horizon="5d">5D Causal</button>
              <button type="button" class="chip ${!is5 ? "active chip-primary" : ""}" data-horizon="20d">20D Causal</button>
            </div>
          </div>
          <div class="mp-holdings-grid">${rowsHtml}</div>
        </div>
      `;
    }

    _renderWorldBlock(world) {
      const tracks = world.tracks || [];
      if (!tracks.length) return "";
      const themes = world.recommended_alpha_themes || [];
      const chains = world.active_cross_track_chains || [];

      const themesHtml = themes.map((t) => `
        <span class="mp-pill gold">${esc(t.theme)} · ${fmtNum(t.world_score, 1)}</span>`).join("");

      const chainsHtml = chains.map((c) => `
        <div class="mp-chain-item">
          <span class="mp-tag gold">${esc((c.active_nodes || []).join(" → "))}</span>
          <span>${esc(c.narrative)}</span>
        </div>`).join("");

      const cardsHtml = tracks.map((t) => {
        const prog = stageProgress(t.scurve_stage);
        const confirmed = t.reality_check === "REALITY_CONFIRMED";
        const proofs = (t.physical_confirmations || []).map((p) => `<li>${esc(p)}</li>`).join("");
        const evs = (t.top_evidence || []).map((e) => `
          <div class="mp-ev-line">
            <span class="mp-faint">[${esc(e.source || "Feed")}]</span>
            ${e.url ? `<a href="${esc(e.url)}" target="_blank" rel="noopener noreferrer">${esc(e.title)} ↗</a>` : esc(e.title)}
          </div>`).join("");
        const probs = (t.top_probabilities || []).map((p) => {
          const shortQ = String(p.question || "").slice(0, 48);
          const pct = p.probability_pct != null ? `${fmtNum(p.probability_pct, 0, "%")}` : "—";
          const dpp = p.delta_pp != null ? ` (${fmtSigned(p.delta_pp, 1, "pp")})` : "";
          return `<span class="mp-tag" title="${esc(p.question || "")}">${esc(p.source || "Market")}: ${esc(shortQ)}${shortQ.length >= 48 ? "…" : ""} · <strong>${pct}${dpp}</strong></span>`;
        }).join("");

        return `
          <div class="mp-track-card ${confirmed ? "confirmed" : ""}">
            <div class="mp-tr-top">
              <div>
                <div class="mp-tr-label">${esc(t.label || t.track_id)}</div>
                <div class="mp-faint">${esc(t.pillar || "")} · Stage: ${esc(t.scurve_stage)}</div>
              </div>
              <div class="mp-tr-badges">
                <span class="mp-tag ${confirmed ? "gold" : ""}">${esc(t.reality_check)}</span>
                <span class="mp-mono">M:${fmtNum(t.momentum_score, 1)}</span>
              </div>
            </div>
            <div class="mp-scurve-bar"><div class="mp-scurve-fill ${confirmed ? "gold" : ""}" style="width:${prog}%"></div></div>
            ${proofs ? `<ul class="mp-proof-list">${proofs}</ul>` : ""}
            ${evs ? `<div class="mp-ev-list">${evs}</div>` : ""}
            ${probs ? `<div class="mp-prob-row">${probs}</div>` : ""}
            ${t.second_order_implication ? `<div class="mp-implication">2nd-Order: ${esc(t.second_order_implication)}</div>` : ""}
          </div>`;
      }).join("");

      return `
        <div class="mp-card">
          <div class="mp-card-head">
            <span>PILLAR 2 — WORLD SITUATION &amp; FRONTIER S-CURVE (6 TRACKS)</span>
            <span class="mp-faint">arXiv · HuggingFace · EIA · NBER · CISA · Polymarket</span>
          </div>
          <div class="mp-card-body">
            ${world.world_spine ? `<div class="mp-spine">${esc(world.world_spine)}</div>` : ""}
            ${themesHtml ? `<div class="mp-theme-strip">${themesHtml}</div>` : ""}
            ${chainsHtml ? `<div class="mp-chains">${chainsHtml}</div>` : ""}
            <div class="mp-tracks-grid">${cardsHtml}</div>
          </div>
        </div>
      `;
    }
  }

  global.IntelView = IntelView;
})(window);
