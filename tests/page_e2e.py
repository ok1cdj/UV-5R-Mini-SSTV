"""The page in Chromium, as on a phone: pictures from a made-up Bluetooth radio (sender.js), the gallery, a reload, no network, both languages.
Needs playwright and Chrome (CHANNEL=chromium: playwright's own).   python3 tests/page_e2e.py [--shots DIR]"""
import asyncio
import functools
import http.server
import os
import re
import sys
import threading
from playwright.async_api import async_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = sys.argv[sys.argv.index('--shots') + 1] if '--shots' in sys.argv else None
bad = 0

FAKE = """
class Fake extends EventTarget {}
const tx = new Fake(); tx.startNotifications = async () => tx;
const dev = new Fake(); dev.name = 'UV5R SSTV';
window.radio = { tx, dev, refuse: null, connects: 0,
  send(bytes) { for (let i = 0; i < bytes.length; i += 20) { tx.value = new DataView(Uint8Array.from(bytes.slice(i, i + 20)).buffer); tx.dispatchEvent(new Event('characteristicvaluechanged')); } },
  drop() { dev.gatt.connected = false; dev.dispatchEvent(new Event('gattserverdisconnected')); } };
dev.gatt = { connected: false, async connect() { radio.connects++; if (radio.refuse) throw radio.refuse; this.connected = true; return this; },
  disconnect() { this.connected = false; }, async getPrimaryService() { return { getCharacteristic: async () => tx }; } };
Object.defineProperty(navigator, 'bluetooth', { value: { requestDevice: async o => { radio.asked = o; return dev; } } });
"""
PIXELS = "() => { const c = document.getElementById('picture'); return [c.width, c.height, Array.from(c.getContext('2d').getImageData(0, 0, c.width, c.height).data)]; }"


def check(name, ok, text=''):
    global bad
    bad += not ok
    print('%-4s %s %s' % ('ok' if ok else 'FAIL', name, text), flush=True)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


COUNTER = 'https://stats.ok1cdj.com/'


async def uncounted(ctx):                    # the tests are not visits: an empty script instead of the counter
    await ctx.route(COUNTER + '**', lambda r: r.fulfill(content_type='application/javascript', body=''))


async def opened(browser, url, fake=False, **kw):
    ctx = await browser.new_context(viewport={'width': 412, 'height': 915}, device_scale_factor=2, is_mobile=True, has_touch=True, locale='cs-CZ', **kw)
    await uncounted(ctx)
    if fake:
        await ctx.add_init_script(FAKE)
    page = await ctx.new_page()
    page.asked, page.errors = [], []
    page.on('request', lambda r: page.asked.append(r.url))
    page.on('pageerror', lambda e: page.errors.append(str(e)))
    page.on('console', lambda m: page.errors.append(m.text) if m.type == 'error' else None)
    await page.goto(url)
    return ctx, page


async def until(page, js, timeout=30000):     # wait_for_function needs eval, which the page's policy forbids
    for _ in range(timeout // 100):
        if await page.evaluate('() => !!(%s)' % js):
            return
        await page.wait_for_timeout(100)
    raise TimeoutError(js)


async def shot(page, name, full=True):
    if SHOTS:
        await page.screenshot(path=os.path.join(SHOTS, name + '.png'), full_page=full)


async def picture(page, fmt, loss):          # connects the made-up radio, which sends the test card ten times as fast as PD120
    await page.click('#connect')
    await page.wait_for_selector('#link[data-state=on]')
    await page.evaluate("""async ([format, loss]) => { const s = await import('../tests/sender.js');
      new s.Sender({ deliver: b => radio.send([...b]), done: () => { radio.done = true; }, rgba: s.cardPixels(format), format, id: 1, loss, speed: 10 }).start(); }""", [fmt, loss / 100])


async def finished(page):
    await until(page, "radio.done && document.querySelectorAll('#list li').length > 0", timeout=40000)
    await page.click('#connect')
    await page.wait_for_selector('#link[data-state=off]')


async def clean(browser, url):
    ctx, page = await opened(browser, url, fake=True)
    await shot(page, 'empty')
    tall = await page.evaluate("document.querySelector('.frame').offsetHeight / picture.offsetHeight")
    low = await page.evaluate("connect.getBoundingClientRect().bottom < innerHeight")
    check('the rail is as tall as the picture, the button is on the first screen', tall < 1.05 and low, '%.2f' % tall)
    await picture(page, 0, 0)
    await page.wait_for_timeout(6500)
    await shot(page, 'receiving', False)
    check('rows are drawn as they come', bool(re.match(r'Řádek [3-6]\d z 99', await page.inner_text('#progress'))), await page.inner_text('#progress'))
    await finished(page)
    w, h, got = await page.evaluate(PIXELS)
    want = await page.evaluate("async () => Array.from((await import('../tests/sender.js')).cardPixels(0))")
    check('no loss: the test card arrives', (w, h) == (128, 99) and max(abs(a - b) for a, b in zip(got, want)) <= 5)
    check('the gallery says it is whole', 'celý' in await page.inner_text('#list li'), (await page.inner_text('#list li')).replace('\n', ' '))
    await page.evaluate('navigator.serviceWorker.ready')
    await ctx.set_offline(True)
    await page.reload()
    await page.wait_for_selector('#list li')
    check('without a network: the page opens and the picture is in the gallery', await page.inner_text('h1') == 'SSTV z rádia')
    await page.click('#list button')
    await shot(page, 'viewer', False)
    async with page.expect_download() as d:
        await page.click('#download')
    d = await d.value
    data = open(await d.path(), 'rb').read()
    size = int.from_bytes(data[16:20], 'big'), int.from_bytes(data[20:24], 'big')
    check('PNG download', bool(re.fullmatch(r'sstv-\d{8}-\d{6}-PD120\.png', d.suggested_filename)) and data[:4] == b'\x89PNG' and size == (640, 495), '%s %s' % (d.suggested_filename, size))
    await page.click('#remove')
    await page.wait_for_selector('#toast:not([hidden])')
    gone = await page.locator('#list li').count()
    await page.click('#undo')
    await page.wait_for_selector('#list li')
    check('delete and undo', gone == 0)
    await many(page)
    other = [u for u in page.asked if not u.startswith(url.removesuffix('docs/')) and not u.startswith(('blob:', COUNTER))]
    check('no request leaves the site but the counter, no errors', not other and not page.errors, str(other + page.errors) if other or page.errors else '')
    await ctx.close()


async def many(page):                       # three pictures: ticked ones and all, to a folder, as downloads, deleted and put back
    await page.evaluate("""async () => { const s = await import('./store.js'), r = (await s.all())[0];
      await s.putAll([1, 2].map(k => ({ ...r, key: 'x' + k, time: r.time - k * 60000 }))); }""")
    await page.reload()
    await until(page, "document.querySelectorAll('#list li').length === 3")
    check('buttons for all', await page.inner_text('#save-many') == 'Uložit vše na disk (3)' and await page.inner_text('#remove-many') == 'Smazat vše (3)')
    # a real folder handle, of the page's private files: the picker itself is the browser's
    await page.evaluate("() => { window.showDirectoryPicker = async () => (await navigator.storage.getDirectory()).getDirectoryHandle('iss', { create: true }); }")
    listing = """async () => { const d = await (await navigator.storage.getDirectory()).getDirectoryHandle('iss'), o = [];
      for await (const [n, h] of d) { const f = await h.getFile(); o.push([n, f.size, new Uint8Array(await f.slice(0, 4).arrayBuffer())[1]]); } return o; }"""
    await page.check('#list li:nth-child(2) input')
    await page.check('#list li:nth-child(3) input')
    await shot(page, 'picked')
    label = await page.inner_text('#save-many')
    await page.click('#save-many')
    await until(page, "document.getElementById('toast-text').textContent.includes('iss')")
    files = await page.evaluate(listing)
    check('the ticked ones go to a folder', label == 'Uložit vybrané (2)' and len(files) == 2 and all(f[0].endswith('-PD120.png') and f[1] > 1000 and f[2] == 0x50 for f in files) and await page.is_hidden('#undo'), str(files))
    await page.evaluate("() => { window.showDirectoryPicker = async () => { throw new DOMException('', 'AbortError'); }; }")
    await page.click('#save-many')
    await until(page, "!document.getElementById('save-many').disabled")
    quiet = await page.is_hidden('#error')
    await page.evaluate("() => { window.showDirectoryPicker = async () => { throw new DOMException('', 'NotAllowedError'); }; }")
    await page.click('#save-many')
    await until(page, "!document.getElementById('error').hidden")
    check('no folder chosen: silent; an error: said', quiet)
    await page.evaluate("() => { window.showDirectoryPicker = undefined; }")
    got = []
    page.on('download', lambda d: got.append(d.suggested_filename))
    await page.click('#save-many')
    await until(page, "document.getElementById('toast-text').textContent.includes('stažených')")
    await page.wait_for_timeout(300)
    check('without folders: downloads', len(set(got)) == 2, str(got))
    await page.click('#remove-many')
    await shot(page, 'sure', False)
    ask = await page.inner_text('#sure-text')
    await page.click('#sure-no')
    kept = await page.locator('#list li').count()
    await page.click('#remove-many')
    await page.click('#sure-yes')
    await until(page, "document.querySelectorAll('#list li').length === 1")
    check('the ticked ones are deleted after a question', kept == 3 and ask == 'Opravdu smazat 2 snímky?' and await page.inner_text('#remove-many') == 'Smazat vše (1)', ask)
    await page.click('#undo')
    await until(page, "document.querySelectorAll('#list li').length === 3")
    await page.click('#remove-many')
    await page.click('#sure-yes')
    await until(page, "document.querySelectorAll('#list li').length === 0")
    check('all put back, then all deleted', await page.is_hidden('#bulk') and await page.is_visible('#none'))


async def lossy(browser, url):
    ctx, page = await opened(browser, url, fake=True)
    await picture(page, 0, 5)
    await page.wait_for_timeout(500)
    await finished(page)
    w, h, got = await page.evaluate(PIXELS)
    want = await page.evaluate("async () => Array.from((await import('../tests/sender.js')).cardPixels(0))")
    grey = wrong = 0
    for i in range(0, len(got), 4):
        if got[i:i + 3] == [64, 64, 64]:
            grey += 1
        elif max(abs(a - b) for a, b in zip(got[i:i + 3], want[i:i + 3])) > 5:
            wrong += 1
    check('5 % lost: grey where it is missing, nothing wrong', wrong == 0 and grey > 0, '%.1f %% grey, %d wrong' % (400 * grey / len(got), wrong))
    check('the log and the gallery say so', 's mezerami' in await page.inner_text('#list li') and await page.locator('#log li').count() > 3)
    await page.evaluate("document.querySelector('.log').open = true; scrollTo(0, 0)")
    await shot(page, 'lossy')
    check('no errors', not page.errors, str(page.errors) if page.errors else '')
    await ctx.close()


async def planes(browser, url, fmt=1):
    ctx, page = await opened(browser, url, fake=True, color_scheme='dark')
    await picture(page, fmt, 2)
    await page.wait_for_timeout(500)
    await finished(page)
    w, h, _ = await page.evaluate(PIXELS)
    check('320 points, format %d' % fmt, (w, h) == (320, 496))
    await page.evaluate('scrollTo(0, 0)')
    await shot(page, 'dark')
    sideways = await page.evaluate('document.documentElement.scrollWidth > innerWidth')
    check('nothing wider than the phone, no errors', not sideways and not page.errors, str(page.errors) if page.errors else '')
    await ctx.close()


async def packed(browser, url):
    await planes(browser, url, 2)


async def radio(browser, url):
    ctx, page = await opened(browser, url, fake=True)
    P = "const P = await import('./protocol.js');"
    await page.evaluate("radio.refuse = Object.assign(new Error('GATT Error: Insufficient authentication.'), { name: 'NetworkError' })")
    await page.click('#connect')
    await page.wait_for_selector('#error:not([hidden])')
    check('refused: the page says to pair', 'Spárujte' in await page.inner_text('#error') and await page.inner_text('#connect') == 'Připojit rádio')
    await shot(page, 'error', False)
    await page.evaluate('radio.refuse = null')
    await page.click('#connect')
    await page.wait_for_selector('#link[data-state=on]')
    check('connected, asked by service', await page.evaluate("async () => { %s return radio.asked.filters[0].services[0] === P.UUID_SERVICE; }" % P) and await page.inner_text('#connect') == 'Odpojit rádio')
    row = "for (let x = 0; x < 128; x += 29) radio.send([...P.encodeLine({ id: 3, row: ROW, plane: 0, x, points: new Uint8Array(2 * Math.min(29, 128 - x)).fill(255) })]);"
    await page.evaluate("async () => { %s radio.send([...P.encodeStatus({ state: 1, rssi: -101, snr: 0 })]); }" % P)
    await until(page, "hint.textContent.includes('tón')")
    check('STATUS is shown', '−101 dBm' in await page.inner_text('#signal'), await page.inner_text('#signal'))
    await page.evaluate("async () => { %s radio.send([...P.encodeStart({ id: 3, mode: 1, width: 128, height: 99, format: 0 })]); %s radio.drop(); }" % (P, row.replace('ROW', '0')))
    await until(page, "link.dataset.state === 'on' && radio.connects === 3", timeout=10000)
    await page.evaluate("async () => { %s %s }" % (P, row.replace('ROW', '1')))
    await until(page, "progress.textContent === 'Řádek 2 z 99'")
    check('after a lost link it connects again and the picture goes on', True)
    await until(page, "document.querySelectorAll('#list li').length === 1", timeout=10000)
    text = await page.inner_text('#list li')
    check('5 s without data: the unfinished picture is saved', '97 řádků s mezerami' in text, text.replace('\n', ' '))
    await page.click('#connect')
    await page.wait_for_selector('#link[data-state=off]')
    n = await page.evaluate('radio.connects')
    await page.wait_for_timeout(1500)
    check('disconnected and it stays so', await page.evaluate('radio.connects') == n and not page.errors, str(page.errors) if page.errors else '')
    await ctx.close()


async def languages(browser, url):
    ctx, page = await opened(browser, url, fake=True)
    pair = await page.evaluate("""async () => { const m = await import('./texts.js'), shape = t => Object.keys(t).map(k => [k, typeof t[k], t[k].length]);
      const help = t => t.helpText.map(h => h[1].length), a = [shape(m.t), help(m.t), m.language]; m.switchLanguage(); const b = [shape(m.t), help(m.t), m.language]; m.switchLanguage(); return [a, b]; }""")
    kinds = [[(k, ty, n if ty == 'function' or k == 'helpText' else 0) for k, ty, n in x[0]] for x in pair]
    check('both languages have the same texts', sorted(kinds[0]) == sorted(kinds[1]) and pair[0][1] == pair[1][1] and [x[2] for x in pair] == ['cs', 'en'], '%d texts' % len(kinds[0]))
    await page.click('#connect')
    await page.wait_for_selector('#link[data-state=on]')
    top = await page.inner_text('.for')
    await page.click('#needs')
    links = await page.evaluate("Array.from(document.querySelectorAll('#help-text a'), a => [a.protocol, a.target, a.rel])")
    check('says which radio, firmware and app; the button opens the help', 'UV-5R Mini' in top and 'Open-UV5R-Mini' in top and 'SSTV' in top and await page.is_visible('#help-text') and links == [['https:', '_blank', 'noreferrer']] * 4, top)
    await shot(page, 'help_cs')
    await page.click('#language')
    en = await page.evaluate("[document.documentElement.lang, document.title, link.textContent, link.dataset.state, connect.textContent, radio.connects, document.getElementById('language').textContent]")
    check('to English with the link kept', en == ['en', 'SSTV from the radio', 'Connected', 'on', 'Disconnect the radio', 1, 'Čeština'], str(en))
    check('the help is in English', 'Open the SSTV app' in await page.inner_text('#help-text'))
    body = await page.inner_text('main')
    left = sorted(set(re.findall(r'\w*[ěščřžýáíéůúťďň]\w*', body[:body.index('Log')])))
    check('no Czech is left', not left, str(left) if left else '')
    await shot(page, 'help_en')
    sideways = await page.evaluate('document.documentElement.scrollWidth > innerWidth')
    await page.reload()
    check('remembered, nothing wider than the phone', await page.inner_text('h1') == 'SSTV from the radio' and not sideways and not page.errors, str(page.errors) if page.errors else '')
    await ctx.close()
    ctx = await browser.new_context(locale='de-DE', viewport={'width': 1280, 'height': 900})
    await uncounted(ctx)
    page = await ctx.new_page()
    await page.goto(url)
    check('another language gets English', await page.inner_text('#help > summary') == 'Help')
    check('without Web Bluetooth the button is off or the hint says what to do', await page.is_disabled('#connect') or 'Open the SSTV app' in await page.inner_text('#hint'))
    await shot(page, 'wide_en')
    await ctx.close()


async def main():
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=os.path.join(HERE, '..')))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = 'http://localhost:%d/docs/' % srv.server_port
    async with async_playwright() as p:
        b = await p.chromium.launch(channel=os.environ.get('CHANNEL', 'chrome'))
        for r in await asyncio.gather(*(f(b, url) for f in (clean, lossy, planes, packed, radio, languages)), return_exceptions=True):
            if r:
                check('ran to its end', False, repr(r))
        await b.close()
    print('%d failures' % bad)
    return bool(bad)


sys.exit(asyncio.run(main()))
