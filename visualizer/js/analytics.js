/**
 * js/analytics.js — Dedicated Equity Journey + Drawdown Tide Canvas,
 * Benchmark Comparison Chips, 8-Cell Stats Grid & Bot Journal.
 */
(function (global) {
  "use strict";

  function computeMetrics(equity, benchEq, tradesCount) {
    if (!equity || equity.length < 2) {
      return { totalRet: 0, cagr: 0, annVol: 0, sharpe: 0, sortino: 0, maxDD: 0, winRate: 0, alpha: 0, trades: 0 };
    }
    const n = equity.length;
    const totalRet = equity[n - 1] / equity[0] - 1;
    const years = Math.max(1 / 252, (n - 1) / 252);
    const cagr = Math.pow(Math.max(0.01, 1 + totalRet), 1 / years) - 1;

    const rets = [];
    let peak = equity[0];
    let maxDD = 0;
    let wins = 0;
    for (let i = 1; i < n; i++) {
      const r = equity[i] / equity[i - 1] - 1;
      rets.push(r);
      if (r > 0) wins++;
      if (equity[i] > peak) peak = equity[i];
      const dd = equity[i] / peak - 1;
      if (dd < maxDD) maxDD = dd;
    }
    const mean = rets.reduce((a, b) => a + b, 0) / rets.length;
    const varR = rets.reduce((a, r) => a + (r - mean) ** 2, 0) / Math.max(1, rets.length - 1);
    const annVol = Math.sqrt(varR * 252);
    const negs = rets.filter((r) => r < 0);
    const downVar = negs.length ? negs.reduce((a, r) => a + r * r, 0) / negs.length : 0;
    const downVol = Math.sqrt(downVar * 252);
    const sharpe = annVol > 1e-6 ? (mean * 252) / annVol : 0;
    const sortino = downVol > 1e-6 ? (mean * 252) / downVol : 0;
    const winRate = wins / rets.length;
    const benchRet = benchEq && benchEq.length >= n ? benchEq[n - 1] / benchEq[0] - 1 : 0;
    const alpha = totalRet - benchRet;

    return { totalRet, cagr, annVol, sharpe, sortino, maxDD, winRate, alpha, trades: tradesCount };
  }

  class AnalyticsView {
    constructor(canvas, chipsEl, statsEl, journalEl) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.chipsEl = chipsEl;
      this.statsEl = statsEl;
      this.journalEl = journalEl;
      this.trace = null;
      this.enabledBench = new Set();
      this.lastJournalBar = -1;
      this.w = 0;
      this.h = 0;
      this.dpr = 1;
      this.resize();
    }

    resize() {
      const parent = this.canvas.parentElement;
      this.dpr = Math.min(window.devicePixelRatio || 1, 2);
      this.w = parent ? Math.max(300, parent.clientWidth) : 800;
      this.h = 340;
      this.canvas.width = Math.floor(this.w * this.dpr);
      this.canvas.height = Math.floor(this.h * this.dpr);
      this.canvas.style.width = this.w + "px";
      this.canvas.style.height = this.h + "px";
    }

    setTrace(trace) {
      this.trace = trace;
      this.lastJournalBar = -1;
      this.enabledBench.clear();
      const strats = trace.strategies || [];
      strats.filter((s) => !s.primary).forEach((s) => this.enabledBench.add(s.id));
      this._renderChips();
      this._renderStats(trace.dates.length - 1);
      this._renderJournal(0);
    }

    _primaryStrategy() {
      const strats = (this.trace && this.trace.strategies) || [];
      return strats.find((s) => s.primary) || strats[0];
    }

    _renderChips() {
      this.chipsEl.innerHTML = "";
      const strats = (this.trace && this.trace.strategies) || [];
      strats.forEach((s) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "chip" + (s.primary ? " chip-primary active" : this.enabledBench.has(s.id) ? " active" : "");
        btn.textContent = s.label;
        if (!s.primary) {
          btn.addEventListener("click", () => {
            if (this.enabledBench.has(s.id)) this.enabledBench.delete(s.id);
            else this.enabledBench.add(s.id);
            btn.classList.toggle("active");
            this.draw(this.lastJournalBar >= 0 ? this.lastJournalBar : this.trace.dates.length - 1);
          });
        }
        this.chipsEl.appendChild(btn);
      });
    }

    _renderStats(barIdx) {
      const prim = this._primaryStrategy();
      if (!prim) return;
      const slice = prim.equity.slice(0, Math.max(2, barIdx + 1));
      const bench = (this.trace.strategies || []).find((s) => !s.primary);
      const bSlice = bench ? bench.equity.slice(0, Math.max(2, barIdx + 1)) : null;
      const tradeCnt = (this.trace.trades || []).filter((t) => t.i <= barIdx).length;
      const m = computeMetrics(slice, bSlice, tradeCnt);

      const cells = [
        ["TOTAL RETURN", `${(m.totalRet * 100 >= 0 ? "+" : "")}${(m.totalRet * 100).toFixed(2)}%`, m.totalRet >= 0],
        ["ANN. CAGR", `${(m.cagr * 100 >= 0 ? "+" : "")}${(m.cagr * 100).toFixed(1)}%`, m.cagr >= 0],
        ["SHARPE RATIO", m.sharpe.toFixed(2), m.sharpe >= 1],
        ["SORTINO RATIO", m.sortino.toFixed(2), m.sortino >= 1.2],
        ["MAX DRAWDOWN", `${(m.maxDD * 100).toFixed(2)}%`, false],
        ["ANN. VOLATILITY", `${(m.annVol * 100).toFixed(1)}%`, false],
        ["DAILY WIN RATE", `${(m.winRate * 100).toFixed(1)}%`, m.winRate >= 0.5],
        ["EXCESS VS BENCH", `${(m.alpha * 100 >= 0 ? "+" : "")}${(m.alpha * 100).toFixed(2)}% (${m.trades} tr)`, m.alpha >= 0],
      ];

      this.statsEl.innerHTML = cells
        .map(([k, v, hi]) => `<div class="stat-cell"><span class="stat-k">${k}</span><span class="stat-v${hi ? " gold" : ""}">${v}</span></div>`)
        .join("");
    }

    _renderJournal(barIdx) {
      if (!this.trace || barIdx === this.lastJournalBar) return;
      this.lastJournalBar = barIdx;
      const rows = [];
      for (const e of this.trace.events || []) {
        if (e.i <= barIdx) {
          rows.push({
            i: e.i, date: this.trace.dates[e.i],
            tag: e.kind === "regime" ? "REGIME" : "SIGNAL",
            isGold: true,
            text: `${e.title}${e.detail ? " — " + e.detail : ""}`,
          });
        }
      }
      for (const t of this.trace.trades || []) {
        if (t.i <= barIdx) {
          rows.push({
            i: t.i, date: this.trace.dates[t.i],
            tag: t.side,
            isGold: t.side === "BUY",
            text: `${t.symbol} $${Math.round(t.notional).toLocaleString()} @ ${t.price}${t.reason ? " · " + t.reason : ""}`,
          });
        }
      }
      rows.sort((a, b) => b.i - a.i);
      const top = rows.slice(0, 40);
      this.journalEl.innerHTML = top.length
        ? top.map((r) => `<div class="j-row"><span class="j-date">${r.date}</span><span class="j-tag${r.isGold ? " gold" : ""}">${r.tag}</span><span class="j-txt">${r.text}</span></div>`).join("")
        : '<div class="j-empty">Play or scrub timeline to populate the systematic Bot Journal.</div>';
    }

    draw(barIdx) {
      if (!this.trace) return;
      this._renderStats(barIdx);
      this._renderJournal(barIdx);

      const ctx = this.ctx;
      const w = this.w;
      const h = this.h;
      ctx.save();
      ctx.scale(this.dpr, this.dpr);
      ctx.clearRect(0, 0, w, h);

      const prim = this._primaryStrategy();
      if (!prim || !prim.equity.length) {
        ctx.restore();
        return;
      }

      const n = this.trace.dates.length;
      const padL = 58;
      const padR = 20;
      const padT = 22;
      const eqH = 200;
      const gap = 24;
      const ddTop = padT + eqH + gap;
      const ddH = h - ddTop - 24;
      const plotW = Math.max(40, w - padL - padR);
      const xOf = (idx) => padL + (idx / Math.max(1, n - 1)) * plotW;

      // Determine Y bounds across primary + enabled benchmarks
      const visible = [prim, ...(this.trace.strategies || []).filter((s) => !s.primary && this.enabledBench.has(s.id))];
      let minV = Infinity;
      let maxV = -Infinity;
      for (const s of visible) {
        for (const v of s.equity) {
          if (v < minV) minV = v;
          if (v > maxV) maxV = v;
        }
      }
      const span = Math.max(1, maxV - minV);
      minV -= span * 0.06;
      maxV += span * 0.08;
      const yEq = (v) => padT + eqH - ((v - minV) / (maxV - minV)) * eqH;

      // Subtle crisis regime shading
      for (const rg of this.trace.regimes || []) {
        if (rg.mood !== "crisis") continue;
        ctx.fillStyle = "rgba(201, 151, 56, 0.08)";
        for (const [a, b] of rg.spans || []) {
          ctx.fillRect(xOf(a), padT, Math.max(2, xOf(b) - xOf(a)), eqH);
        }
      }

      // Horizontal hairline grid
      ctx.strokeStyle = "rgba(255, 255, 255, 0.08)";
      ctx.lineWidth = 1;
      ctx.font = "500 10px 'JetBrains Mono', monospace";
      ctx.fillStyle = "rgba(255, 255, 255, 0.42)";
      ctx.textAlign = "right";
      ctx.textBaseline = "middle";
      for (let g = 0; g <= 3; g++) {
        const y = padT + (eqH * g) / 3;
        const val = maxV - ((maxV - minV) * g) / 3;
        ctx.beginPath();
        ctx.moveTo(padL, y);
        ctx.lineTo(w - padR, y);
        ctx.stroke();
        ctx.fillText(`$${Math.round(val / 1000)}k`, padL - 8, y);
      }

      // OOS window dividers in metallic gold
      for (const win of this.trace.windows || []) {
        const wx = xOf(win.start);
        ctx.save();
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = "rgba(221, 169, 72, 0.75)";
        ctx.lineWidth = 1.1;
        ctx.beginPath();
        ctx.moveTo(wx, padT);
        ctx.lineTo(wx, ddTop + ddH);
        ctx.stroke();
        ctx.restore();
        ctx.fillStyle = "#dda948";
        ctx.textAlign = "left";
        ctx.fillText(win.label || "OOS", wx + 6, padT + 10);
      }

      // Draw benchmark overlays (subtle dashed silver)
      const benchStyles = ["rgba(255,255,255,0.34)", "rgba(255,255,255,0.22)", "rgba(201,151,56,0.42)"];
      visible.filter((s) => !s.primary).forEach((s, bi) => {
        ctx.save();
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = benchStyles[bi % benchStyles.length];
        ctx.lineWidth = 1.25;
        ctx.beginPath();
        s.equity.forEach((v, i) => {
          const x = xOf(i), y = yEq(v);
          if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        });
        ctx.stroke();
        ctx.restore();
      });

      // Draw primary equity curve in pure white
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 2.0;
      ctx.beginPath();
      prim.equity.forEach((v, i) => {
        const x = xOf(i), y = yEq(v);
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke();

      // Gold zenith dot on equity high up to barIdx
      let peakVal = -Infinity;
      let peakIdx = 0;
      for (let i = 0; i <= Math.min(barIdx, n - 1); i++) {
        if (prim.equity[i] > peakVal) {
          peakVal = prim.equity[i];
          peakIdx = i;
        }
      }
      ctx.fillStyle = "#dda948";
      ctx.beginPath();
      ctx.arc(xOf(peakIdx), yEq(peakVal), 3.6, 0, Math.PI * 2);
      ctx.fill();

      // Drawdown Tide sub-chart
      const ddArr = [];
      let pRun = prim.equity[0];
      let minDD = -0.05;
      for (let i = 0; i < n; i++) {
        if (prim.equity[i] > pRun) pRun = prim.equity[i];
        const dd = prim.equity[i] / pRun - 1;
        ddArr.push(dd);
        if (dd < minDD) minDD = dd;
      }
      const yDD = (d) => ddTop + (d / (minDD * 1.15)) * ddH;
      ctx.strokeStyle = "rgba(255,255,255,0.12)";
      ctx.beginPath();
      ctx.moveTo(padL, ddTop);
      ctx.lineTo(w - padR, ddTop);
      ctx.stroke();

      ctx.fillStyle = "rgba(201, 151, 56, 0.20)";
      ctx.beginPath();
      ctx.moveTo(xOf(0), ddTop);
      ddArr.forEach((d, i) => ctx.lineTo(xOf(i), yDD(d)));
      ctx.lineTo(xOf(n - 1), ddTop);
      ctx.closePath();
      ctx.fill();

      ctx.strokeStyle = "rgba(221, 169, 72, 0.78)";
      ctx.lineWidth = 1.25;
      ctx.beginPath();
      ddArr.forEach((d, i) => {
        if (i === 0) ctx.moveTo(xOf(i), yDD(d)); else ctx.lineTo(xOf(i), yDD(d));
      });
      ctx.stroke();

      ctx.textAlign = "right";
      ctx.fillStyle = "rgba(255,255,255,0.42)";
      ctx.fillText("0%", padL - 8, ddTop);
      ctx.fillText(`${(minDD * 100).toFixed(0)}%`, padL - 8, ddTop + ddH - 2);

      // Pure white vertical playhead
      const px = xOf(Math.min(barIdx, n - 1));
      ctx.strokeStyle = "rgba(255, 255, 255, 0.85)";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(px, padT);
      ctx.lineTo(px, ddTop + ddH);
      ctx.stroke();

      ctx.restore();
    }
  }

  global.AnalyticsView = AnalyticsView;
})(window);
