/**
 * js/sky.js — Deep Space Void Background
 * Pitch-black void (#000000) + subtle radial midnight cosmic gradient
 * (#0b0d14 -> #040508 -> #000000), whisper-faint diagonal dust veil,
 * 3-tier drifting starfield with crisp 4-point cross-sparkle stars,
 * and occasional silent shooting stars.
 */
(function (global) {
  "use strict";

  class DeepSpaceSky {
    constructor(canvas) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.w = 0;
      this.h = 0;
      this.dpr = 1;
      this.stars = [];
      this.shooters = [];
      this.nextShooter = 5.5 + Math.random() * 7;
      this.time = 0;
      this.resize();
    }

    resize() {
      this.dpr = Math.min(window.devicePixelRatio || 1, 2);
      this.w = window.innerWidth;
      this.h = window.innerHeight;
      this.canvas.width = Math.floor(this.w * this.dpr);
      this.canvas.height = Math.floor(this.h * this.dpr);
      this.canvas.style.width = this.w + "px";
      this.canvas.style.height = this.h + "px";
      this._seedStars();
    }

    _seedStars() {
      const area = this.w * this.h;
      const count = Math.max(90, Math.min(240, Math.floor(area / 7800)));
      this.stars = [];
      for (let i = 0; i < count; i++) {
        const tier = i % 15 === 0 ? 2 : i % 4 === 0 ? 1 : 0;
        this.stars.push({
          x: Math.random() * this.w,
          y: Math.random() * this.h,
          tier,
          r: tier === 2 ? 1.55 : tier === 1 ? 1.05 : 0.65,
          vx: (tier + 1) * 1.6,
          vy: (tier + 1) * 0.45,
          alpha: tier === 2 ? 0.82 : tier === 1 ? 0.52 : 0.28,
          phase: Math.random() * Math.PI * 2,
          twinkleSpeed: 0.7 + Math.random() * 1.4,
          sparkle: tier === 2 && Math.random() < 0.72,
          goldTint: tier === 2 && Math.random() < 0.16,
        });
      }
    }

    updateAndDraw(dt) {
      this.time += dt;
      const ctx = this.ctx;
      const w = this.w;
      const h = this.h;

      ctx.save();
      ctx.scale(this.dpr, this.dpr);

      // 1. Pitch-black void + subtle radial midnight cosmic gradient
      const bg = ctx.createRadialGradient(w * 0.5, h * 0.42, 0, w * 0.5, h * 0.5, Math.max(w, h) * 0.78);
      bg.addColorStop(0, "#0b0d14");
      bg.addColorStop(0.52, "#040508");
      bg.addColorStop(1, "#000000");
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, w, h);

      // 2. Whisper-faint diagonal cosmic dust veil
      ctx.save();
      ctx.translate(w * 0.5, h * 0.5);
      ctx.rotate(-0.42);
      const veil = ctx.createLinearGradient(0, -h * 0.35, 0, h * 0.35);
      veil.addColorStop(0, "rgba(255, 255, 255, 0)");
      veil.addColorStop(0.48, "rgba(255, 255, 255, 0.016)");
      veil.addColorStop(0.52, "rgba(201, 151, 56, 0.012)");
      veil.addColorStop(1, "rgba(255, 255, 255, 0)");
      ctx.fillStyle = veil;
      ctx.fillRect(-w, -h * 0.35, w * 2, h * 0.7);
      ctx.restore();

      // 3. 3-tier drifting starfield with crisp 4-point cross-sparkle stars
      for (const s of this.stars) {
        s.x += s.vx * dt;
        s.y += s.vy * dt;
        if (s.x > w + 6) s.x = -6;
        if (s.y > h + 6) s.y = -6;
        const tw = 0.72 + 0.28 * Math.sin(this.time * s.twinkleSpeed + s.phase);
        const a = s.alpha * tw;
        const color = s.goldTint ? `rgba(221, 169, 72, ${a.toFixed(3)})` : `rgba(255, 255, 255, ${a.toFixed(3)})`;
        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
        ctx.fill();

        if (s.sparkle) {
          const arm = 4.5 + 2.2 * tw;
          ctx.strokeStyle = color;
          ctx.lineWidth = 0.75;
          ctx.beginPath();
          ctx.moveTo(s.x - arm, s.y);
          ctx.lineTo(s.x + arm, s.y);
          ctx.moveTo(s.x, s.y - arm);
          ctx.lineTo(s.x, s.y + arm);
          ctx.stroke();
        }
      }

      // 4. Occasional silent shooting stars
      this.nextShooter -= dt;
      if (this.nextShooter <= 0) {
        this.nextShooter = 7.5 + Math.random() * 11;
        this.shooters.push({
          x: Math.random() * w * 0.75,
          y: Math.random() * h * 0.38,
          vx: 380 + Math.random() * 240,
          vy: 140 + Math.random() * 110,
          life: 0,
          maxLife: 0.7 + Math.random() * 0.35,
        });
      }
      for (let i = this.shooters.length - 1; i >= 0; i--) {
        const sh = this.shooters[i];
        sh.life += dt;
        sh.x += sh.vx * dt;
        sh.y += sh.vy * dt;
        if (sh.life >= sh.maxLife) {
          this.shooters.splice(i, 1);
          continue;
        }
        const p = 1 - sh.life / sh.maxLife;
        const tail = 58 * p;
        const norm = Math.hypot(sh.vx, sh.vy) || 1;
        const tx = sh.x - (sh.vx / norm) * tail;
        const ty = sh.y - (sh.vy / norm) * tail;
        const grad = ctx.createLinearGradient(sh.x, sh.y, tx, ty);
        grad.addColorStop(0, `rgba(255, 255, 255, ${(0.75 * p).toFixed(3)})`);
        grad.addColorStop(1, "rgba(255, 255, 255, 0)");
        ctx.strokeStyle = grad;
        ctx.lineWidth = 1.1;
        ctx.beginPath();
        ctx.moveTo(sh.x, sh.y);
        ctx.lineTo(tx, ty);
        ctx.stroke();
      }

      ctx.restore();
    }
  }

  global.DeepSpaceSky = DeepSpaceSky;
})(window);
