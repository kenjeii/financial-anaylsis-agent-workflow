/**
 * js/alpha.js — MacroPulse v7.0 SEC EDGAR Verified Alpha & Frontier Radar
 * Features:
 *   - Interactive high-DPI Scatter Canvas (X = 20D Residual Alpha % or QQQ Independence,
 *     Y = Empirical Archetype Similarity Score 0..1; click a dot to focus its card)
 *   - Filter chips: All | STRONG_MATCH | Underestimated | Frontier | Alpha Leaders | Traps
 *   - Rich SEC 10-Q Fact-Verification Cards with EV/Sales, Growth-Adj Multiple, Rule of 40,
 *     R&D%, FCF%, matched characteristics, anti-patterns, flags & clickable SEC filing links
 */
(function (global) {
  "use strict";

  const WHITE = "#ffffff";
  const GOLD = "#c99738";
  const GOLD_BRIGHT = "#dda948";

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmt(v, d = 2, suf = "") {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    return `${Number(v).toFixed(d)}${suf}`;
  }

  function fmtS(v, d = 1, suf = "") {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    const n = Number(v);
    return `${n >= 0 ? "+" : ""}${n.toFixed(d)}${suf}`;
  }

  class AlphaView {
    constructor(canvasEl, summaryEl, filtersEl, cardsEl) {
      this.canvas = canvasEl;
      this.ctx = canvasEl ? canvasEl.getContext("2d") : null;
      this.summaryEl = summaryEl;
      this.filtersEl = filtersEl;
      this.cardsEl = cardsEl;
      this.trace = null;
      this.filter = "ALL";
      this.xMode = "resid20"; // "resid20" | "indep"
      this.selectedTicker = null;
      this.hoveredTicker = null;
      this.points = [];
      this.w = 0;
      this.h = 300;
      this.dpr = 1;
      this._bindCanvas();
    }

    _bindCanvas() {
      if (!this.canvas) return;
      const hitTest = (e) => {
        const rect = this.canvas.getBoundingClientRect();
        const x = e.clientX - rect.left;
        const y = e.clientY - rect.top;
        let best = null;
        let bestD = 18;
        for (const p of this.points) {
          const d = Math.hypot(x - p.px, y - p.py);
          if (d < bestD) {
            bestD = d;
            best = p;
          }
        }
        return best;
      };

      this.canvas.addEventListener("pointermove", (e) => {
        const hit = hitTest(e);
        const next = hit ? hit.c.ticker : null;
        if (next !== this.hoveredTicker) {
          this.hoveredTicker = next;
          this.canvas.style.cursor = next ? "pointer" : "default";
          this.drawScatter();
        }
      });

      this.canvas.addEventListener("click", (e) => {
        const hit = hitTest(e);
        if (!hit) return;
        this.selectedTicker = hit.c.ticker;
        this.drawScatter();
        this.renderCards();
        const card = this.cardsEl && this.cardsEl.querySelector(`[data-ticker="${hit.c.ticker}"]`);
        if (card) card.scrollIntoView({ behavior: "smooth", block: "nearest" });
      });
    }

    resize() {
      if (!this.canvas) return;
      const parent = this.canvas.parentElement;
      this.dpr = Math.min(window.devicePixelRatio || 1, 2);
      this.w = Math.max(300, (parent ? parent.clientWidth : 900) - 20);
      this.h = 300;
      this.canvas.width = Math.floor(this.w * this.dpr);
      this.canvas.height = Math.floor(this.h * this.dpr);
      this.canvas.style.width = this.w + "px";
      this.canvas.style.height = this.h + "px";
      this.drawScatter();
    }

    setTrace(trace) {
      this.trace = trace;
      this.selectedTicker = null;
      this.hoveredTicker = null;
      this.renderAll();
    }

    _candidates() {
      const alpha = this.trace && this.trace.intel && this.trace.intel.alpha;
      return (alpha && Array.isArray(alpha.candidates)) ? alpha.candidates : [];
    }

    _filtered() {
      const all = this._candidates();
      if (this.filter === "STRONG") return all.filter((c) => c.verdict === "STRONG_MATCH");
      if (this.filter === "UNDERESTIMATED") return all.filter((c) => c.pool === "UNDERESTIMATED" || /UNDERESTIMATED/i.test(c.archetype_id || ""));
      if (this.filter === "FRONTIER") return all.filter((c) => c.pool === "FRONTIER" || /FRONTIER/i.test(c.archetype_id || ""));
      if (this.filter === "LEADER") return all.filter((c) => c.pool === "ALPHA_LEADER");
      if (this.filter === "TRAP") return all.filter((c) => c.verdict === "WEAK_OR_FAIL" || (c.anti_patterns && c.anti_patterns.length) || (c.flags && c.flags.length));
      return all;
    }

    renderAll() {
      this.renderSummary();
      this.renderFilters();
      this.resize();
      this.renderCards();
    }

    renderSummary() {
      if (!this.summaryEl) return;
      const alpha = this.trace && this.trace.intel && this.trace.intel.alpha;
      if (!alpha) {
        this.summaryEl.innerHTML = "";
        return;
      }
      const cells = [
        ["10-THEME UNIVERSE SCANNED", `${alpha.scanned_count || 0} Stocks`, false],
        ["SEC 10-Q STRONG MATCH", `${alpha.strong_count || 0}`, true],
        ["PARTIAL MATCH (WATCH)", `${alpha.partial_count || 0}`, false],
        ["ANTI-PATTERN / TRAPS", `${alpha.trap_count || 0}`, false],
      ];
      this.summaryEl.innerHTML = cells.map(([k, v, g]) => `
        <div class="stat-cell">
          <span class="stat-k">${k}</span>
          <span class="stat-v ${g ? "gold" : ""}">${v}</span>
        </div>`).join("");
    }

    renderFilters() {
      if (!this.filtersEl) return;
      const defs = [
        ["ALL", "All Verified"],
        ["STRONG", "STRONG_MATCH"],
        ["UNDERESTIMATED", "Underestimated"],
        ["FRONTIER", "Frontier Growth"],
        ["LEADER", "Alpha Leaders"],
        ["TRAP", "Traps & Flags"],
      ];
      const filterBtns = defs.map(([id, label]) => `
        <button type="button" class="chip ${this.filter === id ? "active chip-primary" : ""}" data-af="${id}">${label}</button>
      `).join("");

      const xBtns = `
        <span class="mp-faint" style="margin-left:auto;font-size:11px;">X-Axis:</span>
        <button type="button" class="chip ${this.xMode === "resid20" ? "active" : ""}" data-xm="resid20">20D Residual Alpha %</button>
        <button type="button" class="chip ${this.xMode === "indep" ? "active" : ""}" data-xm="indep">QQQ Independence (1-R²)</button>
      `;

      this.filtersEl.innerHTML = filterBtns + xBtns;
      this.filtersEl.querySelectorAll("[data-af]").forEach((b) => {
        b.addEventListener("click", () => {
          this.filter = b.dataset.af;
          this.renderFilters();
          this.drawScatter();
          this.renderCards();
        });
      });
      this.filtersEl.querySelectorAll("[data-xm]").forEach((b) => {
        b.addEventListener("click", () => {
          this.xMode = b.dataset.xm;
          this.renderFilters();
          this.drawScatter();
        });
      });
    }

    drawScatter() {
      if (!this.ctx) return;
      const ctx = this.ctx;
      ctx.save();
      ctx.scale(this.dpr, this.dpr);
      ctx.clearRect(0, 0, this.w, this.h);

      const list = this._filtered();
      const padL = 54, padR = 28, padT = 26, padB = 38;
      const pw = Math.max(80, this.w - padL - padR);
      const ph = Math.max(80, this.h - padT - padB);

      if (!list.length) {
        ctx.fillStyle = "rgba(255,255,255,0.4)";
        ctx.font = "12px 'Inter', sans-serif";
        ctx.textAlign = "center";
        ctx.fillText("No verified candidates match this filter.", this.w / 2, this.h / 2);
        ctx.restore();
        return;
      }

      const xVals = list.map((c) => this.xMode === "resid20"
        ? Number(c.resid_alpha_20d_pct || 0)
        : (1 - Number(c.r2_vs_qqq_60d || 0)) * 100);
      let xMin = Math.min(...xVals);
      let xMax = Math.max(...xVals);
      if (this.xMode === "resid20") {
        xMin = Math.min(-10, Math.floor(xMin - 4));
        xMax = Math.max(20, Math.ceil(xMax + 5));
      } else {
        xMin = 0;
        xMax = 100;
      }
      const xSpan = (xMax - xMin) || 1;
      const xAt = (v) => padL + ((v - xMin) / xSpan) * pw;
      const yAt = (sim) => padT + (1 - Math.max(0, Math.min(1.05, sim)) / 1.05) * ph;

      // Grid & labels
      ctx.strokeStyle = "rgba(255,255,255,0.08)";
      ctx.lineWidth = 1;
      [0.25, 0.5, 0.75, 1.0].forEach((yv) => {
        const y = yAt(yv);
        ctx.beginPath();
        ctx.moveTo(padL, y);
        ctx.lineTo(padL + pw, y);
        ctx.stroke();
        ctx.fillStyle = "rgba(255,255,255,0.42)";
        ctx.font = "10px 'JetBrains Mono', monospace";
        ctx.textAlign = "right";
        ctx.fillText(yv.toFixed(2), padL - 8, y + 3);
      });

      // Gold STRONG_MATCH similarity threshold line (0.80)
      const yGold = yAt(0.80);
      ctx.save();
      ctx.setLineDash([4, 4]);
      ctx.strokeStyle = "rgba(221, 169, 72, 0.55)";
      ctx.beginPath();
      ctx.moveTo(padL, yGold);
      ctx.lineTo(padL + pw, yGold);
      ctx.stroke();
      ctx.restore();
      ctx.fillStyle = GOLD_BRIGHT;
      ctx.font = "600 9.5px 'Inter', sans-serif";
      ctx.textAlign = "right";
      ctx.fillText("STRONG_MATCH THRESHOLD (0.80)", padL + pw - 2, yGold - 6);

      // Zero line for Residual Alpha mode
      if (this.xMode === "resid20" && xMin < 0 && xMax > 0) {
        const x0 = xAt(0);
        ctx.strokeStyle = "rgba(255,255,255,0.22)";
        ctx.beginPath();
        ctx.moveTo(x0, padT);
        ctx.lineTo(x0, padT + ph);
        ctx.stroke();
      }

      // X-axis ticks & title
      ctx.fillStyle = "rgba(255,255,255,0.42)";
      ctx.font = "10px 'JetBrains Mono', monospace";
      ctx.textAlign = "center";
      for (let k = 0; k <= 4; k++) {
        const xv = xMin + (xSpan * k) / 4;
        ctx.fillText(`${xv.toFixed(0)}%`, xAt(xv), padT + ph + 16);
      }
      ctx.fillStyle = "rgba(255,255,255,0.52)";
      ctx.font = "10.5px 'Inter', sans-serif";
      ctx.fillText(
        this.xMode === "resid20"
          ? "20D Dual-Factor OLS Residual Alpha vs QQQ & Sector (%)"
          : "Idiosyncratic Independence from QQQ (1 - R² %)",
        padL + pw / 2,
        padT + ph + 32,
      );

      // Y-axis title
      ctx.save();
      ctx.translate(14, padT + ph / 2);
      ctx.rotate(-Math.PI / 2);
      ctx.textAlign = "center";
      ctx.fillText("Archetype Similarity", 0, 0);
      ctx.restore();

      // Plot points
      this.points = [];
      for (let i = 0; i < list.length; i++) {
        const c = list[i];
        const xv = xVals[i];
        const yv = Number(c.similarity_score || 0);
        const px = xAt(xv);
        const py = yAt(yv);
        this.points.push({ c, px, py });

        const isStrong = c.verdict === "STRONG_MATCH";
        const isPartial = c.verdict === "PARTIAL_MATCH";
        const isSel = c.ticker === this.selectedTicker || c.ticker === this.hoveredTicker;
        const r = isSel ? 8.5 : isStrong ? 6.8 : 5.4;

        if (isStrong || isSel) {
          ctx.strokeStyle = isStrong ? "rgba(221, 169, 72, 0.55)" : "rgba(255, 255, 255, 0.55)";
          ctx.lineWidth = 1.3;
          ctx.beginPath();
          ctx.arc(px, py, r + 4.5, 0, Math.PI * 2);
          ctx.stroke();
        }

        ctx.beginPath();
        ctx.arc(px, py, r, 0, Math.PI * 2);
        if (isStrong) {
          ctx.fillStyle = GOLD_BRIGHT;
          ctx.fill();
        } else if (isPartial) {
          ctx.fillStyle = WHITE;
          ctx.fill();
        } else {
          ctx.fillStyle = "rgba(255,255,255,0.12)";
          ctx.fill();
          ctx.strokeStyle = "rgba(255,255,255,0.45)";
          ctx.lineWidth = 1.2;
          ctx.stroke();
        }

        // Ticker label
        ctx.font = `${isStrong || isSel ? "600" : "500"} 10.5px 'JetBrains Mono', monospace`;
        ctx.textAlign = "left";
        ctx.fillStyle = isStrong ? GOLD_BRIGHT : isPartial ? WHITE : "rgba(255,255,255,0.52)";
        ctx.fillText(c.ticker, px + r + 5, py + 3);
      }

      // Hover tooltip
      const tipPt = this.points.find((p) => p.c.ticker === this.hoveredTicker);
      if (tipPt) {
        const c = tipPt.c;
        const line1 = `${c.ticker} · ${c.verdict} (${c.matched_count}/${c.total_characteristics})`;
        const line2 = `EV/S ${fmt(c.ev_to_sales, 2, "x")} · Rev ${fmtS(c.rev_yoy_pct, 1, "%")} · 20D Alpha ${fmtS(c.resid_alpha_20d_pct, 1, "%")}`;
        const bw = Math.max(ctx.measureText(line1).width, ctx.measureText(line2).width) + 22;
        const bx = Math.min(this.w - bw - 10, Math.max(padL, tipPt.px - bw / 2));
        const by = Math.max(8, tipPt.py - 52);
        ctx.fillStyle = "rgba(6, 8, 14, 0.94)";
        ctx.strokeStyle = c.verdict === "STRONG_MATCH" ? GOLD_BRIGHT : "rgba(255,255,255,0.35)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.roundRect(bx, by, bw, 40, 6);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = WHITE;
        ctx.font = "600 10.5px 'Inter', sans-serif";
        ctx.textAlign = "left";
        ctx.fillText(line1, bx + 10, by + 16);
        ctx.fillStyle = "rgba(255,255,255,0.68)";
        ctx.font = "10px 'JetBrains Mono', monospace";
        ctx.fillText(line2, bx + 10, by + 31);
      }

      ctx.restore();
    }

    renderCards() {
      if (!this.cardsEl) return;
      const list = this._filtered();
      if (!list.length) {
        this.cardsEl.innerHTML = `<div class="mp-empty">No SEC-verified stocks match the selected filter.</div>`;
        return;
      }

      this.cardsEl.innerHTML = list.map((c) => {
        const isStrong = c.verdict === "STRONG_MATCH";
        const isSel = c.ticker === this.selectedTicker;
        const matched = (c.matched_characteristics || []).map((m) => `
          <span class="mp-tag ${isStrong ? "gold" : ""}">${esc(m.id)}: ${esc(m.observed)}</span>`).join("");
        const traps = [...(c.anti_patterns || []), ...(c.flags || [])].map((f) => `
          <span class="mp-tag trap">${esc(f)}</span>`).join("");

        return `
          <article class="mp-alpha-card ${isStrong ? "strong" : ""} ${isSel ? "selected" : ""}" data-ticker="${esc(c.ticker)}">
            <div class="mp-a-head">
              <div>
                <span class="mp-h-sym">${esc(c.ticker)}</span>
                <span class="mp-mono">$${fmt(c.price, 2)}</span>
                <span class="mp-tag">${esc(c.pool)}</span>
                <span class="mp-faint">${esc(c.theme)}</span>
              </div>
              <div class="mp-a-verdict">
                <span class="mp-pill ${isStrong ? "gold" : ""}">${esc(c.verdict)}</span>
                <span class="mp-mono ${isStrong ? "gold" : ""}">${fmt(c.similarity_score, 2)} (${c.matched_count}/${c.total_characteristics})</span>
              </div>
            </div>

            <div class="mp-a-arch">
              <span>Archetype: <strong>${esc(c.archetype_id)}</strong></span>
              <span class="mp-faint">SEC Quarter: ${esc(c.latest_quarter_end || "—")}</span>
            </div>

            <div class="mp-a-metrics">
              <div><span class="mp-k">EV/SALES</span><span class="mp-mono">${fmt(c.ev_to_sales, 2, "x")}</span></div>
              <div><span class="mp-k">GROWTH-ADJ</span><span class="mp-mono">${fmt(c.growth_adj_multiple, 3)}</span></div>
              <div><span class="mp-k">RULE OF 40</span><span class="mp-mono">${fmt(c.rule_of_40, 1)}</span></div>
              <div><span class="mp-k">REV YOY (ACCEL)</span><span class="mp-mono">${fmtS(c.rev_yoy_pct, 1, "%")} (${fmtS(c.rev_accel_pp, 1, "pp")})</span></div>
              <div><span class="mp-k">GM / OM Δ</span><span class="mp-mono">${fmtS(c.gross_margin_delta_bps, 0)} / ${fmtS(c.op_margin_delta_bps, 0)} bps</span></div>
              <div><span class="mp-k">R&amp;D / FCF</span><span class="mp-mono">${fmt(c.rd_to_rev_pct, 1, "%")} / ${fmt(c.fcf_margin_pct, 1, "%")}</span></div>
            </div>

            <div class="mp-a-alpha-row">
              <span>20D Resid Alpha: <strong class="${Number(c.resid_alpha_20d_pct) > 5 ? "gold" : ""}">${fmtS(c.resid_alpha_20d_pct, 2, "%")}</strong></span>
              <span>60D Ann: ${fmtS(c.resid_alpha_60d_ann_pct, 1, "%")}</span>
              <span>Beta QQQ: ${fmt(c.beta_qqq_60d, 2)}</span>
              <span>R² QQQ: ${fmt(c.r2_vs_qqq_60d, 3)}</span>
              <span>60D DD: ${fmt(c.drawdown_60d_pct, 1, "%")}</span>
              <span>VCP: ${fmt(c.vcp_coil_score, 2)}</span>
              <span>RVOL: ${fmt(c.rvol_20d, 2, "x")}</span>
            </div>

            ${matched ? `<div class="mp-tag-row"><span class="mp-faint">Matched:</span> ${matched}</div>` : ""}
            ${traps ? `<div class="mp-tag-row"><span class="mp-faint">Flags / Traps:</span> ${traps}</div>` : ""}

            <div class="mp-a-foot">
              <span class="mp-faint">Bias: ${esc(c.foresee_bias || "NEUTRAL")} · Cash/Debt: ${fmt(c.cash_to_debt, 2, "x")}</span>
              ${c.sec_url ? `<a class="mp-sec-link" href="${esc(c.sec_url)}" target="_blank" rel="noopener noreferrer">SEC 10-Q Proof ↗</a>` : ""}
            </div>
          </article>`;
      }).join("");
    }
  }

  global.AlphaView = AlphaView;
})(window);
