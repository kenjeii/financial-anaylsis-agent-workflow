/**
 * js/garden.js — Full-Stage Breathing Asset Orbs View
 * Pure white orbs sized by live portfolio weight with gentle breathing rhythm
 * and metallic antique-gold capital-flow particles on rebalances.
 */
(function (global) {
  "use strict";

  class GardenView {
    constructor(canvas) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.w = 0;
      this.h = 0;
      this.dpr = 1;
      this.trace = null;
      this.orbs = [];
      this.particles = [];
      this.time = 0;
      this.resize();
    }

    resize() {
      const parent = this.canvas.parentElement;
      this.dpr = Math.min(window.devicePixelRatio || 1, 2);
      this.w = parent ? parent.clientWidth : window.innerWidth;
      this.h = parent ? parent.clientHeight : window.innerHeight;
      this.canvas.width = Math.max(1, Math.floor(this.w * this.dpr));
      this.canvas.height = Math.max(1, Math.floor(this.h * this.dpr));
      this.canvas.style.width = this.w + "px";
      this.canvas.style.height = this.h + "px";
      if (this.trace) this._layoutOrbs();
    }

    setTrace(trace) {
      this.trace = trace;
      this.intelBySymbol = {};
      const intel = trace && trace.intel;
      if (intel) {
        for (const h of intel.holdings || []) {
          const idio = h.decomp_5d && h.decomp_5d.idiosyncratic;
          const hot = (h.notices || []).length > 0;
          this.intelBySymbol[h.symbol] = {
            sub: idio != null ? `IDIO ${idio >= 0 ? "+" : ""}${Number(idio).toFixed(1)}%` : (h.trend_stage || ""),
            hot,
          };
        }
        for (const c of (intel.alpha && intel.alpha.candidates) || []) {
          if (!this.intelBySymbol[c.ticker]) {
            this.intelBySymbol[c.ticker] = {
              sub: c.verdict === "STRONG_MATCH" ? `SEC ${c.matched_count}/${c.total_characteristics}` : c.verdict,
              hot: c.verdict === "STRONG_MATCH",
            };
          }
        }
      }
      this.particles = [];
      this._layoutOrbs();
    }

    _layoutOrbs() {
      const assets = (this.trace && this.trace.assets) || [];
      const n = assets.length || 1;
      const topSafe = 86;
      const botSafe = 74;
      const availH = Math.max(180, this.h - topSafe - botSafe);
      const cx = this.w * 0.5;
      const cy = topSafe + availH * 0.5;
      const ringR = Math.min(this.w * 0.34, availH * 0.36);

      this.orbs = assets.map((a, i) => {
        let x, y;
        if (n <= 2) {
          x = cx + (i === 0 ? -ringR * 0.72 : ringR * 0.72);
          y = cy;
        } else {
          const ang = -Math.PI / 2 + (i * Math.PI * 2) / n;
          x = cx + Math.cos(ang) * ringR;
          y = cy + Math.sin(ang) * ringR;
        }
        return {
          symbol: a.symbol,
          group: a.group || "",
          x, y,
          weight: 1 / n,
          targetWeight: 1 / n,
          phase: i * 0.9,
          flash: 0,
        };
      });
    }

    onRebalance(tradesAtBar) {
      if (!tradesAtBar || !tradesAtBar.length) return;
      const bySym = Object.fromEntries(this.orbs.map((o) => [o.symbol, o]));
      const sells = tradesAtBar.filter((t) => t.side === "SELL" && bySym[t.symbol]);
      const buys = tradesAtBar.filter((t) => t.side === "BUY" && bySym[t.symbol]);

      for (const b of buys) {
        bySym[b.symbol].flash = 1.0;
      }
      if (!sells.length || !buys.length) return;
      for (let k = 0; k < Math.min(18, buys.length * 4); k++) {
        const s = bySym[sells[k % sells.length].symbol];
        const b = bySym[buys[k % buys.length].symbol];
        if (!s || !b || s === b) continue;
        this.particles.push({
          x0: s.x, y0: s.y,
          x1: b.x, y1: b.y,
          ctrlX: (s.x + b.x) * 0.5 + (Math.random() - 0.5) * 65,
          ctrlY: (s.y + b.y) * 0.5 + (Math.random() - 0.5) * 65,
          life: 0,
          maxLife: 0.75 + Math.random() * 0.45,
          size: 2.0 + Math.random() * 1.6,
        });
      }
    }

    updateAndDraw(dt, activeWeights) {
      this.time += dt;
      const ctx = this.ctx;
      ctx.save();
      ctx.scale(this.dpr, this.dpr);
      ctx.clearRect(0, 0, this.w, this.h);

      const maxOrbR = Math.min(this.w, this.h) * (this.orbs.length >= 10 ? 0.085 : 0.125);
      const minOrbR = 22;

      // Subtle constellation ring connecting orbs
      if (this.orbs.length > 2) {
        ctx.strokeStyle = "rgba(255, 255, 255, 0.08)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        this.orbs.forEach((o, i) => {
          if (i === 0) ctx.moveTo(o.x, o.y);
          else ctx.lineTo(o.x, o.y);
        });
        ctx.closePath();
        ctx.stroke();
      }

      // Draw capital-flow golden particles
      for (let i = this.particles.length - 1; i >= 0; i--) {
        const pt = this.particles[i];
        pt.life += dt;
        if (pt.life >= pt.maxLife) {
          this.particles.splice(i, 1);
          continue;
        }
        const u = pt.life / pt.maxLife;
        const x = (1 - u) * (1 - u) * pt.x0 + 2 * (1 - u) * u * pt.ctrlX + u * u * pt.x1;
        const y = (1 - u) * (1 - u) * pt.y0 + 2 * (1 - u) * u * pt.ctrlY + u * u * pt.y1;
        const a = Math.sin(Math.PI * u);
        ctx.fillStyle = `rgba(221, 169, 72, ${(0.9 * a).toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(x, y, pt.size, 0, Math.PI * 2);
        ctx.fill();
      }

      // Draw breathing asset orbs
      for (const orb of this.orbs) {
        if (activeWeights && activeWeights[orb.symbol] !== undefined) {
          orb.targetWeight = activeWeights[orb.symbol];
        }
        orb.weight += (orb.targetWeight - orb.weight) * Math.min(1, dt * 6);
        orb.flash = Math.max(0, orb.flash - dt * 1.4);

        const breath = 1 + 0.032 * Math.sin(this.time * 1.6 + orb.phase);
        const r = (minOrbR + Math.sqrt(Math.max(0, orb.weight)) * (maxOrbR - minOrbR) * 1.65) * breath;

        const info = this.intelBySymbol && this.intelBySymbol[orb.symbol];

        // Crisp dotted antique-gold tactical halo for live alerted / STRONG_MATCH orbs
        if (info && info.hot) {
          ctx.save();
          ctx.setLineDash([3, 4]);
          ctx.strokeStyle = "rgba(221, 169, 72, 0.72)";
          ctx.lineWidth = 1.1;
          ctx.beginPath();
          ctx.arc(orb.x, orb.y, r + 6, 0, Math.PI * 2);
          ctx.stroke();
          ctx.restore();
        }

        // Crisp pure-white outer breathing ring (gold highlight on buy rebalance)
        ctx.strokeStyle = orb.flash > 0.05
          ? `rgba(221, 169, 72, ${(0.55 + 0.45 * orb.flash).toFixed(3)})`
          : (info && info.hot ? "rgba(221, 169, 72, 0.85)" : "rgba(255, 255, 255, 0.72)");
        ctx.lineWidth = orb.flash > 0.05 ? 2.2 : 1.3;
        ctx.beginPath();
        ctx.arc(orb.x, orb.y, r, 0, Math.PI * 2);
        ctx.stroke();

        // Translucent noir interior fill
        ctx.fillStyle = orb.flash > 0.05
          ? `rgba(201, 151, 56, ${(0.12 * orb.flash).toFixed(3)})`
          : "rgba(255, 255, 255, 0.05)";
        ctx.fill();

        // Pure white center pip
        ctx.fillStyle = "#ffffff";
        ctx.beginPath();
        ctx.arc(orb.x, orb.y, 2.2, 0, Math.PI * 2);
        ctx.fill();

        // Typography
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillStyle = "#ffffff";
        ctx.font = "600 12px 'Inter', system-ui, sans-serif";
        ctx.fillText(orb.symbol, orb.x, orb.y - 10);
        ctx.fillStyle = orb.flash > 0.05 || (info && info.hot) ? "#dda948" : "rgba(255, 255, 255, 0.65)";
        ctx.font = "500 10.5px 'JetBrains Mono', monospace";
        ctx.fillText(`${(orb.weight * 100).toFixed(1)}%`, orb.x, orb.y + 8);
        const footerTxt = (info && info.sub) ? info.sub : (orb.group ? orb.group.toUpperCase() : "");
        if (footerTxt) {
          ctx.fillStyle = info && info.hot ? "rgba(221, 169, 72, 0.85)" : "rgba(255, 255, 255, 0.36)";
          ctx.font = "500 9px 'JetBrains Mono', monospace";
          ctx.fillText(footerTxt, orb.x, orb.y + r + 14);
        }
      }

      ctx.restore();
    }
  }

  global.GardenView = GardenView;
})(window);
