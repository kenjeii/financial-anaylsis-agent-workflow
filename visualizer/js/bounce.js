/**
 * js/bounce.js — Full-Stage Kinetic Multi-Chamber Regular-Polygon Bounce Arena
 * Strictly implements:
 *  - 1:1 regular polygons (2-asset twin, 4-9 asset 3 watch-dial chambers, 10+ or single grand polygon)
 *  - Pure solid quadratic Bezier walls with Hooke's law outward bow on impact
 *  - Pure flat solid circle balls with velocity-aligned volume-conserving squash & stretch + thin tapered trails
 *  - 4x physics sub-stepping, 420ms lead-ball steer cooldown, 170ms marble burst throttle, bounced-first eviction
 *  - Golden cross-chamber transfer arcs + interactive click-to-nudge & drag-and-flick bonus marbles
 */
(function (global) {
  "use strict";

  const WHITE = "#ffffff";
  const GOLD = "#c99738";
  const GOLD_BRIGHT = "#dda948";

  class BounceArena {
    constructor(canvas, audio, onAssetInspect) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.audio = audio;
      this.onAssetInspect = typeof onAssetInspect === "function" ? onAssetInspect : null;
      this.w = 0;
      this.h = 0;
      this.dpr = 1;
      this.trace = null;
      this.intelBySymbol = {};
      this.mode = "tri"; // twin | tri | single
      this.chambers = [];
      this.assetWallMap = {}; // symbol -> { chamberIdx, wallIdx }
      this.marbles = [];
      this.arcs = [];
      this.rings = [];
      this.floatingLabels = [];
      this.lastSteerMs = 0;
      this.lastMarbleMs = 0;
      this.zenithFlash = 0;
      this.dragState = null;
      this.MAX_MARBLES = 24;
      this._bindPointer();
      this.resize();
    }

    _bindPointer() {
      const getPos = (e) => {
        const rect = this.canvas.getBoundingClientRect();
        return { x: e.clientX - rect.left, y: e.clientY - rect.top };
      };
      this.canvas.addEventListener("pointerdown", (e) => {
        const p = getPos(e);
        const ch = this._chamberAt(p.x, p.y);
        if (!ch) return;
        this.dragState = { chamberIdx: ch.idx, x0: p.x, y0: p.y, x1: p.x, y1: p.y, t0: performance.now() };
      });
      this.canvas.addEventListener("pointermove", (e) => {
        if (!this.dragState) return;
        const p = getPos(e);
        this.dragState.x1 = p.x;
        this.dragState.y1 = p.y;
      });
      const finish = () => {
        if (!this.dragState) return;
        const ds = this.dragState;
        this.dragState = null;
        const ch = this.chambers[ds.chamberIdx];
        if (!ch) return;
        const dx = ds.x1 - ds.x0;
        const dy = ds.y1 - ds.y0;
        const dist = Math.hypot(dx, dy);
        if (dist < 14) {
          // Click inside chamber -> nudge its lead ball + inspect nearest asset wall's live MacroPulse intel
          const lead = ch.leads[0];
          if (lead) {
            const ang = Math.atan2(ds.y0 - lead.y, ds.x0 - lead.x);
            const spd = Math.max(190, Math.min(340, Math.hypot(lead.vx, lead.vy) + 95));
            lead.vx = Math.cos(ang) * spd;
            lead.vy = Math.sin(ang) * spd;
            this.rings.push({ x: lead.x, y: lead.y, r: lead.r, maxR: lead.r + 36, life: 0, maxLife: 0.42, gold: false });
          }
          this._emitNearestAssetInspect(ch, ds.x0, ds.y0);
        } else {
          // Drag-and-flick -> launch bonus marble
          const spd = Math.min(460, Math.max(200, dist * 3.1));
          const ang = Math.atan2(dy, dx);
          this._spawnMarble(ch.idx, ds.x0, ds.y0, Math.cos(ang) * spd, Math.sin(ang) * spd, true);
        }
      };
      this.canvas.addEventListener("pointerup", finish);
      this.canvas.addEventListener("pointercancel", finish);
    }

    _chamberAt(x, y) {
      for (const ch of this.chambers) {
        if (Math.hypot(x - ch.cx, y - ch.cy) <= ch.r * 1.04) return ch;
      }
      return null;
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
      if (this.trace) this._buildGeometry();
    }

    setTrace(trace) {
      this.trace = trace;
      this.intelBySymbol = this._indexIntel(trace);
      this.marbles = [];
      this.arcs = [];
      this.rings = [];
      this.floatingLabels = [];
      this.zenithFlash = 0;
      this._buildGeometry();
    }

    _indexIntel(trace) {
      const map = {};
      const intel = trace && trace.intel;
      if (!intel) return map;
      for (const h of intel.holdings || []) {
        const codes = (h.notices || []).map((n) => n.code);
        let badge = "";
        if (codes.some((c) => /BLOCK/i.test(c))) badge = `BLOCK ${Number(h.rvol_20d || 0).toFixed(1)}x`;
        else if (codes.some((c) => /COIL/i.test(c))) badge = "VCP COIL";
        else if (codes.length) badge = codes[0].split("_")[0];
        map[h.symbol] = { kind: "holding", data: h, badge, hot: codes.length > 0 };
      }
      for (const c of (intel.alpha && intel.alpha.candidates) || []) {
        const isStrong = c.verdict === "STRONG_MATCH";
        const badge = isStrong
          ? `SEC ${c.matched_count}/${c.total_characteristics}`
          : (c.anti_patterns && c.anti_patterns.length ? "TRAP" : "");
        if (!map[c.ticker]) {
          map[c.ticker] = { kind: "alpha", data: c, badge, hot: isStrong };
        } else if (isStrong && !map[c.ticker].badge) {
          map[c.ticker].badge = badge;
          map[c.ticker].hot = true;
        }
      }
      return map;
    }

    _emitNearestAssetInspect(ch, x, y) {
      if (!this.onAssetInspect) return;
      let bestW = null;
      let bestD = Infinity;
      for (const w of ch.walls) {
        if (!w.symbol) continue;
        const d = Math.hypot(x - w.mx, y - w.my);
        if (d < bestD) {
          bestD = d;
          bestW = w;
        }
      }
      if (!bestW) return;
      const info = this.intelBySymbol[bestW.symbol];
      if (!info) return;
      if (info.kind === "holding") {
        const h = info.data;
        const idio = h.decomp_5d && h.decomp_5d.idiosyncratic !== undefined ? `${h.decomp_5d.idiosyncratic >= 0 ? "+" : ""}${Number(h.decomp_5d.idiosyncratic).toFixed(2)}%` : "—";
        const iv = h.atm_iv_pct != null ? `ATM IV ${Number(h.atm_iv_pct).toFixed(1)}%` : h.trend_stage;
        const nStr = (h.notices || []).length ? ` · ⚡ ${h.notices[0].code}` : "";
        this.onAssetInspect(
          `${h.symbol} (${h.trend_stage}) · 5D ${h.ret_5d_pct >= 0 ? "+" : ""}${Number(h.ret_5d_pct || 0).toFixed(2)}% (Idio ${idio}) · RVOL ${Number(h.rvol_20d || 0).toFixed(2)}x · ${iv}${nStr}`,
          info.hot,
        );
      } else {
        const c = info.data;
        this.onAssetInspect(
          `${c.ticker} [${c.verdict} ${c.matched_count}/${c.total_characteristics}] · ${c.archetype_id} · EV/S ${c.ev_to_sales != null ? Number(c.ev_to_sales).toFixed(2) + "x" : "—"} · 20D Alpha ${c.resid_alpha_20d_pct >= 0 ? "+" : ""}${Number(c.resid_alpha_20d_pct || 0).toFixed(1)}%`,
          info.hot,
        );
      }
    }

    _buildGeometry() {
      const assets = (this.trace && this.trace.assets && this.trace.assets.length)
        ? this.trace.assets
        : [{ symbol: "EQUITY", group: "Growth" }];
      const layoutMeta = (this.trace && this.trace.meta && this.trace.meta.arenaLayout) || "auto";
      const n = assets.length;
      const w = this.w;
      const h = this.h;
      const hasVeto = Boolean(this.trace && this.trace.intel && this.trace.intel.macro && (this.trace.intel.macro.vetoes || []).length);
      const topSafe = hasVeto ? 92 : 74;
      const botSafe = 68;
      const availH = Math.max(180, h - topSafe - botSafe);
      const midY = topSafe + availH * 0.5;

      this.chambers = [];
      this.assetWallMap = {};

      if (layoutMeta === "single" || n >= 10) {
        this.mode = "single";
        const R = Math.max(96, Math.min(availH / 2 - 22, w / 2 - 72));
        const sides = Math.max(8, n);
        const ch = this._makeChamber(0, "CONSTELLATION", w * 0.5, midY, R, sides, assets, 2);
        this.chambers.push(ch);
      } else if (n <= 2) {
        this.mode = "twin";
        const R = Math.max(76, Math.min(availH * 0.42, w * 0.21));
        const gap = Math.min(w * 0.24, R * 1.48);
        const leftAssets = [assets[0]];
        const rightAssets = [assets[1] || assets[0]];
        this.chambers.push(this._makeChamber(0, leftAssets[0].group || "LEFT", w * 0.5 - gap, midY, R, 6, leftAssets, 1));
        this.chambers.push(this._makeChamber(1, rightAssets[0].group || "RIGHT", w * 0.5 + gap, midY, R, 6, rightAssets, 1));
      } else {
        this.mode = "tri";
        // Group into 3 watch-dial chambers: Growth · Sanctuary · Macro (center elevated)
        const buckets = { Growth: [], Sanctuary: [], Macro: [] };
        for (const a of assets) {
          const g = String(a.group || "Growth");
          if (/sanct|safe|cash|gold|bond|def/i.test(g)) buckets.Sanctuary.push(a);
          else if (/macro|crypto|fin|alt|rate/i.test(g)) buckets.Macro.push(a);
          else buckets.Growth.push(a);
        }
        // Rebalance empty buckets if custom group names were supplied
        const ordered = [
          ["Growth", buckets.Growth],
          ["Sanctuary", buckets.Sanctuary],
          ["Macro", buckets.Macro],
        ];
        for (const [, list] of ordered) {
          if (list.length === 0) {
            const donor = ordered.reduce((best, cur) => (cur[1].length > best[1].length ? cur : best), ordered[0]);
            if (donor[1].length > 1) list.push(donor[1].pop());
          }
        }
        const R = Math.max(66, Math.min(availH * 0.37, w * 0.145));
        const spreadX = Math.min(w * 0.31, R * 2.55);
        const specs = [
          { title: "GROWTH", cx: w * 0.5 - spreadX, cy: midY + 12, assets: ordered[0][1] },
          { title: "SANCTUARY", cx: w * 0.5, cy: midY - 18, assets: ordered[1][1] },
          { title: "MACRO", cx: w * 0.5 + spreadX, cy: midY + 12, assets: ordered[2][1] },
        ];
        specs.forEach((sp, idx) => {
          const sides = Math.max(6, sp.assets.length * 2);
          this.chambers.push(this._makeChamber(idx, sp.title, sp.cx, sp.cy, R, sides, sp.assets, 1));
        });
      }
    }

    _makeChamber(idx, title, cx, cy, r, sides, assets, leadCount) {
      const verts = [];
      const startAng = -Math.PI / 2 - Math.PI / sides;
      for (let i = 0; i < sides; i++) {
        const a = startAng + (i * Math.PI * 2) / sides;
        verts.push({ x: cx + Math.cos(a) * r, y: cy + Math.sin(a) * r });
      }
      const walls = [];
      for (let i = 0; i < sides; i++) {
        const p0 = verts[i];
        const p1 = verts[(i + 1) % sides];
        const mx = (p0.x + p1.x) * 0.5;
        const my = (p0.y + p1.y) * 0.5;
        const dx = p1.x - p0.x;
        const dy = p1.y - p0.y;
        const len = Math.hypot(dx, dy) || 1;
        // Outward normal pointing away from chamber center
        let nx = dy / len;
        let ny = -dx / len;
        if (nx * (mx - cx) + ny * (my - cy) < 0) {
          nx = -nx;
          ny = -ny;
        }
        walls.push({
          idx: i, p0, p1, mx, my, nx, ny, len,
          symbol: null,
          deflect: 0,
          deflectV: 0,
          flash: 0,
          flashGold: false,
        });
      }

      // Space asset tickers evenly around perimeter walls
      assets.forEach((a, k) => {
        const wIdx = Math.floor((k * sides) / Math.max(1, assets.length)) % sides;
        walls[wIdx].symbol = a.symbol;
        this.assetWallMap[a.symbol] = { chamberIdx: idx, wallIdx: wIdx };
      });

      const leads = [];
      for (let k = 0; k < leadCount; k++) {
        const ang = 0.65 + k * 2.4 + idx * 0.8;
        const spd = 165 + idx * 14;
        leads.push({
          x: cx + (k === 0 ? -12 : 14),
          y: cy + (k === 0 ? -8 : 10),
          vx: Math.cos(ang) * spd,
          vy: Math.sin(ang) * spd,
          r: this.mode === "single" ? 7.5 : 6.5,
          squash: 1,
          squashV: 0,
          trail: [],
          gold: false,
        });
      }

      return { idx, title, cx, cy, r, sides, walls, leads, assets };
    }

    onBarAdvance(barIdx, trace, tradesAtBar, isNewZenith) {
      if (!this.chambers.length) return;
      const now = performance.now();
      if (isNewZenith) this.zenithFlash = 1.0;

      if (!tradesAtBar || !tradesAtBar.length) return;

      const buys = tradesAtBar.filter((t) => t.side === "BUY");
      const sells = tradesAtBar.filter((t) => t.side === "SELL");

      // Cross-chamber golden transfer arcs
      if (sells.length && buys.length) {
        const maxArcs = Math.min(3, Math.max(sells.length, buys.length));
        for (let k = 0; k < maxArcs; k++) {
          const s = sells[k % sells.length];
          const b = buys[k % buys.length];
          const sm = this.assetWallMap[s.symbol];
          const bm = this.assetWallMap[b.symbol];
          if (sm && bm && (sm.chamberIdx !== bm.chamberIdx || sm.wallIdx !== bm.wallIdx)) {
            const wFrom = this.chambers[sm.chamberIdx].walls[sm.wallIdx];
            const wTo = this.chambers[bm.chamberIdx].walls[bm.wallIdx];
            this.arcs.push({
              x0: wFrom.mx, y0: wFrom.my,
              x1: wTo.mx, y1: wTo.my,
              life: 0, maxLife: 0.95,
              label: `${s.symbol} → ${b.symbol}`,
            });
          }
        }
      }

      // Flash walls + throttled lead-ball steering + throttled rebalance marble launch
      const canSteer = now - this.lastSteerMs >= 420;
      const canMarble = now - this.lastMarbleMs >= 170;
      let steered = false;
      let marbled = false;

      for (const tr of tradesAtBar.slice(0, 4)) {
        const loc = this.assetWallMap[tr.symbol];
        if (!loc) continue;
        const ch = this.chambers[loc.chamberIdx];
        const wall = ch.walls[loc.wallIdx];
        wall.flash = 1.0;
        wall.flashGold = true;
        wall.deflectV += 85;
        this.rings.push({ x: wall.mx, y: wall.my, r: 4, maxR: 34, life: 0, maxLife: 0.55, gold: true });

        // Deduplicated floating label per chamber (suppressed at top in single-polygon mode)
        if (!(this.mode === "single" && wall.my < ch.cy - ch.r * 0.55)) {
          this._pushChamberLabel(ch.idx, wall.mx, wall.my - 10, `${tr.side} ${tr.symbol}`, tr.side === "BUY");
        }

        if (canSteer && !steered && ch.leads.length) {
          const lead = ch.leads[tr.side === "BUY" ? 0 : ch.leads.length - 1];
          const ang = Math.atan2(wall.my - lead.y, wall.mx - lead.x);
          const spd = Math.max(210, Math.min(310, Math.hypot(lead.vx, lead.vy) + 40));
          lead.vx = Math.cos(ang) * spd;
          lead.vy = Math.sin(ang) * spd;
          steered = true;
        }
        if (canMarble && !marbled) {
          const ang = Math.atan2(wall.my - ch.cy, wall.mx - ch.cx);
          const spd = 285 + Math.random() * 80;
          this._spawnMarble(ch.idx, ch.cx, ch.cy, Math.cos(ang) * spd, Math.sin(ang) * spd, true);
          marbled = true;
        }
      }
      if (steered) this.lastSteerMs = now;
      if (marbled) this.lastMarbleMs = now;
    }

    _pushChamberLabel(chamberIdx, x, y, text, isGold) {
      // Deduplicate: replace existing label for same chamber
      this.floatingLabels = this.floatingLabels.filter((l) => l.chamberIdx !== chamberIdx);
      this.floatingLabels.push({ chamberIdx, x, y, text, isGold, life: 0, maxLife: 1.3 });
    }

    _spawnMarble(chamberIdx, x, y, vx, vy, gold) {
      if (this.marbles.length >= this.MAX_MARBLES) {
        // Prefer evicting a marble that has already bounced
        const idx = this.marbles.findIndex((m) => m.bounces > 0);
        this.marbles.splice(idx >= 0 ? idx : 0, 1);
      }
      this.marbles.push({
        chamberIdx, x, y, vx, vy, r: 4.1,
        gold: Boolean(gold),
        bounces: 0,
        life: 0, maxLife: 4.2,
        squash: 1, squashV: 0,
        trail: [],
      });
    }

    _stepBallInChamber(ball, ch, subDt, isLead) {
      ball.x += ball.vx * subDt;
      ball.y += ball.vy * subDt;

      // Gentle speed floor for lead balls so motion stays serene and continuous
      const spd = Math.hypot(ball.vx, ball.vy);
      if (isLead) {
        const minSpd = 125;
        const maxSpd = 320;
        if (spd > maxSpd) {
          ball.vx *= 1 - 1.6 * subDt;
          ball.vy *= 1 - 1.6 * subDt;
        } else if (spd < minSpd && spd > 1e-4) {
          const k = (minSpd / spd - 1) * 2.2 * subDt + 1;
          ball.vx *= k;
          ball.vy *= k;
        }
      } else {
        ball.vx *= Math.pow(0.92, subDt);
        ball.vy *= Math.pow(0.92, subDt);
      }

      // Check collision against each polygon wall (inward half-plane test)
      for (const wall of ch.walls) {
        const distOut = (ball.x - wall.p0.x) * wall.nx + (ball.y - wall.p0.y) * wall.ny;
        const pen = distOut + ball.r;
        if (pen > 0) {
          ball.x -= wall.nx * pen;
          ball.y -= wall.ny * pen;
          const vn = ball.vx * wall.nx + ball.vy * wall.ny;
          if (vn > 0) {
            const rest = isLead ? 0.99 : 0.93;
            ball.vx -= (1 + rest) * vn * wall.nx;
            ball.vy -= (1 + rest) * vn * wall.ny;
            const impact = Math.min(1, vn / 280);
            wall.deflectV += 140 + impact * 220;
            wall.flash = Math.max(wall.flash, 0.55 + impact * 0.45);
            if (ball.gold) wall.flashGold = true;
            ball.squash = 1 + 0.34 * impact;
            ball.squashV = -2.2;
            if (!isLead) ball.bounces++;

            this.rings.push({
              x: ball.x + wall.nx * ball.r * 0.5,
              y: ball.y + wall.ny * ball.r * 0.5,
              r: 3, maxR: 22 + impact * 22,
              life: 0, maxLife: 0.42,
              gold: Boolean(ball.gold || wall.flashGold),
            });

            if (this.audio) {
              const pan = (ball.x / Math.max(1, this.w)) * 2 - 1;
              this.audio.playBounce({
                pan,
                intensity: impact,
                gold: Boolean(ball.gold || wall.flashGold),
                pitchScale: isLead ? 0.95 + ch.idx * 0.12 : 1.18,
              });
            }
          }
        }
      }

      // Spring-relax squash & stretch back to 1.0
      ball.squashV += (-160 * (ball.squash - 1) - 16 * ball.squashV) * subDt;
      ball.squash = Math.max(0.76, Math.min(1.38, ball.squash + ball.squashV * subDt));
    }

    updateAndDraw(dt, activeWeights) {
      const clampedDt = Math.min(dt, 0.04);
      const subSteps = 4;
      const subDt = clampedDt / subSteps;

      // 1. Physics sub-stepping (4x prevents tunneling)
      for (let s = 0; s < subSteps; s++) {
        for (const ch of this.chambers) {
          for (const wall of ch.walls) {
            // Hooke's law outward bow spring
            wall.deflectV += (-320 * wall.deflect - 14 * wall.deflectV) * subDt;
            wall.deflect += wall.deflectV * subDt;
            wall.deflect = Math.max(-14, Math.min(26, wall.deflect));
            wall.flash = Math.max(0, wall.flash - 2.1 * subDt);
            if (wall.flash <= 0.01) wall.flashGold = false;
          }
          for (const lead of ch.leads) {
            this._stepBallInChamber(lead, ch, subDt, true);
          }
        }
        for (let i = this.marbles.length - 1; i >= 0; i--) {
          const m = this.marbles[i];
          m.life += subDt;
          const ch = this.chambers[m.chamberIdx];
          if (!ch || m.life >= m.maxLife) {
            this.marbles.splice(i, 1);
            continue;
          }
          this._stepBallInChamber(m, ch, subDt, false);
        }
      }

      // Record tapered trails once per visual frame
      for (const ch of this.chambers) {
        for (const lead of ch.leads) {
          lead.trail.push({ x: lead.x, y: lead.y });
          if (lead.trail.length > 22) lead.trail.shift();
        }
      }
      for (const m of this.marbles) {
        m.trail.push({ x: m.x, y: m.y });
        if (m.trail.length > 14) m.trail.shift();
      }

      this.zenithFlash = Math.max(0, this.zenithFlash - clampedDt * 1.1);

      // 2. Render pure-line / pure-ball kinetic art
      const ctx = this.ctx;
      ctx.save();
      ctx.scale(this.dpr, this.dpr);
      ctx.clearRect(0, 0, this.w, this.h);

      // Faint dashed bridge lines between chamber centers in multi-chamber mode
      if (this.chambers.length > 1) {
        ctx.save();
        ctx.setLineDash([3, 6]);
        ctx.strokeStyle = "rgba(255, 255, 255, 0.12)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        for (let i = 0; i < this.chambers.length - 1; i++) {
          ctx.moveTo(this.chambers[i].cx, this.chambers[i].cy);
          ctx.lineTo(this.chambers[i + 1].cx, this.chambers[i + 1].cy);
        }
        ctx.stroke();
        ctx.restore();
      }

      // Draw each regular polygon chamber
      for (const ch of this.chambers) {
        // Subtle zenith gleam ring on equity highs
        if (this.zenithFlash > 0.02) {
          ctx.strokeStyle = `rgba(221, 169, 72, ${(0.28 * this.zenithFlash).toFixed(3)})`;
          ctx.lineWidth = 1.2;
          ctx.beginPath();
          ctx.arc(ch.cx, ch.cy, ch.r + 10 + (1 - this.zenithFlash) * 14, 0, Math.PI * 2);
          ctx.stroke();
        }

        // Walls as crisp solid quadratic Bezier curves bowing outward on impact
        for (const wall of ch.walls) {
          const cxCtrl = wall.mx + wall.nx * wall.deflect * 1.45;
          const cyCtrl = wall.my + wall.ny * wall.deflect * 1.45;
          const weightVal = wall.symbol && activeWeights ? (activeWeights[wall.symbol] || 0) : 0;
          const baseWidth = wall.symbol ? 1.2 + Math.min(2.0, weightVal * 6.5) : 1.05;
          const flash = wall.flash;
          ctx.lineWidth = Math.min(3.2, baseWidth + flash * 1.2);
          if (wall.flashGold && flash > 0.05) {
            ctx.strokeStyle = `rgba(221, 169, 72, ${(0.45 + 0.55 * flash).toFixed(3)})`;
          } else {
            const alpha = wall.symbol ? 0.52 + Math.min(0.45, weightVal * 1.6) + flash * 0.35 : 0.24 + flash * 0.45;
            ctx.strokeStyle = `rgba(255, 255, 255, ${Math.min(1, alpha).toFixed(3)})`;
          }
          ctx.beginPath();
          ctx.moveTo(wall.p0.x, wall.p0.y);
          ctx.quadraticCurveTo(cxCtrl, cyCtrl, wall.p1.x, wall.p1.y);
          ctx.stroke();

          // Perimeter asset ticker label + live MacroPulse tactical / SEC badge
          if (wall.symbol) {
            const info = this.intelBySymbol[wall.symbol];
            const pad = this.mode === "single" ? 22 : 19;
            const lx = wall.mx + wall.nx * (pad + Math.max(0, wall.deflect * 0.5));
            const ly = wall.my + wall.ny * (pad + Math.max(0, wall.deflect * 0.5));
            ctx.font = "500 10.5px 'Inter', system-ui, sans-serif";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            ctx.fillStyle = (wall.flashGold && flash > 0.1) || (info && info.hot)
              ? GOLD_BRIGHT
              : `rgba(255, 255, 255, ${(0.58 + Math.min(0.42, weightVal * 2.2)).toFixed(3)})`;
            const pctStr = activeWeights && activeWeights[wall.symbol] !== undefined
              ? ` ${(activeWeights[wall.symbol] * 100).toFixed(0)}%`
              : "";
            ctx.fillText(`${wall.symbol}${pctStr}`, lx, ly);
            if (info && info.badge) {
              ctx.font = "600 8.5px 'JetBrains Mono', monospace";
              ctx.fillStyle = info.hot ? GOLD_BRIGHT : "rgba(255, 255, 255, 0.44)";
              ctx.fillText(info.badge, lx, ly + 11.5);
            }
          }
        }

        // Subtle chamber title beneath watch-dial
        if (this.mode !== "single") {
          ctx.font = "500 10px 'Inter', system-ui, sans-serif";
          ctx.textAlign = "center";
          ctx.fillStyle = "rgba(255, 255, 255, 0.38)";
          ctx.fillText(ch.title, ch.cx, ch.cy + ch.r + 34);
        }

        // Draw lead balls
        for (const lead of ch.leads) {
          this._drawBall(ctx, lead, WHITE);
        }
      }

      // Draw rebalance / bonus marbles
      for (const m of this.marbles) {
        const fade = Math.min(1, (m.maxLife - m.life) / 0.7);
        this._drawBall(ctx, m, m.gold ? GOLD_BRIGHT : WHITE, fade);
      }

      // Draw crisp golden cross-chamber transfer arcs
      for (let i = this.arcs.length - 1; i >= 0; i--) {
        const a = this.arcs[i];
        a.life += clampedDt;
        if (a.life >= a.maxLife) {
          this.arcs.splice(i, 1);
          continue;
        }
        const t = a.life / a.maxLife;
        const alpha = Math.sin(Math.PI * t);
        const mx = (a.x0 + a.x1) * 0.5;
        const my = Math.min(a.y0, a.y1) - 46;
        ctx.strokeStyle = `rgba(221, 169, 72, ${(0.85 * alpha).toFixed(3)})`;
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.moveTo(a.x0, a.y0);
        ctx.quadraticCurveTo(mx, my, a.x1, a.y1);
        ctx.stroke();

        // Traveling golden bead along arc
        const u = Math.min(1, t * 1.15);
        const bx = (1 - u) * (1 - u) * a.x0 + 2 * (1 - u) * u * mx + u * u * a.x1;
        const by = (1 - u) * (1 - u) * a.y0 + 2 * (1 - u) * u * my + u * u * a.y1;
        ctx.fillStyle = GOLD_BRIGHT;
        ctx.beginPath();
        ctx.arc(bx, by, 3.2, 0, Math.PI * 2);
        ctx.fill();
      }

      // Draw crisp impact shockwave rings
      for (let i = this.rings.length - 1; i >= 0; i--) {
        const rg = this.rings[i];
        rg.life += clampedDt;
        if (rg.life >= rg.maxLife) {
          this.rings.splice(i, 1);
          continue;
        }
        const p = rg.life / rg.maxLife;
        const rad = rg.r + (rg.maxR - rg.r) * (1 - Math.pow(1 - p, 2));
        ctx.strokeStyle = rg.gold
          ? `rgba(201, 151, 56, ${(0.75 * (1 - p)).toFixed(3)})`
          : `rgba(255, 255, 255, ${(0.45 * (1 - p)).toFixed(3)})`;
        ctx.lineWidth = 1.1;
        ctx.beginPath();
        ctx.arc(rg.x, rg.y, rad, 0, Math.PI * 2);
        ctx.stroke();
      }

      // Draw deduplicated floating labels
      for (let i = this.floatingLabels.length - 1; i >= 0; i--) {
        const fl = this.floatingLabels[i];
        fl.life += clampedDt;
        if (fl.life >= fl.maxLife) {
          this.floatingLabels.splice(i, 1);
          continue;
        }
        const p = fl.life / fl.maxLife;
        ctx.font = "600 10px 'Inter', system-ui, sans-serif";
        ctx.textAlign = "center";
        ctx.fillStyle = fl.isGold
          ? `rgba(221, 169, 72, ${(1 - p).toFixed(3)})`
          : `rgba(255, 255, 255, ${(0.82 * (1 - p)).toFixed(3)})`;
        ctx.fillText(fl.text, fl.x, fl.y - p * 18);
      }

      // Drag-and-flick aim line
      if (this.dragState) {
        ctx.save();
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = "rgba(221, 169, 72, 0.7)";
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        ctx.moveTo(this.dragState.x0, this.dragState.y0);
        ctx.lineTo(this.dragState.x1, this.dragState.y1);
        ctx.stroke();
        ctx.restore();
      }

      ctx.restore();
    }

    _drawBall(ctx, ball, color, alpha = 1) {
      // Thin tapered line trail
      if (ball.trail.length > 2) {
        for (let i = 1; i < ball.trail.length; i++) {
          const p0 = ball.trail[i - 1];
          const p1 = ball.trail[i];
          const frac = i / ball.trail.length;
          ctx.strokeStyle = color === GOLD_BRIGHT
            ? `rgba(221, 169, 72, ${(0.42 * frac * alpha).toFixed(3)})`
            : `rgba(255, 255, 255, ${(0.34 * frac * alpha).toFixed(3)})`;
          ctx.lineWidth = Math.max(0.6, frac * ball.r * 0.55);
          ctx.beginPath();
          ctx.moveTo(p0.x, p0.y);
          ctx.lineTo(p1.x, p1.y);
          ctx.stroke();
        }
      }

      // Pure flat solid circle with velocity-aligned volume-conserving squash & stretch
      const ang = Math.atan2(ball.vy, ball.vx);
      const s = ball.squash || 1;
      ctx.save();
      ctx.translate(ball.x, ball.y);
      ctx.rotate(ang);
      ctx.scale(s, 1 / s);
      ctx.globalAlpha = alpha;
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.arc(0, 0, ball.r, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }
  }

  global.BounceArena = BounceArena;
})(window);
