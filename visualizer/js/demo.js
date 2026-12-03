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
    };
  }

  global.TIDEPOOL_DEMOS = [
    buildTriChamberDemo(),
    buildGrandPolygonDemo(),
    buildTwinDemo(),
  ];
})(window);
