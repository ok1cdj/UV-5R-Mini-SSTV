"""The radio app on the PC, to look at and press: its display and keys in the browser, beside the page for the phone, which is linked to
it by a made-up Bluetooth. The app's own code runs (sim.c); the radio around it is made up. Needs gcc, numpy; Pillow without a file.
  python3 tests/sim.py [RECORDING.wav] [--port 8080] [--speed 1]     then http://localhost:8080
RECORDING: a PD120 WAV (16 bit); without one a made test picture. It plays round and round, with 3 s of noise between."""
import argparse
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import wave
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
# the firmware's sources, for its headers and font: UV5R_FW, or a clone next to this repository
FW = next((d for d in [os.environ.get('UV5R_FW', '')] + [os.path.join(HERE, '../..', n) for n in ('Open-UV5R-Mini-SQ3A', 'Open-UV5R-Mini')] if d and os.path.isfile(os.path.join(d, 'src/app/userapp.h'))), None)
if not FW:
    sys.exit('clone https://github.com/kosonowski/Open-UV5R-Mini-SQ3A next to this repository, or set UV5R_FW to it')
WEB = os.path.join(HERE, '../docs')
KEYS = dict(MENU=5, UP=6, DOWN=7, EXIT=8, STAR=12, HASH=20, AB=3, VM=2, **{str(d): c for d, c in zip('1234567890', (9, 10, 11, 13, 14, 15, 17, 18, 19, 16))})

PAGE = """<!DOCTYPE html><html lang="cs"><meta charset="utf-8"><title>SSTV: simulátor</title><style>
body { margin: 0; font: 15px/1.4 system-ui; background: #23272b; color: #e8e8e8; display: flex; gap: 32px; padding: 24px; box-sizing: border-box; min-height: 100vh; flex-wrap: wrap; }
canvas { width: 384px; height: 384px; image-rendering: pixelated; display: block; background: #000; border: 10px solid #111; border-radius: 8px; }
.keys { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin: 14px 0; width: 404px; }
button { font: inherit; padding: 10px 0; border: 0; border-radius: 6px; background: #3c434a; color: inherit; cursor: pointer; } button:hover { background: #4d565f; }
iframe { width: 412px; height: 860px; border: 10px solid #111; border-radius: 24px; background: #fff; } p { width: 404px; margin: 10px 0; color: #b9c0c7; }
</style><section><canvas id="lcd" width="128" height="128"></canvas><div class="keys" id="keys"></div>
<label>Rychlost <select id="speed"><option>1</option><option>4</option><option>10</option></select>×</label>
<p>Vlevo běží kód appky pro rádio, vpravo stránka pro telefon. V ní klepněte na „Připojit rádio“. Rádio, Bluetooth a signál jsou napodobené.</p></section>
<iframe src="/web/" title="Stránka pro telefon"></iframe><script>
const names = ['MENU','UP','DOWN','EXIT','1','2','3','STAR','4','5','6','0','7','8','9','HASH','AB','VM'], label = {UP:'▲',DOWN:'▼',STAR:'*',HASH:'#',AB:'A/B',VM:'V/M'};
const send = (k, v) => fetch('/do', {method: 'POST', body: JSON.stringify([k, v])});
for (const n of names) { const b = keys.appendChild(document.createElement('button')); b.textContent = label[n] || n; b.onclick = () => send('key', n); }
speed.value = SPEED; speed.onchange = () => send('speed', +speed.value);
const c = lcd.getContext('2d'), im = c.createImageData(128, 128);
async function draw() {
  try {
    const v = new Uint16Array(await (await fetch('/lcd')).arrayBuffer());
    v.forEach((p, i) => { im.data[4*i] = (p >> 11) * 255 / 31; im.data[4*i+1] = (p >> 5 & 63) * 255 / 63; im.data[4*i+2] = (p & 31) * 255 / 31; im.data[4*i+3] = 255; });
    c.putImageData(im, 0, 0);
  } catch {}
  setTimeout(draw, 80);
}
draw();
</script></html>"""
RADIO = """// navigator.bluetooth made up: the radio is sim.py's
const tx = new EventTarget(), dev = new EventTarget();
let at = 0, run = 0;
tx.startNotifications = async () => tx;
dev.name = 'UV5R SSTV (simulátor)';
const post = k => fetch('/do', { method: 'POST', body: JSON.stringify([k, 0]) }).then(r => r.json());
async function poll(mine) {
  while (mine === run) {
    try {
      const r = await fetch('/notes?' + at), b = new Uint8Array(await r.arrayBuffer());
      at = +r.headers.get('X-Next');
      for (let i = 0; i < b.length && mine === run; i += 1 + b[i]) { tx.value = new DataView(b.slice(i + 1, i + 1 + b[i]).buffer); tx.dispatchEvent(new Event('characteristicvaluechanged')); }
    } catch { }
    await new Promise(r => setTimeout(r, 100));
  }
}
dev.gatt = { connected: false,
  async connect() { at = await post('connect'); this.connected = true; poll(++run); return this; },
  disconnect() { this.connected = false; run++; post('disconnect'); },
  async getPrimaryService() { return { getCharacteristic: async () => tx }; } };
Object.defineProperty(navigator, 'bluetooth', { value: { requestDevice: async () => dev, getAvailability: async () => true } });
"""


def samples(path):
    if not path:
        import sstvgen as G
        return G.signal(G.test_image(), snr=20)
    with wave.open(path) as w:
        assert w.getsampwidth() == 2, 'a 16 bit WAV, please'
        x = np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, w.getnchannels())[:, 0].astype(float)
        rate = w.getframerate()
    k = max(1, round(rate / 12000))                    # a mean first, against folding
    x = np.convolve(x, np.ones(k) / k, 'same') if k > 1 else x
    x = np.interp(np.arange(0, len(x), rate / 24000), np.arange(len(x)), x)
    x *= 100 / (np.sqrt(np.mean(x ** 2)) + 1e-9)       # the wire's level, in its converter's steps
    return ((np.clip(np.round(470 + x), 0, 1023) - 512) * 16).astype('<i2')


def build(exe):
    src = [os.path.join(HERE, p) for p in ('sim.c', '../sstv/sstv_core.c', '../sstv/sstv_link.c')] + [os.path.join(FW, 'src/ui/font.c')]
    subprocess.run(['gcc', '-std=gnu11', '-O2', '-w', '-I' + os.path.join(FW, 'src'), '-o', exe] + src, check=True)


def main():
    a = argparse.ArgumentParser()
    a.add_argument('recording', nargs='?')
    a.add_argument('--port', type=int, default=8080)
    a.add_argument('--speed', type=int, default=1)
    a = a.parse_args()
    d = tempfile.TemporaryDirectory()
    rec, exe = os.path.join(d.name, 'rec.s16'), os.path.join(d.name, 'sim')
    samples(a.recording).tofile(rec)
    build(exe)
    p = subprocess.Popen([exe, rec, str(a.speed)], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    state = {'lcd': bytes(32768)}
    notes, lock = [], threading.Lock()

    def reader():
        while True:
            h = p.stdout.read(5)
            if len(h) < 5:
                return
            b = p.stdout.read(int.from_bytes(h[1:], 'little'))
            if h[:1] == b'L':
                state['lcd'] = b
            else:
                with lock:
                    notes.append(bytes([len(b)]) + b)

    def tell(s):
        with lock:
            p.stdin.write((s + '\n').encode())
            p.stdin.flush()

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *x):
            super().__init__(*x, directory=WEB)

        def log_message(self, *x):
            pass

        def give(self, body, kind='application/octet-stream', **more):
            self.send_response(200)
            for k, v in {'Content-Type': kind, 'Content-Length': len(body), 'Cache-Control': 'no-store', **more}.items():
                self.send_header(k, str(v))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path, _, q = self.path.partition('?')
            if path == '/':
                self.give(PAGE.replace('SPEED', str(a.speed)).encode(), 'text/html; charset=utf-8')
            elif path == '/lcd':
                self.give(state['lcd'])
            elif path == '/notes':
                with lock:
                    b, n = b''.join(notes[int(q):]), len(notes)
                self.give(b, **{'X-Next': n})
            elif path == '/web/':
                s = open(os.path.join(WEB, 'index.html'), encoding='utf-8').read()
                self.give(s.replace('<script', '<script src="sim-radio.js"></script>\n<script', 1).encode(), 'text/html; charset=utf-8')
            elif path == '/web/sim-radio.js':
                self.give(RADIO.encode(), 'text/javascript; charset=utf-8')
            elif path.startswith('/web/') and path != '/web/sw.js':     # no offline copy here: it would leave out sim-radio.js
                self.path = path[4:]
                super().do_GET()
            else:
                self.send_error(404)

        def do_POST(self):
            what, v = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            if what == 'key' and v in KEYS:
                tell('k %d' % KEYS[v])
            elif what == 'speed':
                tell('s %d' % int(v))
            elif what in ('connect', 'disconnect'):
                tell(what[0])
            with lock:
                n = len(notes)
            self.give(json.dumps(n).encode(), 'application/json')

    threading.Thread(target=reader, daemon=True).start()
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', a.port), Handler)
    print('http://localhost:%d' % a.port, flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        p.kill()


if __name__ == '__main__':
    main()
