// For the page's tests: a picture as the radio sends it, at PD120's pace or faster, in notifications of 20 bytes of which some are lost.
import { FORMAT, MODE, STATE, LINE_MAX, PACK_MAX, encodeStart, encodeLine, encodeEnd, encodeStatus } from '../docs/protocol.js';

export const PAIR_MS = 508.48;           // PD120: a pair of rows
const PAIRS = 248;
const SIZE = { [FORMAT.RGB565]: [128, 99], [FORMAT.PD]: [320, 496], [FORMAT.PACK]: [320, 496] };
export const sizeOf = format => SIZE[format];

// Bars, steps, thin lines and a disc: the test card, [r, g, b] of a point at 0..1
export function testCard(u, v) {
  const bars = [[255, 255, 255], [255, 255, 0], [0, 255, 255], [0, 255, 0], [255, 0, 255], [255, 0, 0], [0, 0, 255], [0, 0, 0]];
  const dx = (u - .5) * 640, dy = (v - .5) * 496, r = Math.hypot(dx, dy);
  if (r < 40) return [20, 60, 160];
  if (r < 80) return [240, 120, 20];
  if (r < 110) return [255, 255, 255];
  if (v < .25) return bars[Math.min(7, Math.floor(u * 8))];
  if (v < .33) return Array(3).fill(Math.floor(u * 16) * 17);
  if (v < .72) return [128 + 100 * Math.sin(u * 7), 128 + 100 * Math.cos(v * 12 + u * 3), 128 + 100 * Math.sin(v * 9 - u * 5)].map(Math.round);
  return Math.floor(u * 64) % 4 === 0 ? [255, 255, 255] : [20, 20, 20];
}

export function cardPixels(format) {
  const [w, h] = SIZE[format], out = new Uint8ClampedArray(4 * w * h);
  for (let y = 0, o = 0; y < h; y++) for (let x = 0; x < w; x++, o += 4) out.set([...testCard((x + .5) / w, (y + .5) / h), 255], o);
  return out;
}

// a row in format 2: every step the best of the 16
const STEPS = [0, 4, 10, 19, 32, 50, 78, 120];
export function pack(d) {
  const out = [d[0]];
  let v = d[0];
  d.forEach((to, i) => {
    let best = 0, at = v;
    for (let c = 0; c < 16; c++) {
      const w = Math.max(0, Math.min(255, c & 8 ? v - STEPS[c & 7] : v + STEPS[c & 7]));
      if (Math.abs(w - to) < Math.abs(at - to)) { best = c; at = w; }
    }
    v = at;
    if (i & 1) out[out.length - 1] |= best << 4; else out.push(best);
  });
  return Uint8Array.from(out);
}

// All frames of a picture with the time (ms from START) at which the radio has them. rgba: sizeOf(format).
export function schedule(rgba, format, id) {
  const [w, h] = SIZE[format], out = [];
  const put = (at, bytes) => out.push({ at, bytes });
  const start = encodeStart({ id, mode: MODE.PD120, width: w, height: h, format });
  const row = (at, r, plane, data, perPoint) => {
    for (let i = 0; i < data.length; i += LINE_MAX) put(at, encodeLine({ id, row: r, plane, x: i / perPoint, points: data.subarray(i, i + LINE_MAX) }));
  };
  put(0, start);
  if (format === FORMAT.RGB565) {
    for (let r = 0; r < h; r++) {
      const d = new Uint8Array(2 * w);
      for (let x = 0; x < w; x++) {
        const o = 4 * (r * w + x), v = Math.round(rgba[o] * 31 / 255) << 11 | Math.round(rgba[o + 1] * 63 / 255) << 5 | Math.round(rgba[o + 2] * 31 / 255);
        d[2 * x] = v & 255;
        d[2 * x + 1] = v >> 8;
      }
      row(Math.ceil((5 * r + 5) / 2) * PAIR_MS, r, 0, d, 2);
    }
  } else {
    const y = o => .299 * rgba[o] + .587 * rgba[o + 1] + .114 * rgba[o + 2];
    for (let k = 0; k < h / 2; k++) {
      const p = [0, 1, 2, 3].map(() => new Uint8ClampedArray(w));
      for (let x = 0; x < w; x++) {
        const a = 4 * (2 * k * w + x), b = a + 4 * w, ya = y(a), yb = y(b);
        p[0][x] = ya;
        p[1][x] = 128 + .713 * (rgba[a] - ya + rgba[b] - yb) / 2;
        p[2][x] = 128 + .564 * (rgba[a + 2] - ya + rgba[b + 2] - yb) / 2;
        p[3][x] = yb;
      }
      p.forEach((d, plane) => {
        const at = (k + (plane + 1) / 4) * PAIR_MS;
        if (format === FORMAT.PD) { row(at, k, plane, new Uint8Array(d), 1); return; }
        const q = plane === 1 || plane === 2 ? Uint8Array.from({ length: w / 2 }, (_, i) => (d[2 * i] + d[2 * i + 1] + 1) >> 1) : new Uint8Array(d);
        for (let x = 0; x < q.length; x += PACK_MAX) put(at, encodeLine({ id, row: k, plane, x, points: pack(q.subarray(x, x + PACK_MAX)) }));
      });
    }
  }
  for (let t = 5000; t < PAIRS * PAIR_MS; t += 5000) put(t, start);
  for (let t = 0; t < PAIRS * PAIR_MS; t += 1000) put(t, encodeStatus({ state: STATE.IMAGE, rssi: Math.round(-95 + 30 * Math.sin(Math.PI * t / (PAIRS * PAIR_MS))), snr: 20 }));
  put(PAIRS * PAIR_MS, encodeEnd({ id, rows: format === FORMAT.RGB565 ? h : h / 2, flags: 0 }));
  return out.sort((a, b) => a.at - b.at);
}

// Bytes handed out in pieces of 20; each is lost with the given probability.
export class LossyPipe {
  constructor(deliver, loss = 0, random = Math.random) {
    Object.assign(this, { deliver, loss, random, sent: 0, lost: 0, rest: new Uint8Array(0) });
  }
  write(bytes) {
    const all = new Uint8Array(this.rest.length + bytes.length);
    all.set(this.rest);
    all.set(bytes, this.rest.length);
    let i = 0;
    for (; i + 20 <= all.length; i += 20) this.#send(all.subarray(i, i + 20));
    this.rest = all.slice(i);
  }
  flush() { if (this.rest.length) this.#send(this.rest); this.rest = new Uint8Array(0); }
  #send(piece) {
    this.sent++;
    if (this.random() < this.loss) this.lost++;
    else this.deliver(piece);
  }
}

export class Sender {
  constructor({ deliver, done, rgba, format, id, loss, speed }) {
    this.frames = schedule(rgba, format, id);
    this.pipe = new LossyPipe(deliver, loss);
    this.done = done;
    this.speed = speed;
    this.n = 0;
  }
  start() {
    this.t0 = performance.now();
    this.timer = setInterval(() => this.#step(), 50);
  }
  #step() {
    const now = (performance.now() - this.t0) * this.speed;
    while (this.n < this.frames.length && this.frames[this.n].at <= now) this.pipe.write(this.frames[this.n++].bytes);
    this.pipe.flush();
    if (this.n === this.frames.length) { this.stop(); this.done(); }
  }
  stop() { clearInterval(this.timer); }
}
