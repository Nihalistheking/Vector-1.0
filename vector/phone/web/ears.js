'use strict';
// Runs beside the page while you're on a call: turns the microphone into 16,000 numbers a second, which is all Vector's hearing needs.
registerProcessor('ears', class extends AudioWorkletProcessor {
  constructor() { super(); this.step = sampleRate / 16000; this.at = this.sum = this.n = this.i = this.power = 0; this.out = new Int16Array(1024); }
  process([input]) {
    if (!input[0]) return true;
    for (const v of input[0]) {
      this.sum += v; this.n++;
      if (++this.at < this.step) continue;
      this.at -= this.step; const s = Math.max(-1, Math.min(1, this.sum / this.n)); this.sum = this.n = 0; this.power += s * s; this.out[this.i++] = s * 32767;
      if (this.i === 1024) { this.port.postMessage({sound: this.out.slice(), level: Math.sqrt(this.power / 1024)}); this.i = this.power = 0; }
    }
    return true;
  }
});
