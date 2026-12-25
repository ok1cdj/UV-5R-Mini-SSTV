// The picture being received, from the messages of protocol.js. No DOM.
import { T, FORMAT, PLANE, MODE, unpack } from './protocol.js';

export const MISSING = 0x40;             // the grey of a point that did not come
const QUIET_MS = 5000;                   // no rows for so long: the picture is closed
const RESUME_MS = 600000;                // the same id goes on with a closed picture this long after its start: the radio keeps the last one

// how high the picture is when it is 640 wide: PD120's 320 points a row are twice as wide as high
export const heightOf = p => p.pd && p.mode !== MODE.ROBOT36 ? p.height : p.height * 640 / p.width;
export const modeName = m => ({ [MODE.PD120]: 'PD120', [MODE.PD180]: 'PD180', [MODE.ROBOT36]: 'Robot36' })[m] || 'SSTV';

const byte = v => v < 0 ? 0 : v > 255 ? 255 : Math.round(v);
export const rgb565 = v => [Math.round((v >> 11) * 255 / 31), Math.round((v >> 5 & 63) * 255 / 63), Math.round((v & 31) * 255 / 31)];
export const ycc = (y, ry, by) => [byte(y + 1.402 * (ry - 128)), byte(y - 0.344 * (by - 128) - 0.714 * (ry - 128)), byte(y + 1.772 * (by - 128))];

export class Picture {
  constructor({ id, mode, width, height, format }, now) {
    Object.assign(this, { id, mode, width, height, format, started: now, last: now });
    this.rgba = new Uint8ClampedArray(4 * width * height).fill(MISSING);
    for (let i = 3; i < this.rgba.length; i += 4) this.rgba[i] = 255;
    this.packed = format === FORMAT.PACK;
    this.pd = format === FORMAT.PD || this.packed;
    // what came, one flag a point: format 0 one plane of rows, formats 1 and 2 four planes of pairs
    this.lines = this.pd ? height >> 1 : height;
    this.planes = Array.from({ length: this.pd ? 4 : 1 }, () => ({ v: new Uint8Array(this.pd ? width * this.lines : 0), got: new Uint8Array(width * this.lines) }));
    this.count = this.planes.map(() => new Uint16Array(this.lines));
    this.top = -1;                       // the last line reached
    this.points = 0;
    this.closed = null;                  // null, 'end', 'quiet' or 'replaced'
    this.flags = 0;
  }
  // false: it does not fit the picture
  line(m) {
    if (this.packed) m = this.#unpacked(m);
    const { width: w, lines } = this, plane = this.planes[m.plane];
    const n = this.pd ? m.points.length : m.points.length >> 1;
    if (!plane || m.row >= lines || !n || m.x + n > w || (!this.pd && m.points.length & 1)) return false;
    const at = m.row * w + m.x;
    for (let i = 0; i < n; i++) {
      if (!plane.got[at + i]) { plane.got[at + i] = 1; this.count[m.plane][m.row]++; this.points++; }
      if (this.pd) plane.v[at + i] = m.points[i];
      else this.#put(at + i, rgb565(m.points[2 * i] | m.points[2 * i + 1] << 8));
    }
    if (this.pd) this.#pair(m.row, m.x, n, m.plane);
    if (m.row > this.top) this.top = m.row;
    return true;
  }
  // format 2 as format 1: the colours have half the points, each stands for two
  #unpacked(m) {
    const p = unpack(m.points);
    if (m.plane === PLANE.Y1 || m.plane === PLANE.Y2) return { ...m, points: p };
    return { ...m, x: 2 * m.x, points: Uint8Array.from({ length: 2 * p.length }, (_, i) => p[i >> 1]) };
  }
  #put(i, [r, g, b]) { this.rgba[4 * i] = r; this.rgba[4 * i + 1] = g; this.rgba[4 * i + 2] = b; }
  // Without its colour a point is shown grey by its brightness; without brightness it stays missing.
  #pair(pair, x, n, plane) {
    const w = this.width, [y1, ry, by, y2] = this.planes;
    for (let i = x; i < x + n; i++) {
      const k = pair * w + i, colour = ry.got[k] && by.got[k];
      const r = colour ? ry.v[k] : 128, b = colour ? by.v[k] : 128;
      if (y1.got[k] && plane !== PLANE.Y2) this.#put(2 * pair * w + i, ycc(y1.v[k], r, b));
      if (y2.got[k] && plane !== PLANE.Y1) this.#put((2 * pair + 1) * w + i, ycc(y2.v[k], r, b));
    }
  }
  // 0: nothing of the line came, 1: a part, 2: all of it
  lineState(k) {
    let n = 0;
    for (const c of this.count) n += c[k];
    return n === 0 ? 0 : n < this.width * this.count.length ? 1 : 2;
  }
  get rowsPerLine() { return this.pd ? 2 : 1; }
  // rows of the picture with a point missing
  get missing() {
    let n = 0;
    for (let k = 0; k < this.lines; k++) n += this.lineState(k) !== 2;
    return n * this.rowsPerLine;
  }
  get row() { return (this.top + 1) * this.rowsPerLine; }
}

// Messages in, one picture at a time out. on(event, detail):
//   start {picture, implied}   resume {picture}   line {picture}   gap {picture, from, to}   end {picture}
//   drop {message, why}        status {state, rssi, snr}
export class Receiver {
  constructor(on, clock = () => Date.now()) {
    this.on = on;
    this.clock = clock;
    this.picture = null;
    this.id = null;                      // of the last START, or of the picture made without one
  }
  message(m) {
    if (m.type === T.START) this.#start(m);
    else if (m.type === T.LINE) this.#line(m);
    else if (m.type === T.END) this.#end(m);
    else if (m.type === T.STATUS) this.on('status', m);
  }
  // now and then: closes a picture whose rows stopped
  tick() {
    const p = this.picture;
    if (p && !p.closed && this.clock() - p.last >= QUIET_MS) this.#close('quiet');
  }
  #close(why, flags = 0) {
    const p = this.picture;
    p.closed = why;
    p.flags = flags;
    this.on('end', { picture: p });
  }
  #resumable(id) {
    const p = this.picture;
    return p && p.id === id && (!p.closed || (p.closed === 'quiet' && this.clock() - p.started < RESUME_MS));
  }
  #resume() {
    const p = this.picture;
    p.last = this.clock();
    if (p.closed) { p.closed = null; this.on('resume', { picture: p }); }
  }
  #start(m) {
    if (!m.width || !m.height || m.width > 1024 || m.height > 1024 || m.format > FORMAT.PACK || (m.format !== FORMAT.RGB565 && m.height & 1)) {
      this.on('drop', { message: m, why: 'start' });
      return;
    }
    const p = this.picture;
    if (this.#resumable(m.id) && p.width === m.width && p.height === m.height && p.format === m.format) {
      p.mode = m.mode;
      if (p.closed) this.#resume();      // otherwise a repeat: it says nothing about rows still coming
      return;
    }
    this.#open(m, false);
  }
  #open(m, implied) {
    if (this.picture && !this.picture.closed) this.#close('replaced');
    this.id = m.id;
    this.picture = new Picture(m, this.clock());
    this.on('start', { picture: this.picture, implied });
  }
  #line(m) {
    if (this.id === null) this.#open({ id: m.id, mode: MODE.UNKNOWN, width: 128, height: 99, format: FORMAT.RGB565 }, true);
    if (m.id !== this.id) { this.on('drop', { message: m, why: 'id' }); return; }
    if (!this.#resumable(m.id)) { this.on('drop', { message: m, why: 'closed' }); return; }
    const p = this.picture, top = p.top;
    if (!p.line(m)) { this.on('drop', { message: m, why: 'place' }); return; }
    this.#resume();
    if (m.row > top + 1) this.on('gap', { picture: p, from: (top + 1) * p.rowsPerLine + 1, to: m.row * p.rowsPerLine });
    this.on('line', { picture: p });
  }
  #end(m) {
    const p = this.picture;
    if (!p || m.id !== p.id || p.closed === 'end') { this.on('drop', { message: m, why: 'end' }); return; }
    this.#close('end', m.flags);
  }
}
