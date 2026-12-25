// SSTV link, version 0: the page's side of ../sstv/sstv_proto.h (the frame format is described there). No DOM.

export const UUID_SERVICE = '00000001-9bcf-43b7-8bbb-013dc1a8ca2f';
export const UUID_TX = '00000002-9bcf-43b7-8bbb-013dc1a8ca2f';
export const UUID_RX = '00000003-9bcf-43b7-8bbb-013dc1a8ca2f';

const FEND = 0xC0, FESC = 0xDB, TFEND = 0xDC, TFESC = 0xDD;
export const DATA_MAX = 64;
export const LINE_MAX = DATA_MAX - 6;
export const T = { START: 1, LINE: 2, END: 3, STATUS: 4 };
export const MODE = { UNKNOWN: 0, PD120: 1, PD180: 2, ROBOT36: 3 };
export const FORMAT = { RGB565: 0, PD: 1, PACK: 2 };
export const PLANE = { Y1: 0, RY: 1, BY: 2, Y2: 3 };
export const STATE = { WAIT: 0, TONE: 1, IMAGE: 2 };
export const END = { LOST: 1, NOSTART: 2 };

export function crc16(bytes) {
  let crc = 0xFFFF;
  for (const b of bytes) {
    crc ^= b;
    for (let k = 0; k < 8; k++) crc = crc & 1 ? (crc >> 1) ^ 0x8408 : crc >> 1;
  }
  return crc ^ 0xFFFF;
}

export function encode(type, data) {
  if (data.length > DATA_MAX) throw new RangeError('frame data over ' + DATA_MAX + ' bytes');
  const body = [type, ...data];
  const crc = crc16(body);
  const out = [FEND];
  for (const b of [...body, crc & 255, crc >> 8]) {
    if (b === FEND) out.push(FESC, TFEND);
    else if (b === FESC) out.push(FESC, TFESC);
    else out.push(b);
  }
  out.push(FEND);
  return Uint8Array.from(out);
}

const u16 = v => [v & 255, v >> 8 & 255];
export const encodeStart = m => encode(T.START, [m.id, m.mode, ...u16(m.width), ...u16(m.height), m.format]);
export const encodeLine = m => encode(T.LINE, [m.id, ...u16(m.row), m.plane, ...u16(m.x), ...m.points]);
export const encodeEnd = m => encode(T.END, [m.id, ...u16(m.rows), m.flags]);
export const encodeStatus = m => encode(T.STATUS, [m.state, m.rssi & 255, m.snr]);

// The message in a frame that passed its CRC; null when its type is not known or its length does not fit the type.
export function message(type, d) {
  const v = new DataView(d.buffer, d.byteOffset, d.byteLength);
  if (type === T.START && d.length === 7)
    return { type, id: d[0], mode: d[1], width: v.getUint16(2, true), height: v.getUint16(4, true), format: d[6] };
  if (type === T.LINE && d.length > 6)
    return { type, id: d[0], row: v.getUint16(1, true), plane: d[3], x: v.getUint16(4, true), points: d.slice(6) };
  if (type === T.END && d.length === 4)
    return { type, id: d[0], rows: v.getUint16(1, true), flags: d[3] };
  if (type === T.STATUS && d.length === 3)
    return { type, state: d[0], rssi: v.getInt8(1), snr: d[2] };
  return null;
}

// Format 2, half a byte a point (sstv_proto.h): the points of a LINE.
const STEPS = [0, 4, 10, 19, 32, 50, 78, 120];
export const PACK_MAX = 2 * (LINE_MAX - 1);
export function unpack(b) {
  const out = new Uint8Array(2 * (b.length - 1));
  let v = b[0];
  for (let i = 0; i < out.length; i++) {
    const c = b[1 + (i >> 1)] >> 4 * (i & 1) & 15, step = STEPS[c & 7];
    out[i] = v = Math.max(0, Math.min(255, c & 8 ? v - step : v + step));
  }
  return out;
}

// Bytes in, in pieces of any size; whole messages out. A frame's end is also the next one's start, so after a loss the
// parser is in step again at the next FEND.
export class Parser {
  constructor(onMessage) {
    this.onMessage = onMessage;
    this.good = 0;       // messages
    this.bad = 0;        // frames dropped: CRC, length or escape
    this.unknown = 0;    // CRC good, not a message of version 0
    this.reset();
  }
  // a new connection: what was under way is gone
  reset() {
    this.buf = new Uint8Array(DATA_MAX + 3);
    this.n = 0;
    this.synced = this.esc = this.broken = false;
  }
  push(bytes) {
    for (const b of bytes) this.#byte(b);
  }
  #byte(b) {
    if (b === FEND) {
      if (this.synced) this.#end();
      this.synced = true;
      this.n = 0;
      this.esc = this.broken = false;
      return;
    }
    if (!this.synced || this.broken) return;
    if (this.esc) {
      this.esc = false;
      if (b === TFEND) b = FEND;
      else if (b === TFESC) b = FESC;
      else { this.broken = true; return; }
    } else if (b === FESC) { this.esc = true; return; }
    if (this.n === this.buf.length) { this.broken = true; return; }
    this.buf[this.n++] = b;
  }
  #end() {
    if (!this.n && !this.esc && !this.broken) return;      // FENDs back to back
    const n = this.n - 2;
    if (this.esc || this.broken || n < 1 || crc16(this.buf.subarray(0, n)) !== (this.buf[n] | this.buf[n + 1] << 8)) {
      this.bad++;
      return;
    }
    const m = message(this.buf[0], this.buf.slice(1, n));
    if (!m) { this.unknown++; return; }
    this.good++;
    this.onMessage(m);
  }
}
