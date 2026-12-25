// protocol.js against vectors.txt and the decoder's own frames. Run by unit.html.
import { assert, load, test } from './harness.js';
import * as P from '../docs/protocol.js';

const text = new TextDecoder(), hex = s => Uint8Array.from(s.match(/../g) || [], h => parseInt(h, 16));
const rows = text.decode(await load('vectors.txt')).split('\n').map(r => r.split(' '));
const frames = rows.filter(r => r[0] === 'frame').map(([, name, type, data, wire]) => ({ name, type: parseInt(type, 16), data: hex(data), wire: hex(wire) }));
const streams = rows.filter(r => r[0] === 'stream').map(([, name, bytes, good, bad]) => ({ name, bytes: hex(bytes), good: good === '-' ? [] : good.split(','), bad: +bad }));
const byName = Object.fromEntries(frames.map(f => [f.name, P.message(f.type, f.data)]));

function parse(bytes, size) {
  const got = [], p = new P.Parser(m => got.push(m));
  for (let i = 0; i < bytes.length; i += size) p.push(bytes.subarray(i, i + size));
  return { got, p };
}

test('the CRC gives its check value', () => assert.equal(P.crc16(new TextEncoder().encode('123456789')), 0x906E));

test('frames encode to the vectors, by hand and by type', () => {
  assert.ok(frames.length > 10);
  const enc = { [P.T.START]: P.encodeStart, [P.T.LINE]: P.encodeLine, [P.T.END]: P.encodeEnd, [P.T.STATUS]: P.encodeStatus };
  for (const f of frames) {
    assert.deepEqual(P.encode(f.type, f.data), f.wire, f.name);
    assert.deepEqual(enc[f.type](P.message(f.type, f.data)), f.wire, f.name);
  }
  assert.throws(() => P.encode(2, new Uint8Array(P.DATA_MAX + 1)), RangeError);
});

test('fields are read as they were meant', () => {
  assert.deepEqual(byName.start_pd, { type: 1, id: 192, mode: 1, width: 320, height: 496, format: 1 });
  assert.deepEqual(byName.end_lost, { type: 3, id: 192, rows: 300, flags: P.END.LOST | P.END.NOSTART });
  assert.deepEqual(byName.status_image, { type: 4, state: 2, rssi: -64, snr: 23 });
  assert.equal(byName.pd_y2.row, 247);
  assert.equal(byName.pd_y2.x, 290);
  assert.equal(byName.pd_y2.points.length, 30);
});

test('whole, lost and damaged streams, in pieces of any size', () => {
  assert.ok(streams.length > 20);
  for (const s of streams)
    for (const size of [1, 2, 7, 20, s.bytes.length]) {
      const { got, p } = parse(s.bytes, size);
      assert.deepEqual(got, s.good.map(n => byName[n]), s.name + ' by ' + size);
      assert.equal(p.bad, s.bad, s.name + ' by ' + size);
    }
});

test('a lost notification costs only the frames it touched', () => {
  const at = [];
  let n = 0;
  for (const f of frames) at.push([f.name, n, n += f.wire.length]);
  for (const s of streams.filter(s => s.name.startsWith('lost_'))) {
    const from = 20 * +s.name.slice(5), to = from + 20;
    const untouched = at.filter(([, a, b]) => b <= from || a >= to).map(a => a[0]);
    for (const name of untouched) assert.ok(s.good.includes(name), s.name + ' cost ' + name);
  }
});

test('a good CRC with an unknown type or a wrong length is no message', () => {
  const { got, p } = parse(new Uint8Array([...P.encode(9, [1, 2]), ...P.encode(P.T.END, [1])]), 20);
  assert.deepEqual([got.length, p.unknown, p.bad], [0, 2, 0]);
});

test('reset drops the frame under way', () => {
  const got = [], p = new P.Parser(m => got.push(m)), w = P.encodeEnd({ id: 1, rows: 99, flags: 0 });
  p.push(w.subarray(0, 4));
  p.reset();
  p.push(w.subarray(4));
  p.push(w);
  assert.equal(got.length, 1);
});

test("the decoder's own frames: a whole picture in format 0, the start of one in formats 1 and 2", async () => {
  for (const [file, start, perRow, rows, end] of [
    ['pd120_rgb.frames', { type: 1, id: 1, mode: 1, width: 128, height: 99, format: 0 }, 256, 99, 0],
    ['pd120_yuv.frames', { type: 1, id: 1, mode: 1, width: 320, height: 496, format: 1 }, 1280, null, P.END.LOST],
    ['pd120_pack.frames', { type: 1, id: 1, mode: 1, width: 320, height: 496, format: 2 }, 490, null, P.END.LOST],     // 960 half bytes in 10 LINEs
  ]) {
    const { got, p } = parse(await load(file), 20);
    assert.deepEqual([p.bad, p.unknown], [0, 0], file);
    const starts = got.filter(m => m.type === P.T.START), last = got.at(-1);
    assert.ok(starts.length > 1, 'START is repeated');
    for (const m of starts) assert.deepEqual(m, start);
    assert.equal(last.type, P.T.END);
    assert.equal(last.flags, end);
    assert.equal(last.rows, rows ?? last.rows);
    const bytes = got.filter(m => m.type === P.T.LINE && m.row < last.rows).reduce((n, m) => n + m.points.length, 0);
    assert.equal(bytes, perRow * last.rows, file);
  }
});
