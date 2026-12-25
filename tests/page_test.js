// image.js, sender.js and the rules of store.js and ble.js that need no browser. Run by unit.html.
import { assert, load, test } from './harness.js';
import * as P from '../docs/protocol.js';
import { Picture, Receiver, MISSING, rgb565, ycc } from '../docs/image.js';
import { schedule, cardPixels, sizeOf, LossyPipe } from './sender.js';
import { fileName } from '../docs/store.js';
import { reason } from '../docs/ble.js';

const START = { type: P.T.START, id: 1, mode: 1, width: 128, height: 99, format: 0 };
const line = (id, row, x = 0, points = new Uint8Array(4)) => ({ type: P.T.LINE, id, row, plane: 0, x, points });
const end = (id, flags = 0) => ({ type: P.T.END, id, rows: 99, flags });

function receiver() {
  const seen = [], r = new Receiver((e, d) => seen.push([e, d]), () => r.now);
  r.now = 1000;
  r.names = () => seen.map(s => s[0]);
  r.seen = seen;
  return r;
}
function feed(frames, loss = 0, random = Math.random) {
  const r = receiver(), p = new P.Parser(m => r.message(m)), pipe = new LossyPipe(b => p.push(b), loss, random);
  for (const f of frames) pipe.write(f.bytes);
  pipe.flush();
  return { r, p, pipe };
}
const at = (p, x, y) => [...p.rgba.subarray(4 * (y * p.width + x), 4 * (y * p.width + x) + 3)];

test('colours by hand', () => {
  assert.deepEqual([rgb565(0xFFFF), rgb565(0), rgb565(0xF800), rgb565(0x07E0), rgb565(0x001F), rgb565(0x8410)],
    [[255, 255, 255], [0, 0, 0], [255, 0, 0], [0, 255, 0], [0, 0, 255], [132, 130, 132]]);
  assert.deepEqual(ycc(100, 128, 128), [100, 100, 100]);
  assert.deepEqual(ycc(100, 178, 128), [170, 64, 100]);     // 100 + 70.1; 100 - 35.7
  assert.deepEqual(ycc(100, 128, 78), [100, 117, 11]);      // 100 + 17.2; 100 - 88.6
  assert.deepEqual(ycc(250, 255, 255), [255, 116, 255]);    // 250 - 43.688 - 90.678 = 115.6
});

test('format 1: planes of a pair become two rows', () => {
  const p = new Picture({ id: 1, mode: 1, width: 320, height: 496, format: 1 }, 0);
  const put = (plane, v) => assert.ok(p.line({ row: 3, plane, x: 10, points: Uint8Array.of(v) }));
  put(0, 100);
  assert.deepEqual([at(p, 10, 6), at(p, 10, 7)], [[100, 100, 100], [MISSING, MISSING, MISSING]]);
  put(1, 178); put(2, 128); put(3, 50);
  assert.deepEqual([at(p, 10, 6), at(p, 10, 7)], [[170, 64, 100], [120, 14, 50]]);
  assert.deepEqual([p.row, p.lineState(3), p.lineState(2), p.missing], [8, 1, 0, 496]);
});

test('format 2: half a byte a point by hand, a colour for two points', () => {
  assert.deepEqual([...P.unpack(Uint8Array.of(100, 0x10, 0xF9, 0x77, 0xFF, 0x08))], [100, 104, 100, 0, 120, 240, 120, 0, 0, 0]);
  const p = new Picture({ id: 1, mode: 3, width: 320, height: 240, format: 2 }, 0);
  const put = (plane, x, ...points) => p.line({ row: 3, plane, x, points: Uint8Array.from(points) });
  assert.ok(put(0, 10, 100, 0) && put(1, 5, 178, 0) && put(2, 5, 128, 0) && put(3, 10, 50, 0));
  assert.deepEqual([10, 11].map(x => [at(p, x, 6), at(p, x, 7)]), Array(2).fill([[170, 64, 100], [120, 14, 50]]));
  assert.deepEqual([put(1, 159, 128, 0), put(0, 319, 0, 0), put(1, 158, 128, 0), put(0, 0, 9)], [false, false, true, false]);
});

test('LINE outside the picture is refused', () => {
  const p = new Picture(START, 0);
  assert.equal(p.line(line(1, 99)), false);
  assert.equal(p.line(line(1, 0, 127)), false);
  assert.equal(p.line({ ...line(1, 0), plane: 1 }), false);
  assert.equal(p.line(line(1, 0, 0, new Uint8Array(3))), false);
  assert.equal(p.points, 0);
});

test('LINE without START makes a 128 x 99 picture', () => {
  const r = receiver();
  r.message(line(7, 12, 0, Uint8Array.of(0, 0xF8)));
  assert.deepEqual([r.picture.width, r.picture.height, r.picture.format, r.picture.id, r.seen[0][1].implied], [128, 99, 0, 7, true]);
  assert.deepEqual([at(r.picture, 0, 12), at(r.picture, 1, 12)], [[255, 0, 0], [MISSING, MISSING, MISSING]]);
  const p = r.picture;
  r.message({ ...START, id: 7 });
  assert.equal(r.picture, p, 'the START that comes later goes on with it');
  r.message({ ...START, id: 7, width: 320, height: 496, format: 1 });
  assert.notEqual(r.picture, p, 'unless it was the wrong shape');
});

test('LINE with another id is dropped, START repeated changes nothing', () => {
  const r = receiver();
  r.message(START);
  const p = r.picture;
  r.message(line(1, 0));
  r.message(line(0, 1));
  r.message(START);
  assert.equal(r.picture, p);
  assert.deepEqual([p.points, r.seen.filter(s => s[0] === 'drop').map(s => s[1].why)], [2, ['id']]);
  r.message({ ...START, id: 2 });
  assert.equal(p.closed, 'replaced');
  r.message(line(1, 2));
  assert.equal(r.picture.points, 0);
});

test('END without data, END of nothing, a second END', () => {
  const r = receiver();
  r.message(end(1));
  assert.deepEqual(r.names(), ['drop']);
  r.message(START);
  r.message(end(1, 3));
  assert.deepEqual([r.picture.points, r.picture.closed, r.picture.flags], [0, 'end', 3]);
  r.message(end(1));
  r.message(line(1, 5));
  assert.deepEqual(r.names(), ['drop', 'start', 'end', 'drop', 'drop']);
  r.message(START);
  assert.equal(r.picture.closed, null, 'the same id after END is a new picture (the app was opened again)');
});

test('5 s without rows close the picture, the same id goes on with it', () => {
  const r = receiver();
  r.message(START);
  r.message(line(1, 0));
  const p = r.picture;
  r.now += 4999; r.message(START); r.tick();
  assert.equal(p.closed, null);
  r.now += 1; r.tick();
  assert.equal(p.closed, 'quiet');
  r.now += 3000; r.message(line(1, 6));
  assert.deepEqual([r.picture === p, p.closed, p.row], [true, null, 7]);
  assert.deepEqual(r.names(), ['start', 'line', 'end', 'resume', 'gap', 'line']);
  assert.deepEqual([r.seen[4][1].from, r.seen[4][1].to], [2, 6]);
  r.now += 600000; r.tick(); r.message(START);
  assert.notEqual(r.picture, p);
});

test('a START that makes no sense is dropped', () => {
  const r = receiver();
  for (const bad of [{ width: 0 }, { height: 5000 }, { format: 3 }, { format: 1, height: 99 }, { format: 2, height: 99 }]) r.message({ ...START, ...bad });
  assert.deepEqual([r.picture, r.names()], [null, ['drop', 'drop', 'drop', 'drop', 'drop']]);
});

test('the demo without loss gives its picture back, in all formats', () => {
  for (const format of [0, 1, 2]) {
    const rgba = cardPixels(format), { r, p } = feed(schedule(rgba, format, 5));
    assert.deepEqual([p.bad, r.picture.missing, r.picture.closed, r.picture.id], [0, 0, 'end', 5]);
    let worst = 0, sum = 0;
    for (let i = 0; i < rgba.length; i++) { const d = Math.abs(rgba[i] - r.picture.rgba[i]); worst = Math.max(worst, d); sum += d; }
    if (format === 0) assert.ok(worst <= 5, 'RGB565 steps, ' + worst);
    assert.ok(sum / rgba.length < (format === 2 ? 4.5 : 3), 'mean error ' + sum / rgba.length);     // format 2 rounds the card's sharp edges
  }
});

test('lost notifications leave grey, never wrong points', () => {
  let s = 1;
  const random = () => (s = s * 16807 % 2147483647) / 2147483647;
  const frames = schedule(cardPixels(0), 0, 5), whole = feed(frames).r.picture, { r, p, pipe } = feed(frames, .05, random), got = r.picture;
  let grey = 0;
  for (let y = 0; y < 99; y++) for (let x = 0; x < 128; x++) {
    if (!got.planes[0].got[y * 128 + x]) { grey++; assert.deepEqual(at(got, x, y), [MISSING, MISSING, MISSING]); } else assert.deepEqual(at(got, x, y), at(whole, x, y));
  }
  assert.ok(pipe.lost > 30 && p.bad > 0 && got.missing > 0);
  assert.ok(grey > 0 && grey < .35 * 128 * 99, grey + ' points');
});

test("the radio's decoder and the page agree: pd120_rgb.frames shows the source", async () => {
  const { r, p } = feed([{ bytes: await load('pd120_rgb.frames') }]), q = r.picture;
  assert.deepEqual([p.bad, q.missing, q.closed, q.flags, r.names().filter(n => n === 'start').length], [0, 0, 'end', 0, 1]);
  const near = (x, y, c) => at(q, x, y).forEach((v, i) => assert.ok(Math.abs(v - c[i]) < 40, `${x},${y}: ${at(q, x, y)} is not ${c}`));
  [[255, 255, 255], [255, 255, 0], [0, 255, 255], [0, 255, 0], [255, 0, 255], [255, 0, 0], [0, 0, 255], [0, 0, 0]].forEach((c, i) => near(16 * i + 8, 10, c));
  near(64, 52, [20, 20, 160]);          // the disc
  near(64 - 9, 52, [200, 30, 30]);
  const { r: r1, p: p1 } = feed([{ bytes: await load('pd120_yuv.frames') }]);
  assert.deepEqual([p1.bad, r1.picture.width, r1.picture.height, r1.picture.flags], [0, 320, 496, P.END.LOST]);
  assert.ok(at(r1.picture, 220, 20).every((v, i) => Math.abs(v - [255, 0, 0][i]) < 40), String(at(r1.picture, 220, 20)));
});

test("the radio's decoder and the page agree on format 2: pd120_pack.frames is as pd120_yuv.frames", async () => {
  const [a, b] = await Promise.all(['yuv', 'pack'].map(async n => feed([{ bytes: await load(`pd120_${n}.frames`) }])));
  assert.deepEqual([b.p.bad, b.r.picture.format, b.r.picture.height, b.r.picture.row, b.r.picture.missing], [0, 2, 496, a.r.picture.row, a.r.picture.missing]);
  let sum = 0;
  const n = 4 * 320 * a.r.picture.row;
  for (let i = 0; i < n; i++) sum += (a.r.picture.rgba[i] - b.r.picture.rgba[i]) ** 2;
  assert.ok(10 * Math.log10(255 ** 2 / (sum / n)) > 27, 'PSNR ' + 10 * Math.log10(255 ** 2 / (sum / n)));
});

test('file names and errors', () => {
  assert.equal(fileName({ time: new Date(2026, 11, 3, 4, 5, 6).getTime(), mode: 'PD120' }), 'sstv-20261203-040506-PD120.png');
  const e = (name, message) => reason({ name, message });
  assert.equal(e('NetworkError', 'GATT Error: Insufficient authentication.'), 'errAuth');
  assert.equal(e('NotFoundError', 'User cancelled the requestDevice() chooser.'), 'errNone');
  assert.equal(e('NotFoundError', 'No Services matching UUID found in Device.'), 'errService');
  assert.equal(e('NetworkError', 'Connection attempt failed.'), 'errLink');
});
