/**
 * js/app.js — MacroPulse v7.0 Tidepool Kinetic Intelligence Orchestrator
 * - Zero-server trace discovery (traces/manifest.js -> *.trace.js + js/demo.js + drag/drop JSON)
 * - Separated 5-view architecture (Bounce, Garden, Intel, Alpha, Analytics; renders ONLY active canvas in RAF)
 * - Full keyboard shortcuts: Space, V, End, 1-5, M, Z (with <select> blur guard)
 */
(function (global) {
  "use strict";

  const PACES = [
    { name: "Drift", barsPerSec: 1.5 },
    { name: "Stroll", barsPerSec: 3.5 },
    { name: "Glide", barsPerSec: 7.0 },
    { name: "Sprint", barsPerSec: 16.0 },
    { name: "Fly", barsPerSec: 34.0 },
  ];
  const VIEWS = ["bounce", "garden", "intel", "alpha", "analytics"];

  const state = {
    traces: [],
    activeTrace: null,
    view: "bounce",
    playing: true,
    barIdx: 0,
    barAccum: 0,
    paceIdx: 2,
    peakEquity: 0,
    tradesByBar: new Map(),
    eventsByBar: new Map(),
  };

  const els = {
    select: document.getElementById("trace-select"),
    fileInput: document.getElementById("file-input"),
    tabs: Array.from(document.querySelectorAll(".tab")),
    views: {
      bounce: document.getElementById("view-bounce"),
      garden: document.getElementById("view-garden"),
      intel: document.getElementById("view-intel"),
      alpha: document.getElementById("view-alpha"),
      analytics: document.getElementById("view-analytics"),
    },
    vetoBeacon: document.getElementById("veto-beacon"),
    btnSound: document.getElementById("btn-sound"),
    btnZen: document.getElementById("btn-zen"),
    btnPlay: document.getElementById("btn-play"),
    btnEnd: document.getElementById("btn-end"),
    scrubber: document.getElementById("scrubber"),
    scrubberLabel: document.getElementById("scrubber-label"),
    paces: Array.from(document.querySelectorAll(".pace")),
    hudDate: document.getElementById("hud-date"),
    hudRegime: document.getElementById("hud-regime"),
    hudEquity: document.getElementById("hud-equity"),
    hudRet: document.getElementById("hud-ret"),
    hudDD: document.getElementById("hud-dd"),
    whisper: document.getElementById("whisper-bar"),
    anTitle: document.getElementById("an-title"),
    anSub: document.getElementById("an-sub"),
    dropOverlay: document.getElementById("drop-overlay"),
  };

  function setWhisper(text, isGold) {
    els.whisper.textContent = text;
    els.whisper.classList.toggle("gold", Boolean(isGold));
  }

  const sky = new global.DeepSpaceSky(document.getElementById("sky-canvas"));
  const audio = new global.BounceAudio();
  const bounce = new global.BounceArena(document.getElementById("bounce-canvas"), audio, setWhisper);
  const garden = new global.GardenView(document.getElementById("garden-canvas"));
  const intelView = new global.IntelView(document.getElementById("intel-root"));
  const alphaView = new global.AlphaView(
    document.getElementById("alpha-scatter-canvas"),
    document.getElementById("alpha-summary"),
    document.getElementById("alpha-filters"),
    document.getElementById("alpha-cards"),
  );
  const analytics = new global.AnalyticsView(
    document.getElementById("analytics-canvas"),
    document.getElementById("bench-chips"),
    document.getElementById("stats-grid"),
    document.getElementById("bot-journal"),
  );

  function loadExternalTraces() {
    const manifest = Array.isArray(global.__TIDEPOOL_MANIFEST__) ? global.__TIDEPOOL_MANIFEST__ : [];
    global.__TIDEPOOL_TRACES__ = global.__TIDEPOOL_TRACES__ || [];
    if (!manifest.length) return Promise.resolve([]);
    return Promise.all(
      manifest.map((filename) => new Promise((resolve) => {
        const script = document.createElement("script");
        script.src = `traces/${filename}`;
        script.onload = () => resolve(true);
        script.onerror = () => resolve(false);
        document.head.appendChild(script);
      }))
    ).then(() => global.__TIDEPOOL_TRACES__);
  }

  function primaryStrategy(trace) {
    const list = (trace && trace.strategies) || [];
    return list.find((s) => s.primary) || list[0];
  }

  function regimeAt(trace, i) {
    for (const rg of (trace && trace.regimes) || []) {
      for (const [a, b] of rg.spans || []) {
        if (i >= a && i <= b) return rg;
      }
    }
    return { label: "NEUTRAL", mood: "calm" };
  }

  function weightsAt(trace, i) {
    const out = {};
    const wMap = (trace && trace.weights) || {};
    for (const sym of Object.keys(wMap)) {
      const arr = wMap[sym];
      if (arr && arr.length) out[sym] = arr[Math.min(i, arr.length - 1)];
    }
    return out;
  }

  function updateVetoBeacon(trace) {
    if (!els.vetoBeacon) return;
    const vetoes = (trace && trace.intel && trace.intel.macro && trace.intel.macro.vetoes) || [];
    if (!vetoes.length) {
      els.vetoBeacon.hidden = true;
      return;
    }
    const codes = vetoes.map((v) => v.code).join("  ·  ");
    els.vetoBeacon.textContent = `LIVE MACRO VETO (${vetoes.length}):  ${codes}  —  Inspect Intel ↗`;
    els.vetoBeacon.hidden = false;
  }

  function setActiveTrace(trace) {
    if (!trace || !trace.dates || !trace.dates.length) return;
    state.activeTrace = trace;
    state.barIdx = 0;
    state.barAccum = 0;
    const prim = primaryStrategy(trace);
    state.peakEquity = prim ? prim.equity[0] : 100000;

    state.tradesByBar = new Map();
    for (const tr of trace.trades || []) {
      if (!state.tradesByBar.has(tr.i)) state.tradesByBar.set(tr.i, []);
      state.tradesByBar.get(tr.i).push(tr);
    }
    state.eventsByBar = new Map();
    for (const ev of trace.events || []) {
      if (!state.eventsByBar.has(ev.i)) state.eventsByBar.set(ev.i, []);
      state.eventsByBar.get(ev.i).push(ev);
    }

    els.scrubber.max = String(Math.max(0, trace.dates.length - 1));
    els.scrubber.value = "0";
    els.anTitle.textContent = (trace.meta && trace.meta.title) || "Equity Journey & Drawdown Tide";
    els.anSub.textContent = (trace.meta && trace.meta.subtitle) || "";

    updateVetoBeacon(trace);
    bounce.setTrace(trace);
    garden.setTrace(trace);
    intelView.setTrace(trace);
    alphaView.setTrace(trace);
    analytics.setTrace(trace);
    updateHUD(0);
    if (state.view === "analytics") analytics.draw(0);
    if (state.view === "alpha") alphaView.resize();
  }

  function refreshSelect(selectId) {
    els.select.innerHTML = "";
    state.traces.forEach((tr, idx) => {
      const opt = document.createElement("option");
      opt.value = String(idx);
      const title = (tr.meta && tr.meta.title) || `Trace ${idx + 1}`;
      opt.textContent = title;
      els.select.appendChild(opt);
    });
    const pick = selectId !== undefined ? selectId : 0;
    els.select.value = String(pick);
    setActiveTrace(state.traces[pick]);
  }

  function updateHUD(i) {
    const trace = state.activeTrace;
    if (!trace) return;
    const prim = primaryStrategy(trace);
    const eqArr = prim ? prim.equity : [100000];
    const eq = eqArr[Math.min(i, eqArr.length - 1)];
    const eq0 = eqArr[0] || 1;
    let peak = eq0;
    for (let k = 0; k <= Math.min(i, eqArr.length - 1); k++) {
      if (eqArr[k] > peak) peak = eqArr[k];
    }
    const ret = eq / eq0 - 1;
    const dd = eq / peak - 1;
    const rg = regimeAt(trace, i);

    els.hudDate.textContent = trace.dates[i] || "";
    els.hudRegime.textContent = rg.label || "ACTIVE";
    els.hudRegime.classList.toggle("crisis", rg.mood === "crisis");
    els.hudEquity.textContent = `$${Math.round(eq).toLocaleString()}`;
    els.hudRet.textContent = `${ret >= 0 ? "+" : ""}${(ret * 100).toFixed(2)}%`;
    els.hudRet.classList.toggle("gold", eq >= peak && i > 2);
    els.hudDD.textContent = `${(dd * 100).toFixed(2)}%`;
    els.scrubber.value = String(i);
    els.scrubberLabel.textContent = `${i + 1} / ${trace.dates.length}`;
  }

  function setView(viewName) {
    if (!VIEWS.includes(viewName)) return;
    state.view = viewName;
    const hideHud = viewName === "intel" || viewName === "alpha" || viewName === "analytics";
    document.body.classList.toggle("hide-floating-hud", hideHud);
    els.tabs.forEach((t) => t.classList.toggle("active", t.dataset.view === viewName));
    VIEWS.forEach((v) => els.views[v].classList.toggle("active", v === viewName));
    if (viewName === "bounce") bounce.resize();
    if (viewName === "garden") garden.resize();
    if (viewName === "alpha") alphaView.resize();
    if (viewName === "analytics") {
      analytics.resize();
      analytics.draw(state.barIdx);
    }
  }

  function setPlaying(flag) {
    state.playing = Boolean(flag);
    els.btnPlay.textContent = state.playing ? "Pause" : "Play";
    els.btnPlay.classList.toggle("playing", state.playing);
  }

  function setPace(idx) {
    state.paceIdx = Math.max(0, Math.min(PACES.length - 1, idx));
    els.paces.forEach((b, k) => b.classList.toggle("active", k === state.paceIdx));
  }

  function advanceOneBar() {
    const trace = state.activeTrace;
    if (!trace) return;
    const maxIdx = trace.dates.length - 1;
    if (state.barIdx >= maxIdx) {
      state.barIdx = 0;
      const prim = primaryStrategy(trace);
      state.peakEquity = prim ? prim.equity[0] : 100000;
    } else {
      state.barIdx++;
    }
    const i = state.barIdx;
    const prim = primaryStrategy(trace);
    const eq = prim ? prim.equity[i] : 100000;
    const isZenith = eq > state.peakEquity;
    if (isZenith) state.peakEquity = eq;

    const trs = state.tradesByBar.get(i) || [];
    const evs = state.eventsByBar.get(i) || [];

    if (trs.length) {
      const buys = trs.filter((t) => t.side === "BUY").map((t) => t.symbol).slice(0, 3);
      const sells = trs.filter((t) => t.side === "SELL").map((t) => t.symbol).slice(0, 3);
      const reason = trs[0].reason || "Rebalance";
      setWhisper(`${trace.dates[i]} · ${reason}: ${sells.join(",")} → ${buys.join(",")}`, true);
    } else if (evs.length) {
      setWhisper(`${trace.dates[i]} · ${evs[0].title} — ${evs[0].detail}`, true);
    }

    if (state.view === "bounce") bounce.onBarAdvance(i, trace, trs, isZenith);
    if (state.view === "garden") garden.onRebalance(trs);
    updateHUD(i);
    if (state.view === "analytics") analytics.draw(i);
  }

  // UI Event Bindings
  els.select.addEventListener("change", () => {
    const idx = parseInt(els.select.value, 10);
    if (!Number.isNaN(idx) && state.traces[idx]) setActiveTrace(state.traces[idx]);
    // Blur select immediately so Space/V/1-5/M/Z shortcuts are never trapped
    els.select.blur();
  });

  if (els.vetoBeacon) {
    els.vetoBeacon.addEventListener("click", () => setView("intel"));
  }

  els.tabs.forEach((btn) => btn.addEventListener("click", () => setView(btn.dataset.view)));
  els.btnPlay.addEventListener("click", () => setPlaying(!state.playing));
  els.btnEnd.addEventListener("click", () => {
    if (!state.activeTrace) return;
    state.barIdx = state.activeTrace.dates.length - 1;
    setPlaying(false);
    updateHUD(state.barIdx);
    if (state.view === "analytics") analytics.draw(state.barIdx);
  });

  els.scrubber.addEventListener("input", () => {
    state.barIdx = parseInt(els.scrubber.value, 10) || 0;
    updateHUD(state.barIdx);
    if (state.view === "analytics") analytics.draw(state.barIdx);
  });

  els.paces.forEach((btn) => btn.addEventListener("click", () => setPace(parseInt(btn.dataset.pace, 10))));

  els.btnSound.addEventListener("click", () => {
    const on = audio.toggle();
    els.btnSound.classList.toggle("active-gold", on);
    els.btnSound.textContent = on ? "Sound On" : "Sound";
  });

  els.btnZen.addEventListener("click", () => {
    document.body.classList.toggle("zen-mode");
    setTimeout(() => {
      bounce.resize();
      garden.resize();
    }, 50);
  });

  function ingestJsonText(text) {
    try {
      const parsed = JSON.parse(text);
      if (!parsed || !Array.isArray(parsed.dates) || !Array.isArray(parsed.strategies)) {
        setWhisper("Invalid JSON: expected strategy-trace/v1 with dates[] and strategies[]", false);
        return;
      }
      state.traces.unshift(parsed);
      refreshSelect(0);
      setWhisper(`Loaded ${(parsed.meta && parsed.meta.title) || "custom trace"}`, true);
    } catch (err) {
      setWhisper(`JSON parse error: ${err.message}`, false);
    }
  }

  els.fileInput.addEventListener("change", (e) => {
    const file = e.target.files && e.target.files[0];
    if (!file) return;
    file.text().then(ingestJsonText);
    els.fileInput.value = "";
  });

  window.addEventListener("dragover", (e) => {
    e.preventDefault();
    els.dropOverlay.hidden = false;
  });
  window.addEventListener("dragleave", (e) => {
    if (e.relatedTarget === null) els.dropOverlay.hidden = true;
  });
  window.addEventListener("drop", (e) => {
    e.preventDefault();
    els.dropOverlay.hidden = true;
    const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (file) file.text().then(ingestJsonText);
  });

  // Keyboard shortcuts
  window.addEventListener("keydown", (e) => {
    if (e.target && (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA")) return;
    const k = e.key.toLowerCase();
    if (e.code === "Space") {
      e.preventDefault();
      setPlaying(!state.playing);
    } else if (k === "v") {
      const next = VIEWS[(VIEWS.indexOf(state.view) + 1) % VIEWS.length];
      setView(next);
    } else if (e.key === "End") {
      els.btnEnd.click();
    } else if (k >= "1" && k <= "5") {
      setPace(parseInt(k, 10) - 1);
    } else if (k === "m") {
      els.btnSound.click();
    } else if (k === "z") {
      els.btnZen.click();
    }
  });

  window.addEventListener("resize", () => {
    sky.resize();
    if (state.view === "bounce") bounce.resize();
    if (state.view === "garden") garden.resize();
    if (state.view === "alpha") alphaView.resize();
    if (state.view === "analytics") {
      analytics.resize();
      analytics.draw(state.barIdx);
    }
  });

  // Main 60fps animation loop — renders ONLY the active view canvas
  let lastFrame = performance.now();
  function frame(now) {
    const dt = Math.min(0.05, (now - lastFrame) / 1000);
    lastFrame = now;

    sky.updateAndDraw(dt);

    if (state.playing && state.activeTrace) {
      state.barAccum += dt * PACES[state.paceIdx].barsPerSec;
      const steps = Math.min(3, Math.floor(state.barAccum));
      if (steps > 0) {
        state.barAccum -= steps;
        for (let s = 0; s < steps; s++) advanceOneBar();
      }
    }

    const wNow = weightsAt(state.activeTrace, state.barIdx);
    if (state.view === "bounce") {
      bounce.updateAndDraw(dt, wNow);
    } else if (state.view === "garden") {
      garden.updateAndDraw(dt, wNow);
    }

    requestAnimationFrame(frame);
  }

  // Boot
  loadExternalTraces().then((loaded) => {
    const demos = Array.isArray(global.TIDEPOOL_DEMOS) ? global.TIDEPOOL_DEMOS : [];
    state.traces = [...loaded, ...demos];
    refreshSelect(0);
    setPlaying(true);
    requestAnimationFrame(frame);
  });
})(window);
