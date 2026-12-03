/**
 * js/audio.js — Classic Ball-Bounce Web Audio Acoustics (Zero Audio Files)
 * Timbre: Short downward pitch-bent sine body (1.45x -> 1.0x -> 0.82x over ~90ms)
 * layered with bandpass-filtered noise contact click (~12ms), stereo-panned to X.
 * Explosion Protection:
 *   - 70 ms hard minimum cooldown between any two sounds
 *   - Max 4 simultaneous active voices
 *   - Rolling 1-second burst cap (10 sounds/sec)
 *   - Brickwall DynamicsCompressorNode (threshold -14 dB, ratio 8)
 */
(function (global) {
  "use strict";

  class BounceAudio {
    constructor() {
      this.enabled = false;
      this.ctx = null;
      this.compressor = null;
      this.master = null;
      this.noiseBuf = null;
      this.lastTriggerMs = 0;
      this.activeVoices = 0;
      this.recentTimestamps = [];
      this.MIN_COOLDOWN_MS = 70;
      this.MAX_VOICES = 4;
      this.MAX_PER_SEC = 10;
    }

    _ensureContext() {
      if (this.ctx) {
        if (this.ctx.state === "suspended") {
          this.ctx.resume().catch(() => {});
        }
        return true;
      }
      const AC = global.AudioContext || global.webkitAudioContext;
      if (!AC) return false;
      this.ctx = new AC();
      this.compressor = this.ctx.createDynamicsCompressor();
      this.compressor.threshold.setValueAtTime(-14, this.ctx.currentTime);
      this.compressor.knee.setValueAtTime(4, this.ctx.currentTime);
      this.compressor.ratio.setValueAtTime(8, this.ctx.currentTime);
      this.compressor.attack.setValueAtTime(0.002, this.ctx.currentTime);
      this.compressor.release.setValueAtTime(0.08, this.ctx.currentTime);

      this.master = this.ctx.createGain();
      this.master.gain.setValueAtTime(0.42, this.ctx.currentTime);
      this.master.connect(this.compressor);
      this.compressor.connect(this.ctx.destination);

      // Pre-build 20ms white noise buffer for tactile contact click
      const len = Math.floor(this.ctx.sampleRate * 0.02);
      this.noiseBuf = this.ctx.createBuffer(1, len, this.ctx.sampleRate);
      const data = this.noiseBuf.getChannelData(0);
      for (let i = 0; i < len; i++) {
        data[i] = (Math.random() * 2 - 1) * Math.exp(-i / (len * 0.35));
      }
      return true;
    }

    setEnabled(flag) {
      this.enabled = Boolean(flag);
      if (this.enabled) {
        this._ensureContext();
      }
      return this.enabled;
    }

    toggle() {
      return this.setEnabled(!this.enabled);
    }

    _canPlay() {
      if (!this.enabled) return false;
      const now = performance.now();
      if (now - this.lastTriggerMs < this.MIN_COOLDOWN_MS) return false;
      if (this.activeVoices >= this.MAX_VOICES) return false;
      this.recentTimestamps = this.recentTimestamps.filter((ts) => now - ts < 1000);
      if (this.recentTimestamps.length >= this.MAX_PER_SEC) return false;
      this.lastTriggerMs = now;
      this.recentTimestamps.push(now);
      return true;
    }

    playBounce({ pan = 0, intensity = 0.65, gold = false, pitchScale = 1.0 } = {}) {
      if (!this._canPlay() || !this._ensureContext()) return;
      const ctx = this.ctx;
      const t0 = ctx.currentTime;
      const clampedPan = Math.max(-0.9, Math.min(0.9, pan));
      const gainLevel = Math.max(0.08, Math.min(0.36, 0.12 + intensity * 0.22));
      const baseFreq = (gold ? 340 : 245) * Math.max(0.7, Math.min(1.45, pitchScale));

      this.activeVoices++;

      const panner = ctx.createStereoPanner ? ctx.createStereoPanner() : null;
      if (panner) {
        panner.pan.setValueAtTime(clampedPan, t0);
        panner.connect(this.master);
      }
      const dest = panner || this.master;

      // 1. Short downward pitch-bent sine body (1.45x -> 1.0x -> 0.82x over ~90ms)
      const osc = ctx.createOscillator();
      const bodyGain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(baseFreq * 1.45, t0);
      osc.frequency.exponentialRampToValueAtTime(baseFreq, t0 + 0.028);
      osc.frequency.exponentialRampToValueAtTime(baseFreq * 0.82, t0 + 0.092);

      bodyGain.gain.setValueAtTime(0.0001, t0);
      bodyGain.gain.linearRampToValueAtTime(gainLevel, t0 + 0.004);
      bodyGain.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.095);

      osc.connect(bodyGain);
      bodyGain.connect(dest);
      osc.start(t0);
      osc.stop(t0 + 0.105);

      // 2. Bandpass-filtered noise contact click (~12ms)
      if (this.noiseBuf) {
        const noise = ctx.createBufferSource();
        noise.buffer = this.noiseBuf;
        const bp = ctx.createBiquadFilter();
        bp.type = "bandpass";
        bp.frequency.setValueAtTime(gold ? 2200 : 1550, t0);
        bp.Q.setValueAtTime(2.4, t0);
        const clickGain = ctx.createGain();
        clickGain.gain.setValueAtTime(gainLevel * 0.55, t0);
        clickGain.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.013);
        noise.connect(bp);
        bp.connect(clickGain);
        clickGain.connect(dest);
        noise.start(t0);
        noise.stop(t0 + 0.016);
      }

      osc.onended = () => {
        this.activeVoices = Math.max(0, this.activeVoices - 1);
        try {
          osc.disconnect();
          bodyGain.disconnect();
          if (panner) panner.disconnect();
        } catch (_) {}
      };
    }
  }

  global.BounceAudio = BounceAudio;
})(window);
